import { scoreJobAgainstCv } from "./cv/search.js";

export async function onRequestGet({ env, data }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  try {
    const { results } = await env.DB.prepare(`
      SELECT
        j.*,
        COALESCE(u.saved, 0) AS saved,
        COALESCE(u.applied, 0) AS applied
      FROM jobs j
      LEFT JOIN user_actions u ON j.id = u.job_id
      WHERE j.status = 'open'
      ORDER BY j.match_score DESC, j.is_lead ASC, j.company ASC, j.title ASC
    `).all();

    let cvProfile = null;
    if (data?.user?.id) {
      try {
        const cvRow = await env.DB
          .prepare("SELECT roles_json, skills_json, knowledge_json, seniority FROM cv_profiles WHERE user_id = ? LIMIT 1")
          .bind(data.user.id)
          .first();
        if (cvRow) {
          cvProfile = {
            roles: JSON.parse(cvRow.roles_json || "[]"),
            skills: JSON.parse(cvRow.skills_json || "[]"),
            knowledge: JSON.parse(cvRow.knowledge_json || "[]"),
            seniority: cvRow.seniority || "Senior",
          };
        }
      } catch {}
    }

    const jobs = (results || []).map((r) => {
      const base = {
        id: r.id,
        company: r.company,
        title: r.title,
        track: r.track,
        level: r.level,
        isLead: Boolean(r.is_lead),
        workModel: r.work_model,
        region: r.region,
        location: r.location,
        ats: r.ats,
        url: r.url,
        linkedinVerifyUrl: r.linkedin_verify_url || "",
        tags: JSON.parse(r.tags_json || "[]"),
        summary: r.summary,
        updatedAt: r.updated_at || "",
        skillSource: r.skill_source || "",
        matchScore: Number(r.match_score || 0),
        matchTier: r.match_tier || "MEDIUM",
        matchReasons: JSON.parse(r.match_reasons_json || "[]"),
        redFlags: JSON.parse(r.red_flags_json || "[]"),
        fitSummary: r.fit_summary || "",
        saved: Boolean(r.saved),
        applied: Boolean(r.applied),
      };
      if (cvProfile) {
        const cvScored = scoreJobAgainstCv(base, cvProfile);
        base.cvMatchScore = cvScored.cvMatchScore;
        base.cvMatchTier = cvScored.cvMatchTier;
        base.cvMatchedSkills = cvScored.matchedSkills;
        base.cvMatchedKnowledge = cvScored.matchedKnowledge;
        base.cvFitSummary = cvScored.cvFitSummary;
      }
      return base;
    });

    return Response.json({
      source: "d1",
      hasCvProfile: Boolean(cvProfile),
      generatedAt: new Date().toISOString(),
      totalCount: jobs.length,
      israelCount: jobs.filter((j) => j.region === "Center" || j.region === "North").length,
      remoteCount: jobs.filter((j) => j.region === "Remote Worldwide").length,
      highCount: jobs.filter((j) => j.matchTier === "HIGH").length,
      mediumCount: jobs.filter((j) => j.matchTier === "MEDIUM").length,
      lowCount: jobs.filter((j) => j.matchTier === "LOW").length,
      jobs,
    });
  } catch (err) {
    return Response.json({ error: err.message }, { status: 500 });
  }
}
