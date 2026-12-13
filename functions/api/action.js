export async function onRequestPost({ request, env }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  try {
    const body = await request.json();
    const jobId = String(body.jobId || "").trim();
    if (!jobId) {
      return Response.json({ error: "jobId required" }, { status: 400 });
    }
    const saved = body.saved ? 1 : 0;
    const applied = body.applied ? 1 : 0;
    const now = new Date().toISOString();

    await env.DB.prepare(`
      INSERT INTO user_actions (job_id, saved, applied, updated_at)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(job_id) DO UPDATE SET
        saved = excluded.saved,
        applied = excluded.applied,
        updated_at = excluded.updated_at
    `).bind(jobId, saved, applied, now).run();

    return Response.json({ ok: true, jobId, saved: Boolean(saved), applied: Boolean(applied) });
  } catch (err) {
    return Response.json({ error: err.message }, { status: 500 });
  }
}
