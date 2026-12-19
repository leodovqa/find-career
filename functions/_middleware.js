import { getSessionUser } from "./api/auth/_crypto.js";

const PUBLIC_API_PATHS = new Set([
  "/api/auth/login",
  "/api/auth/logout",
  "/api/auth/me",
]);

function withSecurityHeaders(response, isApi) {
  const headers = new Headers(response.headers);
  headers.set("X-Content-Type-Options", "nosniff");
  headers.set("X-Frame-Options", "DENY");
  headers.set("Referrer-Policy", "no-referrer");
  if (isApi) {
    headers.set("Cache-Control", "no-store");
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers,
  });
}

export async function onRequest(context) {
  const { request, env, next } = context;
  const url = new URL(request.url);
  const path = url.pathname;
  const isApi = path.startsWith("/api/");

  if (isApi && !PUBLIC_API_PATHS.has(path)) {
    // Allow CI/cron ingest with valid INGEST_SECRET Bearer token
    if (path === "/api/ingest" && env.INGEST_SECRET) {
      const auth = request.headers.get("Authorization") || "";
      if (auth === `Bearer ${env.INGEST_SECRET}`) {
        const res = await next();
        return withSecurityHeaders(res, true);
      }
    }

    // Allow Telegram webhook when secret token header matches
    if (path === "/api/telegram" && env.TELEGRAM_WEBHOOK_SECRET) {
      const hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
      if (hdr === env.TELEGRAM_WEBHOOK_SECRET) {
        const res = await next();
        return withSecurityHeaders(res, true);
      }
    }

    if (!env.DB) {
      return withSecurityHeaders(
        Response.json({ error: "D1 database not bound" }, { status: 503 }),
        true
      );
    }

    const user = await getSessionUser(env.DB, request);
    if (!user) {
      return withSecurityHeaders(
        Response.json({ error: "Authentication required" }, { status: 401 }),
        true
      );
    }
    context.data.user = user;
  }

  const response = await next();
  return withSecurityHeaders(response, isApi);
}
