export async function onRequestGet({ env, data }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  const userId = data?.user?.id;
  if (!userId) {
    return Response.json({ error: "Authentication required" }, { status: 401 });
  }
  const row = await env.DB
    .prepare(
      `SELECT name, roles_json, skills_json, knowledge_json, seniority, work_models_json, raw_text, updated_at
       FROM cv_profiles WHERE user_id = ? LIMIT 1`
    )
    .bind(userId)
    .first();

  if (!row) {
    return Response.json({ ok: true, profile: null });
  }
  return Response.json({
    ok: true,
    profile: {
      name: row.name,
      roles: JSON.parse(row.roles_json || "[]"),
      skills: JSON.parse(row.skills_json || "[]"),
      knowledge: JSON.parse(row.knowledge_json || "[]"),
      seniority: row.seniority || "Senior",
      workModels: JSON.parse(row.work_models_json || "[]"),
      rawText: row.raw_text || "",
      updatedAt: row.updated_at,
    },
  });
}

export async function onRequestPost({ request, env, data }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  const userId = data?.user?.id;
  if (!userId) {
    return Response.json({ error: "Authentication required" }, { status: 401 });
  }
  const body = await request.json();
  const nowIso = new Date().toISOString();

  await env.DB
    .prepare(
      `INSERT INTO cv_profiles (user_id, name, roles_json, skills_json, knowledge_json, seniority, work_models_json, raw_text, updated_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(user_id) DO UPDATE SET
         name = excluded.name,
         roles_json = excluded.roles_json,
         skills_json = excluded.skills_json,
         knowledge_json = excluded.knowledge_json,
         seniority = excluded.seniority,
         work_models_json = excluded.work_models_json,
         raw_text = excluded.raw_text,
         updated_at = excluded.updated_at`
    )
    .bind(
      userId,
      String(body.name || "Primary CV").slice(0, 120),
      JSON.stringify(body.roles || []),
      JSON.stringify(body.skills || []),
      JSON.stringify(body.knowledge || []),
      String(body.seniority || "Senior"),
      JSON.stringify(body.workModels || []),
      String(body.rawText || "").slice(0, 120000),
      nowIso
    )
    .run();

  return Response.json({ ok: true, updatedAt: nowIso });
}

export async function onRequestDelete({ env, data }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  const userId = data?.user?.id;
  if (!userId) {
    return Response.json({ error: "Authentication required" }, { status: 401 });
  }
  await env.DB.prepare("DELETE FROM cv_profiles WHERE user_id = ?").bind(userId).run();
  return Response.json({ ok: true, cleared: true });
}
