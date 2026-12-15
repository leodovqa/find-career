export async function onRequestPost({ request, env }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  const secret = env.INGEST_SECRET;
  if (secret) {
    const auth = request.headers.get("Authorization") || "";
    if (auth !== `Bearer ${secret}`) {
      return Response.json({ error: "Unauthorized" }, { status: 401 });
    }
  }

  try {
    const payload = await request.json();
    const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
    const rounds = Array.isArray(payload.rounds) ? payload.rounds : [];
    const now = new Date().toISOString();

    // Auto-migrate existing D1 tables if scoring columns are missing
    try {
      await env.DB.prepare("SELECT match_score FROM jobs LIMIT 1").first();
    } catch {
      const alters = [
        "ALTER TABLE jobs ADD COLUMN match_score INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE jobs ADD COLUMN match_tier TEXT NOT NULL DEFAULT 'MEDIUM'",
        "ALTER TABLE jobs ADD COLUMN match_reasons_json TEXT NOT NULL DEFAULT '[]'",
        "ALTER TABLE jobs ADD COLUMN red_flags_json TEXT NOT NULL DEFAULT '[]'",
        "ALTER TABLE jobs ADD COLUMN fit_summary TEXT NOT NULL DEFAULT ''",
      ];
      for (const sql of alters) {
        try {
          await env.DB.prepare(sql).run();
        } catch {
          // ignore if column already exists
        }
      }
    }

    const { results: existingJobs } = await env.DB.prepare("SELECT id, url, status FROM jobs").all();
    const existingByUrl = new Map((existingJobs || []).map((r) => [r.url, r]));

    const { results: existingRounds } = await env.DB.prepare("SELECT url FROM funding_rounds").all();
    const existingRoundUrls = new Set((existingRounds || []).map((r) => r.url));

    const newJobs = [];
    const seenUrls = new Set();

    for (const j of jobs) {
      if (!j.url) continue;
      seenUrls.add(j.url);
      if (!existingByUrl.has(j.url)) {
        newJobs.push(j);
      }
      await env.DB.prepare(`
        INSERT INTO jobs (
          id, company, title, track, level, is_lead, work_model, region, location,
          ats, url, linkedin_verify_url, tags_json, summary, updated_at, skill_source,
          match_score, match_tier, match_reasons_json, red_flags_json, fit_summary,
          status, first_seen_at, last_seen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
        ON CONFLICT(url) DO UPDATE SET
          title = excluded.title,
          track = excluded.track,
          level = excluded.level,
          is_lead = excluded.is_lead,
          work_model = excluded.work_model,
          region = excluded.region,
          location = excluded.location,
          tags_json = excluded.tags_json,
          summary = excluded.summary,
          updated_at = excluded.updated_at,
          match_score = excluded.match_score,
          match_tier = excluded.match_tier,
          match_reasons_json = excluded.match_reasons_json,
          red_flags_json = excluded.red_flags_json,
          fit_summary = excluded.fit_summary,
          status = 'open',
          last_seen_at = excluded.last_seen_at
      `).bind(
        j.id, j.company, j.title, j.track, j.level, j.isLead ? 1 : 0,
        j.workModel, j.region, j.location, j.ats, j.url, j.linkedinVerifyUrl || "",
        JSON.stringify(j.tags || []), j.summary || "", j.updatedAt || "",
        j.skillSource || "", Number(j.matchScore || 0), j.matchTier || "MEDIUM",
        JSON.stringify(j.matchReasons || []), JSON.stringify(j.redFlags || []),
        j.fitSummary || "", now, now
      ).run();
    }

    // Mark jobs missing from current live scan as closed, and detect closed saved jobs
    const closedSaved = [];
    for (const prev of existingJobs || []) {
      if (prev.status === "open" && !seenUrls.has(prev.url)) {
        await env.DB.prepare("UPDATE jobs SET status = 'closed', last_seen_at = ? WHERE id = ?")
          .bind(now, prev.id).run();
        const savedRow = await env.DB.prepare("SELECT saved FROM user_actions WHERE job_id = ? AND saved = 1")
          .bind(prev.id).first();
        if (savedRow) {
          const full = await env.DB.prepare("SELECT company, title, url FROM jobs WHERE id = ?")
            .bind(prev.id).first();
          if (full) closedSaved.push(full);
        }
      }
    }

    const newFunding = [];
    for (const r of rounds) {
      if (!r.url) continue;
      if (!existingRoundUrls.has(r.url)) {
        newFunding.push(r);
      }
      await env.DB.prepare(`
        INSERT INTO funding_rounds (
          id, company, round, amount, source, title, url, published_at,
          linkedin_qa_people_url, linkedin_company_url, linkedin_jobs_url, first_seen_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(url) DO NOTHING
      `).bind(
        r.id, r.company, r.round, r.amount || "", r.source, r.title, r.url,
        r.publishedAt, r.linkedinQaPeopleUrl || "", r.linkedinCompanyUrl || "",
        r.linkedinJobsUrl || "", now
      ).run();
    }

    return Response.json({
      ok: true,
      ingestedJobs: jobs.length,
      ingestedRounds: rounds.length,
      newJobsCount: newJobs.length,
      newFundingCount: newFunding.length,
      closedSavedCount: closedSaved.length,
      newJobs,
      newFunding,
      closedSaved,
    });
  } catch (err) {
    return Response.json({ error: err.message }, { status: 500 });
  }
}
