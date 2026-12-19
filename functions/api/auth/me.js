import { getSessionUser } from "./_crypto.js";

export async function onRequestGet({ request, env }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  const user = await getSessionUser(env.DB, request);
  if (!user) {
    return Response.json({ authenticated: false }, { status: 401 });
  }
  return Response.json(
    {
      authenticated: true,
      user: {
        id: user.id,
        username: user.username,
        role: user.role,
        telegramConfigured: Boolean(user.telegramConfigured),
      },
    },
    {
      headers: { "Cache-Control": "no-store" },
    }
  );
}
