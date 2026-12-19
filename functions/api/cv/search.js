const ROLE_CATALOG = [
  { role: "QA Automation Engineer", patterns: ["qa automation", "automation engineer", "test automation", "quality assurance automation", "sdet", "software development engineer in test", "automation developer"] },
  { role: "AI QA / LLM Eval Engineer", patterns: ["ai qa", "llm eval", "ai eval", "evals", "prompt testing", "agent testing", "genai qa", "rag evaluation", "ai evaluation", "model evaluation"] },
  { role: "QA & Test Infrastructure", patterns: ["test infrastructure", "test infra", "qa infra", "automation infra", "automation framework", "test harness", "developer experience", "devex", "quality engineering"] },
  { role: "QA Lead / Tech Lead", patterns: ["qa lead", "tech lead", "team lead", "head of qa", "qa manager", "qa architect", "principal qa", "qa director", "lead qa"] },
  { role: "Manual / Product QA", patterns: ["manual qa", "qa engineer", "quality assurance engineer", "qa analyst", "software tester", "quality engineer"] },
  { role: "Software / Full-Stack Engineer", patterns: ["software engineer", "software developer", "full stack", "fullstack", "backend engineer", "frontend engineer", "web developer"] },
  { role: "DevOps / Platform / SRE", patterns: ["devops", "sre", "site reliability", "platform engineer", "ci/cd engineer", "cloud engineer", "infrastructure engineer"] },
  { role: "Product / Project / Agile Lead", patterns: ["product manager", "product owner", "scrum master", "technical project manager", "delivery manager"] },
  { role: "Data / ML / AI Engineer", patterns: ["ai engineer", "ml engineer", "machine learning engineer", "data engineer", "data scientist", "llm engineer"] },
];

const SKILL_CATALOG = [
  "TypeScript", "JavaScript", "Python", "Java", "C#", ".NET", "Go", "Rust", "Ruby", "PHP", "Bash", "PowerShell", "SQL", "HTML", "CSS",
  "Playwright", "Cypress", "Selenium", "Puppeteer", "WebdriverIO", "Appium", "XCUITest", "Espresso", "Detox",
  "Pytest", "Jest", "Vitest", "Mocha", "JUnit", "TestNG", "NUnit", "Robot Framework", "Cucumber", "BDD", "TDD",
  "Postman", "Newman", "REST Assured", "k6", "JMeter", "Locust", "Gatling", "Allure", "TestRail", "Xray", "Zephyr", "Jira", "Behave", "BrowserStack", "Katalon",
  "API Testing", "E2E Testing", "Integration Testing", "Unit Testing", "Performance Testing", "Security Testing",
  "Visual Regression", "Accessibility Testing", "Mobile QA", "Regression Testing", "Smoke Testing", "Contract Testing",
  "AI", "LLM", "GenAI", "RAG", "AI Agents", "Evals", "LLM Evals", "Prompt Engineering", "Fine-Tuning", "Embeddings",
  "Vector Databases", "LangChain", "LangGraph", "OpenAI", "Anthropic", "Gemini", "Claude Code", "Claude CLI", "Ollama", "HuggingFace",
  "PyTorch", "TensorFlow", "Machine Learning", "NLP", "Data Science", "Pandas",
  "CI/CD", "GitHub Actions", "GitLab CI", "Jenkins", "CircleCI", "Azure DevOps",
  "Docker", "Kubernetes", "Helm", "Terraform", "Ansible", "Linux", "Nginx",
  "AWS", "GCP", "Azure", "Cloudflare", "Cloudflare Workers", "Git", "DynamoDB", "Athena", "Firebase", "Firestore",
  "Prometheus", "Grafana", "Datadog", "Sentry", "Splunk", "Heap", "Embrace", "Crashlytics",
  "React", "Next.js", "Vue", "Angular", "Svelte", "Node.js", "Express", "FastAPI", "Django", "Flask", "Spring Boot",
  "REST API", "GraphQL", "gRPC", "WebSockets", "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "Kafka",
];

const KNOWLEDGE_CATALOG = [
  "Test Strategy", "Test Planning", "Test Architecture", "QA Infrastructure", "Framework Design",
  "Microservices", "Distributed Systems", "Event-Driven Architecture", "Cloud Architecture",
  "Agile", "Scrum", "Kanban", "SDLC", "STLC", "CI/CD Pipelines",
  "Root Cause Analysis", "Bug Triage", "Release Management", "Incident Management",
  "Mentoring", "Team Leadership", "Cross-Functional Collaboration", "Stakeholder Management",
  "Code Review", "Shift-Left Testing", "Quality Gates", "Observability",
];

function escapeRegex(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function keywordMatches(haystack, kw) {
  const clean = kw.trim().toLowerCase();
  if (!clean) return false;
  if (clean === "c#" || clean === ".net") {
    return haystack.includes(clean);
  }
  const re = new RegExp(`(?<![a-z0-9])${escapeRegex(clean)}(?![a-z0-9])`, "i");
  return re.test(haystack);
}

function estimateYearsExperience(text) {
  const m = text.match(/\b(\d{1,2})\s*\+?\s*(?:years|yrs)\s+(?:of\s+)?(?:experience|exp|in\s+qa|in\s+software|in\s+automation|working)\b/i);
  if (m) return Number(m[1]);
  const curYear = new Date().getUTCFullYear();
  const spans = [...text.matchAll(/(?:\b\d{1,2}\/)?(20\d{2}|199\d)\s*[-–—to]+\s*(?:\b\d{1,2}\/)?(20\d{2}|present|current|now)\b/gi)];
  if (spans.length > 0) {
    const starts = spans.map((s) => Number(s[1]));
    const ends = spans.map((s) => (/present|current|now/i.test(s[2]) ? curYear : Number(s[2])));
    const total = Math.max(...ends) - minOrFirst(starts);
    if (total >= 0 && total <= 45) return total;
  }
  return null;
}
function minOrFirst(arr) { return Math.min(...arr); }

function detectSeniority(text, roles) {
  const rolesText = (roles || []).join(" ").toLowerCase();
  const header = text
    .slice(0, 1200)
    .toLowerCase()
    .replace(/\b(?:report(?:ed|ing)?\s+to|collaborat\w+\s+with|partner\w+\s+with|under)\s+[a-z\s/]{2,30}/g, " ");
  const yrs = estimateYearsExperience(text);

  if (
    /\b(principal|staff|architect|head of|director|vp)\b/i.test(rolesText) ||
    (/\b(principal|staff|head of|director)\b/i.test(header) && (yrs === null || yrs >= 7))
  ) {
    return "Lead / Principal";
  }
  if (/\b(lead|team lead|tech lead|manager)\b/i.test(rolesText) || /\b(qa lead|tech lead|team lead|qa manager)\b/i.test(header)) {
    return "Lead";
  }
  if (/\b(senior|sr\.?)\b/i.test(rolesText) || /\b(senior|sr\.?)\b/i.test(header) || (yrs !== null && yrs >= 5)) {
    return "Senior";
  }
  if (yrs !== null && yrs >= 2 && yrs < 5) {
    return "Mid-Level";
  }
  if (/\b(junior|jr\.?|intern|entry)\b/i.test(`${rolesText} ${header}`) && (yrs === null || yrs < 2)) {
    return "Junior";
  }
  return "Senior";
}

export function extractProfileFromCvText(rawText) {
  const text = String(rawText || "").slice(0, 120000);
  const lower = text.toLowerCase();

  const roles = [];
  for (const entry of ROLE_CATALOG) {
    if (entry.patterns.some((p) => keywordMatches(lower, p))) {
      roles.push(entry.role);
    }
  }

  const skills = [];
  for (const skill of SKILL_CATALOG) {
    if (keywordMatches(lower, skill)) {
      skills.push(skill);
    }
  }

  const knowledge = [];
  for (const k of KNOWLEDGE_CATALOG) {
    if (keywordMatches(lower, k)) {
      knowledge.push(k);
    }
  }

  const seniority = detectSeniority(text, roles);

  const workModels = [];
  if (/\b(remote|work from home|wfh|distributed)\b/i.test(lower)) workModels.push("Remote");
  if (/\b(hybrid)\b/i.test(lower)) workModels.push("Hybrid");
  if (/\b(israel|tel aviv|herzliya|haifa|ra'anana|petah tikva|netanya)\b/i.test(lower)) workModels.push("Israel");

  return {
    roles,
    skills,
    knowledge,
    seniority,
    workModels,
    charCount: text.length,
  };
}

function daysSince(dateStr) {
  if (!dateStr) return null;
  const ts = Date.parse(String(dateStr).slice(0, 10));
  if (!Number.isFinite(ts)) return null;
  return Math.floor((Date.now() - ts) / 86400000);
}

export function scoreJobAgainstCv(job, profile) {
  const roles = Array.isArray(profile.roles) ? profile.roles : [];
  const skills = Array.isArray(profile.skills) ? profile.skills : [];
  const knowledge = Array.isArray(profile.knowledge) ? profile.knowledge : [];
  const seniority = String(profile.seniority || "Senior");

  const title = job.title || "";
  const tags = Array.isArray(job.tags) ? job.tags : [];
  const desc = job.summary || job.description || "";
  const track = job.track || "";
  const haystack = `${title} ${track} ${tags.join(" ")} ${desc}`.toLowerCase();
  const titleLower = title.toLowerCase();

  let score = 25;
  const matchedSkills = [];
  const matchedKnowledge = [];
  const matchedRoles = [];
  const reasons = [];
  const redFlags = Array.isArray(job.redFlags) ? [...job.redFlags] : [];

  for (const skill of skills) {
    if (keywordMatches(haystack, skill)) {
      matchedSkills.push(skill);
    }
  }
  for (const k of knowledge) {
    if (keywordMatches(haystack, k)) {
      matchedKnowledge.push(k);
    }
  }

  for (const role of roles) {
    const tokens = role
      .toLowerCase()
      .split(/[\s/&]+/)
      .filter((t) => t.length >= 2 && !["engineer", "developer", "and", "of"].includes(t));
    const hits = tokens.filter((t) => keywordMatches(titleLower, t) || keywordMatches(track.toLowerCase(), t));
    if (hits.length >= 1) {
      matchedRoles.push(role);
    }
  }

  const totalHits = matchedSkills.length + matchedKnowledge.length;
  score = totalHits === 0 && matchedRoles.length === 0 ? 20 : 35;

  if (matchedSkills.length > 0) {
    const n = matchedSkills.length;
    const skillPts = n === 1 ? 14 : n === 2 ? 26 : n === 3 ? 36 : Math.min(50, 36 + (n - 3) * 7);
    score += skillPts;
    reasons.push(`Skills (${n}/${skills.length || n}: ${matchedSkills.slice(0, 5).join(", ")})`);
  }
  if (matchedKnowledge.length > 0) {
    score += Math.min(12, matchedKnowledge.length * 5);
    reasons.push(`Knowledge (${matchedKnowledge.slice(0, 3).join(", ")})`);
  }
  if (matchedRoles.length > 0) {
    score += 16;
    reasons.push(`Role (${matchedRoles.slice(0, 2).join(", ")})`);
  }

  if (seniority.includes("Lead") && (job.isLead || /\b(lead|staff|principal|architect|manager|head)\b/i.test(titleLower))) {
    score += 8;
    reasons.push("Seniority alignment (Lead/Senior)");
  } else if (seniority === "Senior" && /\b(senior|sr\.?|lead)\b/i.test(titleLower)) {
    score += 6;
    reasons.push("Seniority alignment (Senior)");
  }

  if (job.workModel === "Remote Worldwide" || job.workModel === "Remote (Israel)") {
    score += 6;
    reasons.push(`${job.workModel} work model`);
  } else if (job.workModel === "Hybrid") {
    score += 4;
  }

  const age = daysSince(job.updatedAt);
  if (age !== null && age <= 7) {
    score += 4;
    reasons.push(`Fresh (${age}d ago)`);
  }

  score = Math.max(0, Math.min(100, score));
  const matchTier = score >= 72 ? "HIGH" : score >= 48 ? "MEDIUM" : "LOW";
  const fitSummary =
    reasons.length > 0
      ? `CV Match (${totalHits} skill/knowledge hits): ${reasons.slice(0, 3).join(" · ")}`
      : "No direct skill/role overlap with CV";

  return {
    ...job,
    cvMatchScore: score,
    cvMatchTier: matchTier,
    cvMatchReasons: reasons,
    cvFitSummary: fitSummary,
    matchScore: score,
    matchTier,
    matchReasons: reasons,
    redFlags,
    fitSummary,
    matchedSkills,
    matchedKnowledge,
    matchedRoles,
  };
}

async function inflateBytes(bytes, format) {
  if (typeof DecompressionStream === "undefined") return null;
  try {
    const ds = new DecompressionStream(format);
    const stream = new Blob([bytes]).stream().pipeThrough(ds);
    const buf = await new Response(stream).arrayBuffer();
    return new Uint8Array(buf);
  } catch {
    return null;
  }
}

function base64ToBytes(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes;
}

function extractLiteralsFromPdfStream(text) {
  const out = [];
  // Match parenthesized PDF text literals (including escaped parens)
  const litRe = /\(([^()\\]*(?:\\.[^()\\]*)*)\)/g;
  let m;
  while ((m = litRe.exec(text)) !== null) {
    const clean = m[1]
      .replace(/\\([()\\])/g, "$1")
      .replace(/\\[rn]/g, " ")
      .replace(/\\t/g, " ")
      .trim();
    if (clean && /[a-zA-Z0-9]/.test(clean)) {
      out.push(clean);
    }
  }
  return out;
}

function findBytesSeq(haystack, needle, from = 0) {
  outer: for (let i = from; i <= haystack.length - needle.length; i++) {
    for (let j = 0; j < needle.length; j++) {
      if (haystack[i + j] !== needle[j]) continue outer;
    }
    return i;
  }
  return -1;
}

async function extractTextFromPdfBytesWorker(bytes) {
  const startMarker = new TextEncoder().encode("stream");
  const endMarker = new TextEncoder().encode("endstream");
  const chunks = [];
  let pos = 0;

  while (pos < bytes.length) {
    const sIdx = findBytesSeq(bytes, startMarker, pos);
    if (sIdx === -1) break;
    let dataStart = sIdx + startMarker.length;
    if (bytes[dataStart] === 0x0d && bytes[dataStart + 1] === 0x0a) dataStart += 2;
    else if (bytes[dataStart] === 0x0a || bytes[dataStart] === 0x0d) dataStart += 1;
    else {
      pos = dataStart;
      continue;
    }
    const eIdx = findBytesSeq(bytes, endMarker, dataStart);
    if (eIdx === -1) break;
    let dataEnd = eIdx;
    if (bytes[dataEnd - 1] === 0x0a) dataEnd--;
    if (bytes[dataEnd - 1] === 0x0d) dataEnd--;

    const rawBytes = bytes.subarray(dataStart, dataEnd);
    let decodedBytes = await inflateBytes(rawBytes, "deflate");
    if (!decodedBytes) decodedBytes = await inflateBytes(rawBytes, "deflate-raw");
    const streamText = new TextDecoder("latin1").decode(decodedBytes || rawBytes);
    const lits = extractLiteralsFromPdfStream(streamText);
    if (lits.length > 0) chunks.push(...lits);
    pos = eIdx + endMarker.length;
  }

  if (chunks.length > 0) {
    return chunks.join(" ").replace(/\s+/g, " ").trim();
  }
  const latin = new TextDecoder("latin1").decode(bytes);
  const fallback = latin.match(/[A-Za-z0-9+#./\-]{2,}/g) || [];
  return fallback.filter((w) => !/^(obj|endobj|stream|endstream|xref|trailer|startxref)$/i.test(w)).slice(0, 4000).join(" ");
}

async function extractTextFromDocxBytesWorker(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let offset = 0;
  while (offset + 30 < bytes.length) {
    if (view.getUint32(offset, true) !== 0x04034b50) break;
    const compression = view.getUint16(offset + 8, true);
    const compSize = view.getUint32(offset + 18, true);
    const nameLen = view.getUint16(offset + 26, true);
    const extraLen = view.getUint16(offset + 28, true);
    const name = new TextDecoder().decode(bytes.slice(offset + 30, offset + 30 + nameLen));
    const dataStart = offset + 30 + nameLen + extraLen;
    const compData = bytes.slice(dataStart, dataStart + compSize);
    if (name === "word/document.xml") {
      let xmlText = "";
      if (compression === 0) {
        xmlText = new TextDecoder().decode(compData);
      } else if (compression === 8) {
        const inflated = await inflateBytes(compData, "deflate-raw");
        if (inflated) xmlText = new TextDecoder().decode(inflated);
      }
      if (xmlText) {
        return xmlText.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
      }
    }
    offset = dataStart + compSize;
  }
  return "";
}

export async function onRequestPost({ request, env, data }) {
  if (!env.DB) {
    return Response.json({ error: "D1 database not bound" }, { status: 503 });
  }

  let body;
  try {
    body = await request.json();
  } catch {
    return Response.json({ error: "Invalid JSON payload" }, { status: 400 });
  }

  let cvText = String(body.cvText || "").trim();
  const fileBase64 = String(body.fileBase64 || "").trim();
  const fileName = String(body.fileName || "").trim();
  const fileNameLower = fileName.toLowerCase();

  if (fileBase64) {
    const rawBytes = base64ToBytes(fileBase64);
    if (fileNameLower.endsWith(".docx")) {
      const docxText = await extractTextFromDocxBytesWorker(rawBytes);
      if (docxText) cvText = docxText;
    } else if (fileNameLower.endsWith(".pdf")) {
      const pdfText = await extractTextFromPdfBytesWorker(rawBytes);
      if (pdfText) cvText = pdfText;
    } else if (!cvText) {
      cvText = new TextDecoder("utf-8", { fatal: false }).decode(rawBytes);
    }
  }

  const customRoles = Array.isArray(body.roles) ? body.roles.map((r) => String(r).trim()).filter(Boolean) : null;
  const customSkills = Array.isArray(body.skills) ? body.skills.map((s) => String(s).trim()).filter(Boolean) : null;
  const customKnowledge = Array.isArray(body.knowledge) ? body.knowledge.map((k) => String(k).trim()).filter(Boolean) : null;
  const customSeniority = body.seniority ? String(body.seniority).trim() : null;

  if (!cvText && (!customSkills || customSkills.length === 0) && (!customRoles || customRoles.length === 0)) {
    return Response.json({ error: "Provide cvText or extracted roles/skills" }, { status: 400 });
  }

  const extracted = cvText
    ? extractProfileFromCvText(cvText)
    : { roles: [], skills: [], knowledge: [], seniority: "Senior", workModels: [], charCount: 0 };

  if (customRoles && customRoles.length > 0) extracted.roles = customRoles;
  if (customSkills && customSkills.length > 0) extracted.skills = customSkills;
  if (customKnowledge && customKnowledge.length > 0) extracted.knowledge = customKnowledge;
  if (customSeniority) extracted.seniority = customSeniority;

  if (data?.user?.id && body.saveDataset !== false && (extracted.skills.length > 0 || extracted.roles.length > 0)) {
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
           raw_text = CASE WHEN length(excluded.raw_text) > 0 THEN excluded.raw_text ELSE cv_profiles.raw_text END,
           updated_at = excluded.updated_at`
      )
      .bind(
        data.user.id,
        String(body.fileName || "Primary CV").slice(0, 120),
        JSON.stringify(extracted.roles),
        JSON.stringify(extracted.skills),
        JSON.stringify(extracted.knowledge || []),
        extracted.seniority,
        JSON.stringify(extracted.workModels || []),
        cvText.slice(0, 120000),
        nowIso
      )
      .run();
  }

  const { results } = await env.DB.prepare(`
    SELECT
      j.*,
      COALESCE(u.saved, 0) AS saved,
      COALESCE(u.applied, 0) AS applied
    FROM jobs j
    LEFT JOIN user_actions u ON j.id = u.job_id
    WHERE j.status = 'open'
  `).all();

  const rawJobs = (results || []).map((r) => ({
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
    redFlags: JSON.parse(r.red_flags_json || "[]"),
    saved: Boolean(r.saved),
    applied: Boolean(r.applied),
  }));

  const scored = rawJobs
    .map((j) => scoreJobAgainstCv(j, extracted))
    .sort((a, b) => b.matchScore - a.matchScore || a.company.localeCompare(b.company));

  return Response.json({
    ok: true,
    source: "d1-cv-flow",
    extractedText: cvText.slice(0, 120000),
    extracted,
    savedAt: new Date().toISOString(),
    totalCount: scored.length,
    highCount: scored.filter((j) => j.matchTier === "HIGH").length,
    mediumCount: scored.filter((j) => j.matchTier === "MEDIUM").length,
    lowCount: scored.filter((j) => j.matchTier === "LOW").length,
    jobs: scored,
  });
}
