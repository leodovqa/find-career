import {
  SESSION_COOKIE_NAME,
  buildClearSessionCookie,
  getCookie,
  sha256Hex,
} from "./_crypto.js";

export async function onRequestPost({ request, env }) {
  const token = getCookie(request, SESSION_COOKIE_NAME);
  if (token && env.DB) {
    const tokenHash = await sha256Hex(token);
    await env.DB.prepare("DELETE FROM sessions WHERE token_hash = ?").bind(tokenHash).run();
  }

  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Set-Cookie": buildClearSessionCookie(request),
      "Cache-Control": "no-store",
    },
  });
}
