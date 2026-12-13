export async function onRequestGet({ env }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }
  try {
    const { results } = await env.DB.prepare(`
      SELECT * FROM funding_rounds
      ORDER BY published_at DESC
      LIMIT 60
    `).all();

    const rounds = (results || []).map((r) => ({
      id: r.id,
      company: r.company,
      round: r.round,
      amount: r.amount || "",
      source: r.source,
      title: r.title,
      url: r.url,
      publishedAt: r.published_at,
      linkedinQaPeopleUrl: r.linkedin_qa_people_url || "",
      linkedinCompanyUrl: r.linkedin_company_url || "",
      linkedinJobsUrl: r.linkedin_jobs_url || "",
    }));

    return Response.json({
      source: "d1",
      generatedAt: new Date().toISOString(),
      count: rounds.length,
      rounds,
    });
  } catch (err) {
    return Response.json({ error: err.message }, { status: 500 });
  }
}
