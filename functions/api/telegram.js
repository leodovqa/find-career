const GITHUB_REPO = "leodovqa/find-career";
const WORKFLOW_FILE = "radar-cron.yml";

async function sendReply(botToken, chatId, text) {
  await fetch(`https://api.telegram.org/bot${botToken}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      chat_id: chatId,
      text,
      parse_mode: "HTML",
      disable_web_page_preview: true,
    }),
  });
}

export async function onRequestPost({ request, env }) {
  const webhookSecret = env.TELEGRAM_WEBHOOK_SECRET;
  if (webhookSecret) {
    const hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
    if (hdr !== webhookSecret) {
      return Response.json({ error: "Unauthorized" }, { status: 401 });
    }
  }

  let update;
  try {
    update = await request.json();
  } catch {
    return Response.json({ ok: true });
  }

  const msg = update.message || update.edited_message;
  if (!msg || !msg.chat) {
    return Response.json({ ok: true });
  }

  const chatId = String(msg.chat.id);
  const allowedChatId = String(env.TELEGRAM_CHAT_ID || "").trim();
  const botToken = String(env.TELEGRAM_BOT_TOKEN || "").trim();

  if (!botToken || !allowedChatId || chatId !== allowedChatId) {
    return Response.json({ ok: true });
  }

  const text = (msg.text || "").trim();
  const cmd = text.split(/\s+/)[0].split("@")[0].toLowerCase();

  if (cmd === "/check" || cmd === "/run") {
    const ghToken = String(env.GH_DISPATCH_TOKEN || "").trim();
    if (!ghToken) {
      await sendReply(botToken, chatId, "GitHub dispatch token is not configured.");
      return Response.json({ ok: true });
    }
    const resp = await fetch(
      `https://api.github.com/repos/${GITHUB_REPO}/actions/workflows/${WORKFLOW_FILE}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${ghToken}`,
          Accept: "application/vnd.github+json",
          "User-Agent": "find-career-bot",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ ref: "main" }),
      }
    );
    if (resp.status === 204 || resp.ok) {
      await sendReply(
        botToken,
        chatId,
        "Running full QA & Funding Radar check now (~1 min). I'll message you when it finishes!"
      );
    } else {
      const errText = await resp.text();
      await sendReply(botToken, chatId, `Failed to trigger check (HTTP ${resp.status}): ${errText.slice(0, 120)}`);
    }
    return Response.json({ ok: true });
  }

  if (cmd === "/status") {
    if (!env.DB) {
      await sendReply(botToken, chatId, "D1 database not bound.");
      return Response.json({ ok: true });
    }
    const jobsRow = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM jobs WHERE status = 'open'").first();
    const fundRow = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM funding_rounds").first();
    const savedRow = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM user_actions WHERE saved = 1").first();
    const appliedRow = await env.DB.prepare("SELECT COUNT(*) AS cnt FROM user_actions WHERE applied = 1").first();
    await sendReply(
      botToken,
      chatId,
      `<b>Find Career · Live D1 Status</b>\n` +
        `• Open Verified Jobs: <b>${jobsRow?.cnt ?? 0}</b>\n` +
        `• Series A-C Signals: <b>${fundRow?.cnt ?? 0}</b>\n` +
        `• Saved: <b>${savedRow?.cnt ?? 0}</b> · Applied: <b>${appliedRow?.cnt ?? 0}</b>\n\n` +
        `<a href="https://find-career.pages.dev">Open Dashboard ↗</a>`
    );
    return Response.json({ ok: true });
  }

  if (cmd === "/saved") {
    if (!env.DB) {
      await sendReply(botToken, chatId, "D1 database not bound.");
      return Response.json({ ok: true });
    }
    const { results } = await env.DB.prepare(`
      SELECT j.company, j.title, j.url, j.status
      FROM user_actions u
      JOIN jobs j ON j.id = u.job_id
      WHERE u.saved = 1
      ORDER BY u.updated_at DESC
      LIMIT 15
    `).all();
    if (!results || results.length === 0) {
      await sendReply(botToken, chatId, "No saved jobs yet. Tap <b>☆ Save</b> on any job in the dashboard.");
      return Response.json({ ok: true });
    }
    const lines = results.map(
      (r) => `• <b>${r.company}</b> — <a href="${r.url}">${r.title}</a> (${r.status})`
    );
    await sendReply(botToken, chatId, `<b>Saved Jobs (${results.length})</b>\n` + lines.join("\n"));
    return Response.json({ ok: true });
  }

  if (cmd === "/top" || cmd === "/digest") {
    if (!env.DB) {
      await sendReply(botToken, chatId, "D1 database not bound.");
      return Response.json({ ok: true });
    }
    const { results } = await env.DB.prepare(`
      SELECT company, title, url, region, work_model, match_score, match_tier, fit_summary, red_flags_json
      FROM jobs
      WHERE status = 'open' AND match_tier = 'HIGH'
      ORDER BY match_score DESC, company ASC
      LIMIT 7
    `).all();
    if (!results || results.length === 0) {
      await sendReply(botToken, chatId, "No <b>HIGH</b> match jobs (75+) in D1 yet. Run /check to refresh.");
      return Response.json({ ok: true });
    }
    const blocks = results.map((r) => {
      const flags = JSON.parse(r.red_flags_json || "[]");
      const flagLine = flags.length ? `\n   🚩 ${flags.slice(0, 2).join(" | ")}` : "\n   ✅ No major red flags";
      const fitLine = r.fit_summary ? `\n   ✨ ${r.fit_summary}` : "";
      return (
        `🔥 <b>[${r.match_score}/100 · HIGH]</b> <b>${r.company}</b> — <a href="${r.url}">${r.title}</a>\n` +
        `   📍 ${r.region} · ${r.work_model}` +
        fitLine +
        flagLine
      );
    });
    await sendReply(
      botToken,
      chatId,
      `<b>Find Career · Top HIGH-Match Jobs (${results.length})</b>\n\n` +
        blocks.join("\n\n") +
        `\n\n<a href="https://find-career.pages.dev">Open Dashboard ↗</a>`
    );
    return Response.json({ ok: true });
  }

  await sendReply(
    botToken,
    chatId,
    `<b>Find Career Bot Commands</b>\n` +
      `/top — Top HIGH-match jobs with fit details & red flags\n` +
      `/check — Run live QA & Funding Radar scan now\n` +
      `/status — Live D1 counts & dashboard link\n` +
      `/saved — List your saved jobs & open/closed status`
  );
  return Response.json({ ok: true });
}
