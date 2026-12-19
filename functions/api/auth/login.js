import {
  SESSION_TTL_SECONDS,
  buildSessionCookie,
  generateSessionToken,
  sha256Hex,
  verifyPassword,
} from "./_crypto.js";

const MAX_ATTEMPTS = 5;
const WINDOW_MS = 15 * 60 * 1000;
const LOCK_MS = 15 * 60 * 1000;

async function checkRateLimit(db, key, nowMs) {
  const row = await db
    .prepare("SELECT attempts, window_start, locked_until FROM auth_rate_limits WHERE key = ?")
    .bind(key)
    .first();
  if (!row) return { blocked: false, attempts: 0 };
  if (row.locked_until && Date.parse(row.locked_until) > nowMs) {
    return { blocked: true, attempts: row.attempts };
  }
  const winStart = Date.parse(row.window_start || "");
  if (!Number.isFinite(winStart) || nowMs - winStart > WINDOW_MS) {
    return { blocked: false, attempts: 0 };
  }
  return { blocked: false, attempts: Number(row.attempts || 0) };
}

async function recordFailure(db, key, prevAttempts, nowMs) {
  const nowIso = new Date(nowMs).toISOString();
  const nextAttempts = prevAttempts + 1;
  const lockedUntil = nextAttempts >= MAX_ATTEMPTS ? new Date(nowMs + LOCK_MS).toISOString() : null;
  const windowStart = prevAttempts === 0 ? nowIso : undefined;

  if (windowStart) {
    await db
      .prepare(
        `INSERT INTO auth_rate_limits (key, attempts, window_start, locked_until)
         VALUES (?, ?, ?, ?)
         ON CONFLICT(key) DO UPDATE SET
           attempts = excluded.attempts,
           window_start = excluded.window_start,
           locked_until = excluded.locked_until`
      )
      .bind(key, nextAttempts, windowStart, lockedUntil)
      .run();
  } else {
    await db
      .prepare(
        `UPDATE auth_rate_limits
         SET attempts = ?, locked_until = ?
         WHERE key = ?`
      )
      .bind(nextAttempts, lockedUntil, key)
      .run();
  }
}

async function clearRateLimit(db, key) {
  await db.prepare("DELETE FROM auth_rate_limits WHERE key = ?").bind(key).run();
}

export async function onRequestPost({ request, env }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "Invalid JSON payload" }, { status: 400 });
  }

  const username = String(body.username || "").trim().toLowerCase();
  const password = String(body.password || "");
  if (!username || !password) {
    return Response.json({ error: "Username and password are required" }, { status: 400 });
  }

  const nowMs = Date.now();
  const nowIso = new Date(nowMs).toISOString();
  const clientIp = request.headers.get("CF-Connecting-IP") || request.headers.get("X-Forwarded-For") || "unknown";
  const ipHash = await sha256Hex(clientIp);
  const ipKey = `ip:${ipHash}`;
  const userKey = `user:${username}`;

  const ipLimit = await checkRateLimit(env.DB, ipKey, nowMs);
  const userLimit = await checkRateLimit(env.DB, userKey, nowMs);
  if (ipLimit.blocked || userLimit.blocked) {
    return Response.json(
      { error: "Too many failed login attempts. Please try again in 15 minutes." },
      { status: 429 }
    );
  }

  const user = await env.DB
    .prepare(
      `SELECT id, username, password_hash, role, is_active, telegram_enabled, telegram_chat_id, locked_until
       FROM users WHERE username = ? LIMIT 1`
    )
    .bind(username)
    .first();

  if (!user || !user.is_active) {
    await recordFailure(env.DB, ipKey, ipLimit.attempts, nowMs);
    await recordFailure(env.DB, userKey, userLimit.attempts, nowMs);
    return Response.json({ error: "Invalid username or password" }, { status: 401 });
  }

  if (user.locked_until && Date.parse(user.locked_until) > nowMs) {
    return Response.json(
      { error: "Account temporarily locked due to failed attempts. Try again later." },
      { status: 429 }
    );
  }

  const valid = await verifyPassword(password, user.password_hash);
  if (!valid) {
    await recordFailure(env.DB, ipKey, ipLimit.attempts, nowMs);
    await recordFailure(env.DB, userKey, userLimit.attempts, nowMs);
    return Response.json({ error: "Invalid username or password" }, { status: 401 });
  }

  await clearRateLimit(env.DB, ipKey);
  await clearRateLimit(env.DB, userKey);

  // Prune expired sessions and create a new opaque session token
  await env.DB.prepare("DELETE FROM sessions WHERE expires_at <= ?").bind(nowIso).run();

  const token = generateSessionToken();
  const tokenHash = await sha256Hex(token);
  const expiresAt = new Date(nowMs + SESSION_TTL_SECONDS * 1000).toISOString();
  const ua = (request.headers.get("User-Agent") || "").slice(0, 200);

  await env.DB
    .prepare(
      `INSERT INTO sessions (token_hash, user_id, expires_at, ip_hash, user_agent, created_at)
       VALUES (?, ?, ?, ?, ?, ?)`
    )
    .bind(tokenHash, user.id, expiresAt, ipHash, ua, nowIso)
    .run();

  await env.DB
    .prepare("UPDATE users SET last_login_at = ?, failed_attempts = 0, locked_until = NULL WHERE id = ?")
    .bind(nowIso, user.id)
    .run();

  return new Response(
    JSON.stringify({
      ok: true,
      user: {
        id: user.id,
        username: user.username,
        role: user.role,
        telegramConfigured: Boolean(user.telegram_enabled || user.telegram_chat_id || user.username === "leotest"),
      },
    }),
    {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Set-Cookie": buildSessionCookie(token, request),
        "Cache-Control": "no-store",
      },
    }
  );
}
