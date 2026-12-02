import { hasSession, login, request, signOut } from "./api.js";

const root = document.querySelector("#app");
const toast = document.querySelector("#toast");
const icons = {
  home: "M3 10l9-7 9 7v10H3z M9 20v-6h6v6",
  check: "M5 4h14v17H5z M8 12l3 3 5-6 M9 4V2h6v2",
  chat: "M4 5h16v12H9l-5 4z M8 9h8 M8 13h5",
  chart: "M4 19h16 M5 15l5-5 4 3 5-7",
  heart: "M12 20 4 12a5 5 0 0 1 8-6 5 5 0 0 1 8 6z",
  lock: "M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 14v3",
  exit: "M11 5H4v14h7 M9 12h12 m-4-4 4 4-4 4",
  bell: "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z M10 21h4",
  group: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M2 20v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2 M16 6a3 3 0 0 1 0 5 M19 14a4 4 0 0 1 3 4v2",
  settings: "M4 7h16 M4 12h16 M4 17h16 M8 5v4 M15 10v4 M11 15v4",
  pulse: "M2 12h5l3-7 4 14 3-7h5",
  sun: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l2 2 M17 17l2 2 M19 5l-2 2 M7 17l-2 2",
};
const navigation = {
  student: [["home", "Overview", "home"], ["chat", "Chat", "chat"], ["trends", "Trends", "chart"], ["support", "Support", "heart"], ["privacy", "Privacy", "lock"]],
  parent: [["family", "Family", "group"]],
  counselor: [["inbox", "Inbox", "bell"], ["requests", "Requests", "heart"], ["availability", "Availability", "settings"]],
  admin: [["cohort", "Overview", "chart"], ["accounts", "Accounts", "group"], ["policy", "Risk policy", "settings"], ["resources", "Resources", "heart"], ["audit", "Audit", "lock"]],
};
const signalNames = {
  self_rated_stress: "Stress",
  workload: "Workload",
  sleep_hours: "Sleep",
  activity_score: "Activity",
  avg_sentiment: "Sentiment",
  sentiment_deviation: "Sentiment",
  stress_deviation: "Stress",
  workload_deviation: "Workload",
  sleep_deviation: "Sleep",
  engagement_deviation: "Engagement",
};
const labels = {
  insufficient_data: "Baseline building",
  monitoring: "Monitoring",
  low: "Low",
  medium: "Medium",
  high: "High",
};
const defaultStates = { trendDays: 7, metric: "self_rated_stress", chatSession: "" };
const state = { ...defaultStates, user: null, page: "", authMode: "login", appInfo: null, resetToken: "", receipt: "" };
let renderVersion = 0;
let toastTimer;

const esc = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
const brand = inverse => `<span class="brand${inverse ? " brand-inverse" : ""}"><img src="/assets/mark.svg" alt="">MindPulse</span>`;
const display = value => labels[String(value).toLowerCase()] || String(value || "Unavailable").replaceAll("_", " ").replace(/^./, char => char.toUpperCase());
const badge = value => `<span class="badge ${esc(String(value ?? "").toLowerCase())}">${esc(display(value))}</span>`;
const empty = text => `<div class="empty">${esc(text)}</div>`;
const notice = (text, style = "") => `<p class="notice ${style}">${esc(text)}</p>`;
const header = (name, desc, action = "") => `<header class="title-row"><div><h1>${esc(name)}</h1><p class="muted">${esc(desc)}</p></div>${action}</header>`;
const button = (label, action, extra = "", style = "") => `<button type="button" class="button ${style}" data-action="${action}" ${extra}>${esc(label)}</button>`;
const navButton = (label, page, glyph = "", style = "") => `<button type="button" class="button ${style}" data-page="${page}">${glyph ? icon(glyph) : ""}${esc(label)}</button>`;
const utcDate = value => value ? new Date(/Z|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`) : null;
const day = value => value ? new Intl.DateTimeFormat("en", { month: "short", day: "numeric", timeZone: "UTC" }).format(utcDate(value)) : "—";
const stamp = value => value ? new Intl.DateTimeFormat("en", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(utcDate(value)) : "—";
const appointmentFormatter = new Intl.DateTimeFormat("en-PK", {
  timeZone: "Asia/Karachi", year: "numeric", month: "short", day: "numeric",
  hour: "numeric", minute: "2-digit",
});
const appointmentTime = value => `${appointmentFormatter.format(utcDate(value))} PKT`;
const baselineProgress = risk => risk.sample_size < risk.required_sample_size &&
  ["insufficient_data", "awaiting_checkin"].includes(risk.status)
  ? `${risk.sample_size} of ${risk.required_sample_size} prior daily check-ins available for comparison`
  : "";
const shown = value => value === null || value === undefined ? "—" : esc(value);
const first = text => text.trim().split(/\s+/)[0];
const id = item => item._id || item.id;

function say(message) {
  clearTimeout(toastTimer);
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 5200);
}

function field(label, name, type = "text", attrs = "") {
  return `<label class="field"><span>${label}</span><input type="${type}" name="${name}" ${attrs}></label>`;
}
function check(label, desc, name, checked, disabled = false) {
  return `<label class="check"><input type="checkbox" name="${name}" ${checked ? "checked" : ""} ${disabled ? "disabled" : ""}><span><strong>${esc(label)}</strong><small>${esc(desc)}</small></span></label>`;
}
function card(title, content, subtitle = "") {
  return `<section class="card stack-tight"><h2>${title}</h2>${subtitle ? `<p class="muted">${subtitle}</p>` : ""}${content}</section>`;
}
function listItem(title, description, end = "") {
  return `<div class="line-item"><div class="row between"><div class="min-width"><p class="item-title">${title}</p><small>${description}</small></div>${end}</div></div>`;
}
function table(headers, rows) {
  return `<div class="table-scroll"><table><thead><tr>${headers.map(text => `<th scope="col">${esc(text)}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${row.map(value => `<td>${value}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function safeWebsite(value) {
  if (!value) return "";
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? esc(url.href) : "";
  } catch { return ""; }
}

function auth(error = "") {
  if (["recover", "reset", "receipt"].includes(state.authMode)) return alternateAuth(error);
  const isRegistration = state.authMode === "register";
  root.innerHTML = `<div class="auth">
    <section class="auth-story">
      ${brand(true)}
      <div><h1>Make space for how you feel.</h1><p>A private place to check in, notice changes over time, and reach support on your terms.</p></div>
      <ol aria-label="What you can do"><li>Daily reflection</li><li>Personal trends</li><li>Consent-first support</li></ol>
    </section>
    <main id="content" class="auth-side"><div class="auth-form stack">
      ${brand(false)}
      <header><div class="eyebrow">Student well-being</div><h1>${isRegistration ? "Create your account" : "Welcome back"}</h1><p class="muted">${isRegistration ? "Create a student account and choose what you want to share." : "Sign in to your MindPulse workspace."}</p></header>
      ${error ? notice(error, "error") : ""}
      <form id="auth-form" class="stack-tight">
        ${isRegistration ? field("Full name", "full_name", "text", 'required minlength="2" maxlength="100" autocomplete="name"') : ""}
        ${field(isRegistration && state.appInfo?.requires_university_email ? "University email" : "Email", "email", "email", 'required autocomplete="email"')}
        ${isRegistration ? field(state.appInfo?.requires_university_email ? "Program of study" : "Program of study (optional)", "program", "text",
          `maxlength="120"${state.appInfo?.requires_university_email ? " required" : ""}`) : ""}
        ${field("Password", "password", "password", `required autocomplete="${isRegistration ? "new-password" : "current-password"}" ${isRegistration ? 'minlength="8"' : ""}`)}
        ${isRegistration ? `<div class="notice">Chat and check-ins are saved to your account. Sharing is off initially and can be changed in Privacy.</div>${check("I agree to store my entries in this account", "Only enter information you want this research prototype to retain.", "accept", false).replace('name="accept"', 'name="accept" required')}
        ${check("Analyze my well-being patterns", "Uses check-ins and chat signals to estimate your personal trends. You can pause analysis in Privacy.", "analysis", false)}` : ""}
        <button class="button wide">${isRegistration ? "Create student account" : "Sign in"}</button>
        <p id="auth-error" class="notice error" role="alert" hidden></p>
      </form>
      <div class="row"><small>${isRegistration ? "Already registered?" : "New to MindPulse?"}</small>${button(isRegistration ? "Sign in" : "Create an account", "toggle-auth", "", "ghost")}</div>
      ${!isRegistration && state.appInfo?.email_recovery ? button("Forgot password?", "recover", "", "ghost") : ""}
      ${!isRegistration ? button("Check a deletion receipt", "receipt", "", "ghost") : ""}
      <p class="auth-footer">MindPulse is a non-clinical university research prototype.</p>
    </div></main>
  </div>`;
}

function alternateAuth(error) {
  const { authMode, receipt } = state;
  const recovery = authMode === "recover";
  const reset = authMode === "reset";
  const title = recovery ? "Recover your account" : reset ? "Choose a new password" : "Check a deletion receipt";
  root.innerHTML = `<main id="content" class="auth-side full-height"><section class="auth-form stack">
    ${brand(false)}<h1>${title}</h1>${error ? notice(error, "error") : ""}
    <form id="account-public-form" class="stack-tight">
      ${recovery ? field("Account email", "email", "email", 'required autocomplete="email"')
      : reset ? field("New password", "password", "password", 'required minlength="8" autocomplete="new-password"')
      : field("Private receipt", "receipt", "text", `required minlength="20" value="${esc(receipt)}"`)}
      <button class="button">${recovery ? "Send reset link" : reset ? "Reset password" : "Check status"}</button>
    </form><p id="public-result" class="notice" role="status" hidden></p>
    ${button("Back to sign in", "login-view", "", "secondary")}
  </section></main>`;
}

function shell() {
  const active = state.page === "checkin" ? "home" : state.page;
  root.innerHTML = `<div class="shell">
    <aside class="sidebar">
      ${brand(false)}
      <nav aria-label="Workspace">${navigation[state.user.role].map(([page, label, glyph]) =>
        `<button type="button" data-page="${page}" ${active === page ? 'aria-current="page"' : ""}>${icon(glyph)}<span>${label}</span></button>`).join("")}</nav>
      <div class="sidebar-footer stack-tight">
        <div class="user-card"><span class="avatar" aria-hidden="true">${esc(state.user.full_name.slice(0, 1).toUpperCase())}</span><div><strong title="${esc(state.user.full_name)}">${esc(state.user.full_name)}</strong><small>${esc(state.user.role)}</small></div></div>
        ${button("Sign out", "logout", "", "secondary wide")}
      </div>
    </aside>
    <main id="content" class="content stack" tabindex="-1"></main>
  </div>`;
}
function stat(name, value, detail, glyph, color = "") {
  return `<section class="card stat"><span class="stat-icon ${color}">${icon(glyph)}</span><strong>${value}</strong><small>${esc(name)} · ${esc(detail)}</small></section>`;
}
function chart(rows, metric) {
  const config = {
    self_rated_stress: [0, 10, "/10"],
    workload: [0, 10, "/10"],
    sleep_hours: [0, 24, " h"],
    activity_score: [0, 10, "/10"],
    avg_sentiment: [-1, 1, ""],
  };
  const [min, max, unit] = config[metric];
  const values = rows.filter(row => Number.isFinite(row[metric]));
  if (!values.length) return empty("No observations for this signal in the selected period.");
  const times = values.map(row => utcDate(row.date).getTime());
  const distance = times.at(-1) - times[0];
  const points = values.map((row, i) => [
    distance === 0 ? 300 : 42 + (times[i] - times[0]) / distance * 542,
    146 - (row[metric] - min) / (max - min) * 126,
  ]);
  const ticks = [max, (min + max) / 2, min];
  const line = points.map(point => point.map(value => value.toFixed(2)).join(",")).join(" ");
  return `<div class="chart">
    <svg viewBox="0 0 612 177" role="img" aria-label="${signalNames[metric]} over time">
      ${ticks.map((tick, index) => `<line x1="42" x2="584" y1="${20 + index * 63}" y2="${20 + index * 63}" stroke="#e9e7f2"/><text x="28" y="${24 + index * 63}" text-anchor="end">${tick}</text>`).join("")}
      ${points.length > 1 ? `<polyline points="${line}" fill="none" stroke="#644bdc" stroke-width="3" stroke-linejoin="round"/>` : ""}
      ${points.map(([x,y], i) => `<circle cx="${x}" cy="${y}" r="4.5" fill="#fff" stroke="#644bdc" stroke-width="2"><title>${day(values[i].date)} · ${values[i][metric]}${unit}</title></circle>`).join("")}
      <text x="42" y="169">${day(values[0].date)}</text>
      ${points.length > 1 ? `<text x="584" y="169" text-anchor="end">${day(values.at(-1).date)}</text>` : ""}
    </svg>
    <details><summary>View observation table</summary>${table(["Date (UTC)", signalNames[metric]], values.map(row => [day(row.date), shown(row[metric]) + unit]))}</details>
  </div>`;
}

async function overview() {
  const [risk, history, streak] = await Promise.all([
    request("/risk/status"), request("/behavior/history?days=7"), request("/behavior/streak"),
  ]);
  const today = new Date().toISOString().slice(0, 10);
  const checkin = history.find(row => row.date.slice(0, 10) === today);
  return `<section class="hero"><span class="hero-orbit" aria-hidden="true"></span><div class="eyebrow">Your well-being space</div><h1>Hello, ${esc(first(state.user.full_name))}.</h1><p>A daily check-in helps you see how sleep, workload, and stress change over time.</p>${navButton(checkin ? "Edit today’s check-in" : "Start today’s check-in", "checkin", "check")}</section>
    <div class="cards">
      ${stat("Today’s check-in", checkin ? "Complete" : "Ready to start", "Updates daily (UTC)", "check")}
      ${stat("Check-in streak", `${streak.streak} ${streak.streak === 1 ? "day" : "days"}`, "Consecutive days", "sun", "amber")}
      ${stat("Well-being indicator", risk.status === "analysis_paused" ? "Analysis paused" : esc(display(risk.risk_level)),
        risk.status === "analysis_paused" ? "Manage in Privacy" : baselineProgress(risk) || (risk.weighted_score == null ? "Waiting for comparable data" : `${risk.consecutive_days_at_level} days at observed level`), "pulse", "green")}
    </div>
    <div class="split">
      <section class="card stack-tight"><div class="row between"><h2>Stress this week</h2>${navButton("View trends", "trends", "", "ghost")}</div>${chart(history, "self_rated_stress")}</section>
      ${card("What your indicator means", `<p>${esc(risk.message)}</p>${risk.observed_level ? `<div class="row">${badge(risk.observed_level)}<small>Observed level · score ${risk.weighted_score.toFixed(3)}</small></div>` : ""}
      ${["MEDIUM", "HIGH"].includes(risk.observed_level) ? navButton("Explore support options", "support", "heart", "secondary") : ""}
      ${navButton("See how it is calculated", "trends", "", "ghost")}`)}
    </div>`;
}
async function checkinPage() {
  let saved;
  try { saved = await request("/behavior/checkin/today"); } catch (error) {
    if (error.status !== 404) throw error;
  }
  const sliders = [
    ["self_rated_stress", "Stress", 1, 10, 1, 5, "Low stress", "High stress"],
    ["workload", "Workload", 1, 10, 1, 5, "Light", "Heavy"],
    ["sleep_hours", "Sleep last night", 0, 24, .5, 7, "0 hours", "24 hours"],
    ["activity_score", "Physical activity", 0, 10, 1, 5, "None", "Very active"],
  ];
  return `${header("Daily check-in", "One record per day. You can revise today’s answers.", navButton("Back to overview", "home", "", "secondary"))}
    <div class="split"><form id="checkin-form" class="card stack">
      ${sliders.map(([name,label,min,max,step,value,left,right]) => `<label class="range"><span class="row between"><strong>${label}</strong><output>${saved?.[name] ?? value}</output></span><input type="range" name="${name}" aria-label="${label}" min="${min}" max="${max}" step="${step}" value="${saved?.[name] ?? value}"><span class="row between"><small>${left}</small><small>${right}</small></span></label>`).join("")}
      <button class="button">Save check-in</button>
    </form>${card("Your entries are private", `<p class="muted">Your check-in contributes to your personal baseline. Privacy controls what summaries can be shared.</p>${navButton("Review privacy choices", "privacy", "lock", "secondary")}`)}</div>`;
}
async function trends() {
  const days = state.trendDays;
  const [history, sentiment, risk] = await Promise.all([
    request(`/behavior/history?days=${days}`),
    request(`/sentiment/daily?days=${days}`),
    request("/risk/status"),
  ]);
  const rows = state.metric === "avg_sentiment" ? sentiment : history;
  const metricButtons = Object.keys(signalNames).slice(0, 5).map(metric =>
    button(signalNames[metric], "metric", `data-value="${metric}" aria-pressed="${state.metric === metric}"`, "")).join("");
  const period = [7, 30, 90].map(value => button(`${value} days`, "period", `data-value="${value}" aria-pressed="${days === value}"`, "")).join("");
  const model = { vader: "VADER sentiment", transformer: "Transformer emotion model", disabled: "Sentiment is disabled" }[state.appInfo?.sentiment];
  const explanation = Object.entries(risk.raw_components || {}).map(([key, value]) =>
    `<div class="stack-tight"><span class="row between"><strong>${esc(signalNames[key] || key)}</strong><small>${Math.round(value * 100)}%</small></span><progress max="1" value="${value}" aria-label="${esc(signalNames[key] || key)} deviation"></progress></div>`).join("");
  return `${header("Your trends", "Compare recent check-ins with your own pattern.", `<div class="segmented" aria-label="Date range">${period}</div>`)}
    <div class="split"><section class="card stack"><h2>${signalNames[state.metric]}</h2><div class="segmented" aria-label="Signal">${metricButtons}</div>
    ${chart(rows, state.metric)}${state.metric === "avg_sentiment" && model ? `<small>${model} · English-language signals · scale −1 to 1</small>` : ""}</section>
    ${card("How the indicator is calculated", `<p>${esc(risk.message)}</p>${baselineProgress(risk) ? `<p class="muted">${esc(baselineProgress(risk))}. Your baseline is built from check-ins before today.</p>` : ""}${explanation ? `<div class="stack-tight">${explanation}</div><small>Larger bars show a larger change in the direction associated with strain, such as higher stress or lower sleep, compared with your usual pattern.</small>` : ""}<small>Experimental well-being indicator. Clinical assessment requires a qualified professional.</small>`)}</div>`;
}

async function chat() {
  const sessions = await request("/chat/sessions");
  const selected = sessions.find(item => id(item) === state.chatSession) || sessions[0];
  state.chatSession = selected ? id(selected) : "";
  const messages = selected ? await request(`/chat/sessions/${state.chatSession}/messages`) : [];
  const latestReply = messages.findLast(message => message.sender === "assistant");
  const draft = selected?.checkin_draft;
  return `${header("Reflection chat", "Talk through university life and what’s on your mind.")}
    <section class="card stack">
      <div class="row between"><div><h2>MindPulse guide</h2><small>You can write in English or Roman Urdu.</small></div>
      ${sessions.length > 1 ? `<label class="field">Conversation history<select id="chat-history">${sessions.map(item => `<option value="${esc(id(item))}" ${id(item) === state.chatSession ? "selected" : ""}>${stamp(item.last_message_at)} · ${esc(item.status)}</option>`).join("")}</select></label>` : ""}</div>
      <div class="chat-log" id="chat-log" role="log" aria-label="Conversation">
        ${messages.length ? messages.map(message => `<div class="message ${message.sender === "student" ? "student" : ""}"><small>${message.sender === "student" ? "" : "MindPulse"}${message.synthetic ? (message.sender === "student" ? "Demo message" : " · Demo reply") : ""}</small>${message.sender === "student" && !message.synthetic ? "" : "<br>"}${esc(message.text)}</div>`).join("")
        : '<p class="message">How has university life been for you today?</p>'}
      </div>
      ${draft?.status === "collecting" ? '<p class="notice">A check-in is in progress. Reply with a number to continue, or type “cancel check-in” to clear the draft. You can still chat in the meantime.</p>' : ""}
      ${draft?.status === "awaiting_confirmation" ? `<div class="notice stack-tight"><strong>Review your daily check-in</strong>
      <span>Stress ${draft.values.stress}/10 · workload ${draft.values.workload}/10 · sleep ${draft.values.sleep_hours} h · activity ${draft.values.activity}/10</span>
      <div class="row">${["confirm", "edit", "cancel"].map(action => button(display(action), "chat-checkin", `data-value="${action}"`, action === "confirm" ? "" : "secondary")).join("")}</div></div>` : ""}
      ${latestReply?.response_mode === "hosted" ? "<small>Latest reply used hosted AI.</small>" : ""}
      <form id="chat-form" class="chat-compose"><input name="text" aria-label="Message" placeholder="Write a message" required maxlength="2000"><button class="button">Send</button></form>
      <div class="row">${button("Start a guided check-in", "chat-prompt", 'data-value="Start check-in"', "secondary")}</div>
      <small>Chat is private to your account. The assistive guide is designed for everyday well-being reflection.</small>
    </section>`;
}

async function support() {
  const [counselors, resources, referrals] = await Promise.all([
    request("/referral/counselors"), request("/referral/external-resources"), request("/referral/requests/mine"),
  ]);
  return `${header("Find support", "Browse support options and decide whether to reach out.")}
    <div class="split equal">
      ${card("University counseling", counselors.length ? counselors.map(item => listItem(esc(item.full_name), esc([item.specialization, item.availability].filter(Boolean).join(" · ")), button(item.slots?.length ? "Request appointment" : "Request support", "referral-dialog", `data-id="${esc(id(item))}" data-name="${esc(item.full_name)}" data-slots="${esc(JSON.stringify(item.slots || []))}"`, "secondary"))).join("") : empty("No university counselors are listed yet."), "University-affiliated support")}
      ${card("External support", resources.length ? resources.map(item => {
        const site = safeWebsite(item.website_url);
        const href = site || (item.contact_email ? `mailto:${esc(item.contact_email)}` : "");
        const source = safeWebsite(item.rating_source);
        return listItem(esc(item.name), `${esc(`${item.specialization} · ${item.cost_description}`)}${item.rating && source ? ` · <a href="${source}" target="_blank" rel="noopener noreferrer">${shown(item.rating)}/5 source</a>` : ""}`, href ? `<a class="button secondary" href="${href}" target="_blank" rel="noopener noreferrer">View profile</a>` : "");
      }).join("") : empty("No external support resources are currently listed."))}
    </div>
    ${card("Your requests", referrals.length ? referrals.map(item => listItem(item.slot_start ? "Appointment request" : "University support request",
      item.slot_start ? `${appointmentTime(item.slot_start)}${item.status === "requested" ? " · Waiting for counselor confirmation" : ""}` : `Requested ${stamp(item.requested_at)}`, badge(item.status))).join("") : empty("You have no support requests."))}`;
}
async function privacy() {
  const [consent, alerts, profile, parents] = await Promise.all([
    request("/consent/me"), request("/dashboard/student/alerts"), request("/account/profile"), request("/account/parents"),
  ]);
  return `${header("Privacy & sharing", "Choose which summaries can reach your support network.")}
  <div class="split"><section class="card stack"><h2>Sharing preferences</h2><form id="privacy-form" class="stack">
    ${check("Analyze my well-being patterns", "Pause sentiment, personal risk scoring, and summary sharing when switched off.", "allow_wellbeing_analysis", consent.allow_wellbeing_analysis)}
    ${state.appInfo?.hosted_chat || consent.allow_hosted_chat ? check("Allow hosted AI replies", "Recent chat messages may be sent to the configured AI provider to write a reply. Risk scoring uses separate local analysis.", "allow_hosted_chat", consent.allow_hosted_chat) : ""}
    ${check("Share with a linked parent", "Your linked parent can see a recent stress and sleep summary, your latest well-being status, and any visible sustained-pattern notices. Turn this off to hide the summary.", "share_summary_with_parent", consent.share_summary_with_parent)}
    ${check("Share with university support", state.user.is_fast_student ? "Allows sustained-pattern notices under the support policy and includes your indicator in aggregate university reporting. Turn this off to withdraw permission for both." : "Available to accounts with an eligible university email domain.", "share_with_university_support", consent.share_with_university_support, !state.user.is_fast_student)}
    ${check("Allow referral requests", "The assigned counselor can see your name, request status, and selected time after you send a request. Turn this off to hide your requests from the counselor.", "allow_referral_data_share", consent.allow_referral_data_share)}
    <button class="button">Save privacy choices</button>
    <small>${consent.reviewed_at ? `Last reviewed ${stamp(consent.reviewed_at)}` : "Sharing is off unless you choose to enable it."}</small>
  </form></section>
  ${card("What gets shared", `<p>Chat and individual check-in details stay in the student workspace. Parent summaries and counselor notices depend on your current sharing choices.</p><p class="muted">Cohort statistics appear only when the minimum number of eligible participants is met.</p>`)}
  </div>
  <div class="split equal">
    <section class="card stack-tight"><h2>Student profile</h2><form id="profile-form" class="stack-tight">
      ${field("Program of study", "program", "text", `maxlength="120" value="${esc(profile.program)}"`)}
      ${field("Typical sleep (hours)", "typical_sleep_hours", "number", `min="0" max="24" step=".5" value="${esc(profile.typical_sleep_hours)}"`)}
      ${field("Typical workload (1–10)", "typical_workload", "number", `min="1" max="10" step="1" value="${esc(profile.typical_workload)}"`)}
      ${field("Optional reminder time on this device", "reminder_time", "time", `value="${esc(profile.reminder_time)}"`)}
      <button class="button">Save profile</button>
      <div class="row">${state.appInfo?.push_key ? button("Enable browser reminders", "push-on", "", "secondary") : ""}${button("Disable reminders", "push-off", "", "ghost")}</div>
      ${!state.appInfo?.push_key ? "<small>Browser push requires configuration by the deployment operator.</small>" : ""}
    </form></section>
    <section class="card stack-tight"><h2>Linked parents</h2>
      ${parents.length ? parents.map(parent => listItem(esc(parent.full_name), esc(parent.email), button("Unlink", "unlink-parent", `data-id="${esc(parent.parent_id)}"`, "secondary"))).join("") : empty("No parent accounts are linked.")}
      <form id="invite-form" class="stack-tight">${field("Parent account email", "parent_email", "email", "required")}<button class="button secondary">Create invitation</button></form>
      <p id="invite-result" class="notice" role="status" hidden></p><small>Share the code privately. The parent must accept it from the matching parent account.</small>
    </section>
  </div>
  ${card("Notification history", alerts.length ? alerts.map(item => listItem(`${esc(display(item.channel))} notice`, `${stamp(item.created_at)} · Stored in the in-app outbox`, badge(item.status))).join("") : empty("There are no queued notices for this account."))}
  ${card("Delete your account", `<p class="muted">Request removal of your profile, chat, check-ins, derived scores, and shared records. This takes effect immediately for account access.</p>${button("Request deletion", "delete-dialog", "", "danger")}`)}`;
}
async function family() {
  const students = await request("/dashboard/parent/students");
  return `${header("Family overview", "Limited summaries from linked students who have agreed to share.")}
    ${students.length ? students.map(student => card(esc(student.full_name), `<div class="cards">
      ${stat("Latest check-in", day(student.last_checkin_at), "UTC date", "check")}
      ${stat("Recent average stress", shown(student.average_stress), "Past 7 days", "pulse")}
      ${stat("Recent average sleep", student.average_sleep_hours == null ? "—" : `${shown(student.average_sleep_hours)} h`, "Past 7 days", "sun")}
      </div><div class="row">${student.latest_wellbeing_status ? badge(student.latest_wellbeing_status) : ""}</div>
      ${student.escalations.map(item => listItem("Sustained-pattern notice", esc(item.summary), badge(item.status))).join("")}`)).join("")
    : card("Shared summaries", empty("No linked students are currently sharing a summary."))}
    ${card("Accept an invitation", `<form id="accept-form" class="stack-tight">${field("Student invitation code", "code", "text", 'required minlength="20" maxlength="100"')}<button class="button">Accept invitation</button></form>`)}`;
}
async function counselor(isInbox) {
  const rows = await request(isInbox ? "/dashboard/counselor/escalations" : "/referral/requests/inbox");
  const title = isInbox ? "Counselor inbox" : "Support requests";
  const actionName = isInbox ? "alert-status" : "request-status";
  const nextStatuses = isInbox ? { new: ["acknowledged"], acknowledged: ["closed"] } :
    { requested: ["accepted", "declined"], accepted: ["completed"] };
  return `${header(title, isInbox ? "Review sustained-pattern notices with active student consent." : "Manage requests explicitly initiated by students.")}
    ${card(isInbox ? "Sustained-pattern notices" : "Assigned referrals", rows.length ? rows.map(item => {
      const buttons = (nextStatuses[item.status] || []).map(status =>
        button({ acknowledged: "Acknowledge", closed: "Close", accepted: "Accept", declined: "Decline", completed: "Complete" }[status], actionName,
          `data-id="${esc(id(item))}" data-value="${status}"`, "secondary")).join("");
      return `<div class="line-item stack-tight"><div class="row between"><strong>${esc(item.student_name || "Student")}</strong>${badge(item.status)}</div>
        <p>${isInbox ? esc(item.summary) : item.slot_start ? appointmentTime(item.slot_start) : `Requested ${stamp(item.requested_at)}`}</p>
        ${isInbox ? `<small>${item.consecutive_days} consecutive days · triggered ${day(item.trigger_date)}</small>` : ""}
        ${buttons ? `<div class="row">${buttons}</div>` : ""}</div>`;
    }).join("") : empty(isInbox ? "There are no visible notices." : "There are no active assigned requests."))}`;
}
async function availability() {
  const slots = await request("/referral/availability");
  return `${header("Counselor availability", "Publish the appointment times you can offer students.")}
    ${card("Upcoming times", slots.length ? slots.map(slot => listItem(appointmentTime(slot), "", button("Remove", "remove-slot", `data-value="${esc(slot)}"`, "secondary"))).join("") : empty("There are no future slots."))}
    ${card("Add a time", `<form id="slot-form" class="stack-tight">${field("Appointment time (Pakistan time)", "slot", "datetime-local", "required")}<button class="button">Publish time</button></form>`)}`;
}
async function cohort() {
  const data = await request("/dashboard/admin/overview");
  return `${header("University overview", "View opt-in cohort trends or use Accounts, Risk policy, Resources, and Audit to manage the service.")}
    ${data.suppressed ? card("Cohort reporting", `${notice("Cohort results are hidden until at least five eligible students have opted in and have a recent indicator.")}<p class="muted">The reporting window covers the last ${shown(data.period_days)} days.</p>`) : `<div class="cards">
    ${stat("Opted-in cohort", shown(data.cohort_size), "Recent observations", "group")}
    ${stat("Reporting period", `${shown(data.period_days)} days`, "Latest per student", "chart", "green")}
    ${stat("Suppression floor", "5 students", "Privacy threshold", "lock", "amber")}
    </div>${card("Risk distribution", `<p class="muted">${esc(data.message)}</p>
      ${Object.entries(data.risk_distribution).map(([level, count]) => `<div class="stack-tight"><div class="row between">${badge(level)}<strong>${shown(count)}</strong></div><progress max="${data.cohort_size}" value="${count}" aria-label="${esc(level)} cohort count"></progress></div>`).join("")}`)}</div>`}`;
}
async function accounts() {
  const rows = await request("/dashboard/admin/users");
  return `${header("Manage accounts", "Control account access. Account administration contains no well-being records.")}
    ${card("Accounts", rows.length ? table(["Name", "Email", "Role", "State", "Action"], rows.map(item =>
      [esc(item.full_name), esc(item.email), esc(display(item.role)), badge(item.is_active ? "on" : "off"),
        id(item) === id(state.user) ? "Your account" : button(item.is_active ? "Deactivate" : "Activate", "account-status", `data-id="${esc(id(item))}" data-value="${!item.is_active}"`, "secondary")])) : empty("No accounts found."))}`;
}
async function policy() {
  const policy = await request("/dashboard/admin/risk-configuration");
  const weights = Object.keys(signalNames).slice(5);
  const fields = [...weights, "low_max", "medium_max", "min_consecutive_days", "min_signal_coverage"];
  const names = { low_max: "Low threshold", medium_max: "High threshold", min_consecutive_days: "Consecutive days", min_signal_coverage: "Minimum signal coverage" };
  return `${header("Risk policy", "Review or adjust the prototype’s scoring parameters.")}
    <div class="split"><form id="policy-form" class="card stack-tight"><h2>Current policy</h2>
      ${fields.map(key => {
        const isDays = key === "min_consecutive_days";
        return field(names[key] || `${signalNames[key]} weight`, key, "number",
          `required value="${policy[key]}" step="${isDays ? "1" : ".001"}" min="${isDays ? "2" : ".001"}" max="${isDays ? "14" : "1"}"`);
      }).join("")}
      <button class="button">Save policy</button>
    </form>${card("How policy updates work", `<p>Weights must add up to 1. Low and high thresholds must be ordered. The consecutive-day requirement is applied before sustained notices are created.</p><p class="muted">These settings are experimental research parameters.</p>`)}</div>`;
}
async function resources() {
  const rows = await request("/dashboard/admin/support-resources");
  return `${header("Support directory", "Manage externally verified support listings.")}
    <div class="split"><section class="card stack-tight"><h2>Current resources</h2>
      ${rows.length ? rows.map(item => listItem(esc(item.name), esc(`${item.specialization} · ${item.cost_description}`),
        button(item.is_active ? "Deactivate" : "Activate", "resource-status", `data-id="${esc(id(item))}" data-value="${!item.is_active}"`, "secondary"))).join("") : empty("No resources have been added.")}
    </section><form id="resource-form" class="card stack-tight"><h2>Add verified resource</h2>
      ${field("Name", "name", "text", 'required minlength="2" maxlength="120"')}
      ${field("Specialization", "specialization", "text", 'required minlength="2" maxlength="160"')}
      ${field("Cost information", "cost_description", "text", 'required minlength="2" maxlength="120"')}
      ${field("Website", "website_url", "url")}${field("Email", "contact_email", "email")}
      ${field("Verified external rating (optional)", "rating", "number", 'min="1" max="5" step=".1"')}
      ${field("Rating source URL", "rating_source", "url")}
      <button class="button">Publish resource</button>
    </form></div>`;
}
async function audit() {
  const rows = await request("/dashboard/admin/audit");
  return `${header("Audit activity", "Recent administrative and workflow events.")}
    ${card("Recent events", rows.length ? table(["Event", "Actor", "Status", "Time"], rows.map(item =>
      [esc(display(item.action)), esc(display(item.actor_type)), shown(item.status), stamp(item.created_at)])) : empty("There are no audit events to show."))}`;
}

const pages = { home: overview, checkin: checkinPage, trends, chat, support, privacy, family,
  inbox: () => counselor(true), requests: () => counselor(false), availability, cohort, accounts, policy, resources, audit };

async function render({ focus = false } = {}) {
  if (!state.user) return auth();
  const version = ++renderVersion;
  shell();
  const content = document.querySelector("#content");
  content.innerHTML = '<div class="card muted" role="status">Loading…</div>';
  try {
    const markup = await pages[state.page]();
    if (version !== renderVersion) return;
    content.innerHTML = markup;
    if (focus) content.focus({ preventScroll: true });
    const log = document.querySelector("#chat-log");
    if (log) log.scrollTop = log.scrollHeight;
  } catch (error) {
    if (version !== renderVersion) return;
    if (error.status === 401) {
      endSession();
      auth("Your session expired. Sign in to continue.");
      return;
    }
    content.innerHTML = `${notice(error.message, "error")}${button("Try again", "retry", "", "secondary")}`;
  }
}
function openPage(page) {
  if (!state.user) return;
  const allowed = navigation[state.user.role].some(item => item[0] === page) ||
    (state.user.role === "student" && page === "checkin");
  if (!allowed) return;
  state.page = page;
  window.scrollTo(0, 0);
  return render({ focus: true });
}
function showUser(user) {
  state.user = user;
  state.page = navigation[user.role][0][0];
  render();
}
function endSession() {
  signOut();
  renderVersion += 1;
  Object.assign(state, defaultStates, { user: null, page: "", authMode: "login" });
}

async function enableReminders() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    throw new Error("This browser does not support browser reminders.");
  }
  const time = document.querySelector('[name="reminder_time"]')?.value;
  if (!time) throw new Error("Choose and save a reminder time first.");
  if (await Notification.requestPermission() !== "granted") throw new Error("Notification permission is required.");
  const registration = await navigator.serviceWorker.register("/push-worker.js");
  await navigator.serviceWorker.ready;
  const encodedKey = state.appInfo.push_key.replace(/-/g, "+").replace(/_/g, "/");
  const key = Uint8Array.from(atob(encodedKey), char => char.charCodeAt(0));
  const subscription = await registration.pushManager.getSubscription() ||
    await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  const { endpoint, keys } = subscription.toJSON();
  await request("/account/reminders", {
    method: "PUT",
    body: { endpoint, keys, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone },
  });
}

async function disableReminders() {
  await request("/account/reminders", { method: "DELETE" });
  const registration = await navigator.serviceWorker?.getRegistration();
  const subscription = await registration?.pushManager.getSubscription();
  await subscription?.unsubscribe();
}

async function sendChat(text) {
  const response = await request("/chat/message", { method: "POST", body: { text } });
  state.chatSession = response.session_id;
  if (state.page === "chat") await render();
}
async function runMutation(buttonElement, run, message) {
  buttonElement.disabled = true;
  try {
    await run();
    if (message) say(message);
  } catch (error) {
    say(error.message);
  } finally {
    buttonElement.disabled = false;
  }
}
root.addEventListener("input", event => {
  if (event.target.type === "range") event.target.closest("label").querySelector("output").value = event.target.value;
});
root.addEventListener("change", event => {
  if (event.target.id === "chat-history") {
    state.chatSession = event.target.value;
    render();
  }
});
root.addEventListener("click", event => {
  const control = event.target.closest("button");
  if (!control) return;
  const { page, action, value, id: itemId, name } = control.dataset;
  if (page) return openPage(page);
  if (action === "toggle-auth") {
    state.authMode = state.authMode === "login" ? "register" : "login";
    return auth();
  }
  if (["recover", "receipt", "login-view"].includes(action)) {
    state.authMode = action === "login-view" ? "login" : action;
    return auth();
  }
  if (action === "logout") { endSession(); return auth(); }
  if (action === "retry") return render();
  if (action === "period" || action === "metric") {
    if (action === "period") state.trendDays = Number(value);
    else state.metric = value;
    return render();
  }
  if (action === "chat-prompt") return runMutation(control, () => sendChat(value));
  if (action === "push-on") return runMutation(control, enableReminders, "Browser reminders enabled.");
  if (action === "push-off") return runMutation(control, disableReminders, "Browser reminders disabled.");
  if (action === "unlink-parent") return runMutation(control, async () => {
    await request(`/account/parents/${encodeURIComponent(itemId)}`, { method: "DELETE" });
    await render();
  }, "Parent account unlinked.");
  if (action === "delete-dialog") {
    const dialog = document.createElement("dialog");
    dialog.className = "card";
    dialog.innerHTML = `<form id="deletion-form" class="stack">
      <h2>Delete your account?</h2><p>Your account will be disabled and its data scheduled for permanent removal. Save the private receipt to check when processing finishes.</p>
      ${field("Current password", "password", "password", 'required autocomplete="current-password"')}
      <div class="row end">${button("Cancel", "close-dialog", "", "secondary")}<button class="button danger">Confirm deletion</button></div>
    </form>`;
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    root.append(dialog);
    dialog.showModal();
    return;
  }
  if (action === "remove-slot") return runMutation(control, async () => {
    const current = await request("/referral/availability");
    await request("/referral/availability", { method: "PUT", body: {
      slots: current.filter(slot => slot !== value).map(slot => utcDate(slot).toISOString()),
    }});
    await render();
  }, "Appointment time removed.");
  if (action === "chat-checkin") return runMutation(control, async () => {
    const result = await request("/chat/checkin/confirm", {
      method: "POST", body: { session_id: state.chatSession, action: value },
    });
    if (result.message) say(result.message);
    await render();
  }, value === "confirm" ? "Check-in saved." : "");
  if (action === "referral-dialog") {
    const slots = JSON.parse(control.dataset.slots || "[]");
    const dialog = document.createElement("dialog");
    dialog.className = "card";
    dialog.innerHTML = `<form id="referral-form" class="stack">
      <h2>Request support from ${esc(name)}</h2><p>The assigned counselor will see your name and request status.</p>
      ${slots.length ? `<label class="field">Appointment time<select name="slot_start" required><option value="">Select a time</option>${slots.map(slot => `<option value="${utcDate(slot).toISOString()}">${appointmentTime(slot)}</option>`).join("")}</select></label><small>Your appointment is confirmed once the counselor accepts your request.</small>` : ""}
      ${check("I want to send this request", "Enable referral sharing in Privacy before submitting.", "confirmed", false).replace('name="confirmed"', 'name="confirmed" required')}
      <input name="counselor_id" type="hidden" value="${esc(itemId)}"><div class="row end">${button("Cancel", "close-dialog", "", "secondary")}<button class="button">Send request</button></div>
    </form>`;
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    root.append(dialog);
    dialog.showModal();
    return;
  }
  if (action === "close-dialog") return control.closest("dialog").close();
  const mutations = {
    "alert-status": ["/dashboard/counselor/escalations", { status: value }],
    "request-status": ["/referral/requests", { status: value }],
    "account-status": ["/dashboard/admin/users", { is_active: value === "true" }],
    "resource-status": ["/dashboard/admin/support-resources", { is_active: value === "true" }],
  };
  if (mutations[action]) {
    const [path, body] = mutations[action];
    return runMutation(control, async () => {
      await request(`${path}/${encodeURIComponent(itemId)}`, { method: "PATCH", body });
      await render();
    }, "Changes saved.");
  }
});
root.addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.target;
  const control = form.querySelector("button:not([type='button'])");
  const data = Object.fromEntries(new FormData(form));
  if (form.id === "auth-form") {
    const message = form.querySelector("#auth-error");
    message.hidden = true;
    control.disabled = true;
    try {
      if (state.authMode === "register") await request("/auth/register", {
        method: "POST", public: true, body: {
          email: data.email, password: data.password, full_name: data.full_name,
          program: data.program || null, role: "student",
          allow_wellbeing_analysis: data.analysis === "on",
        },
      });
      showUser(await login(data.email, data.password));
    } catch (error) {
      message.textContent = error.message;
      message.hidden = false;
    } finally { control.disabled = false; }
    return;
  }
  if (form.id === "account-public-form") return runMutation(control, async () => {
    const output = document.querySelector("#public-result");
    if (state.authMode === "recover") {
      const result = await request("/account/reset/request", { method: "POST", public: true, body: { email: data.email } });
      output.textContent = result.message;
    } else if (state.authMode === "reset") {
      await request("/account/reset/confirm", {
        method: "POST", public: true, body: { token: state.resetToken, password: data.password },
      });
      state.resetToken = "";
      state.authMode = "login";
      auth();
      say("Password updated. Sign in with your new password.");
      return;
    } else {
      const result = await request("/account/deletion/status", { method: "POST", public: true, body: { receipt: data.receipt } });
      output.textContent = result.status === "complete"
        ? `Your active account data was removed on ${stamp(result.completed_at)}.`
        : `Your deletion request is pending. It was received on ${stamp(result.requested_at)}.`;
    }
    output.hidden = false;
  });
  if (form.id === "chat-form") {
    if (data.text.trim()) await runMutation(control, () => sendChat(data.text.trim()));
    return;
  }
  if (form.id === "checkin-form") return runMutation(control, async () => {
    const body = Object.fromEntries(Object.entries(data).map(([key, value]) => [key, Number(value)]));
    await request("/behavior/checkin", { method: "POST", body });
    await openPage("home");
  }, "Check-in saved.");
  if (form.id === "privacy-form") return runMutation(control, async () => {
    const current = await request("/consent/me");
    const body = {
      share_summary_with_parent: data.share_summary_with_parent === "on",
      share_with_university_support: data.share_with_university_support === "on",
      allow_referral_data_share: data.allow_referral_data_share === "on",
      allow_wellbeing_analysis: data.allow_wellbeing_analysis === "on",
      allow_hosted_chat: data.allow_hosted_chat === "on",
      parent_phone: current.parent_phone, parent_name: current.parent_name,
    };
    await request("/consent/me", { method: "PUT", body });
    await render();
  }, "Privacy choices saved.");
  if (form.id === "profile-form") return runMutation(control, async () => {
    await request("/account/profile", { method: "PUT", body: {
      program: data.program || null,
      typical_sleep_hours: data.typical_sleep_hours === "" ? null : Number(data.typical_sleep_hours),
      typical_workload: data.typical_workload === "" ? null : Number(data.typical_workload),
      reminder_time: data.reminder_time || null,
    }});
    await render();
  }, "Profile saved.");
  if (form.id === "invite-form") return runMutation(control, async () => {
    const invite = await request("/account/parents/invite", { method: "POST", body: data });
    const output = document.querySelector("#invite-result");
    output.textContent = `Invitation code: ${invite.code} · expires ${stamp(invite.expires_at)}`;
    output.hidden = false;
  });
  if (form.id === "accept-form") return runMutation(control, async () => {
    await request("/account/parents/accept", { method: "POST", body: { code: data.code.trim() } });
    await render();
  }, "Invitation accepted.");
  if (form.id === "deletion-form") return runMutation(control, async () => {
    const result = await request("/account/deletion", { method: "POST", body: { password: data.password } });
    form.closest("dialog").close();
    endSession();
    state.receipt = result.receipt;
    state.authMode = "receipt";
    auth();
  }, "Deletion requested. Save your private receipt.");
  if (form.id === "referral-form") return runMutation(control, async () => {
    await request("/referral/requests", {
      method: "POST", body: { counselor_id: data.counselor_id, student_confirmed: data.confirmed === "on", slot_start: data.slot_start || null },
    });
    form.closest("dialog").close();
    await render();
  }, "Support request submitted.");
  if (form.id === "slot-form") return runMutation(control, async () => {
    const current = await request("/referral/availability");
    await request("/referral/availability", { method: "PUT", body: {
      slots: [...current.map(slot => utcDate(slot).toISOString()), new Date(`${data.slot}+05:00`).toISOString()],
    }});
    await render();
  }, "Appointment time published.");
  if (form.id === "policy-form") return runMutation(control, async () => {
    const body = Object.fromEntries(Object.entries(data).map(([key, value]) => [key, Number(value)]));
    await request("/dashboard/admin/risk-configuration", { method: "PUT", body });
    await render();
  }, "Risk policy saved.");
  if (form.id === "resource-form") return runMutation(control, async () => {
    const body = { ...data, website_url: data.website_url || null, contact_email: data.contact_email || null,
      rating: data.rating ? Number(data.rating) : null, rating_source: data.rating_source || null };
    await request("/dashboard/admin/support-resources", { method: "POST", body });
    await render();
  }, "Resource published.");
});

try { state.appInfo = await request("/app-info", { public: true }); } catch { /* Core sign-in remains available. */ }
if (location.hash.startsWith("#reset?")) {
  state.resetToken = new URLSearchParams(location.hash.slice(7)).get("token") || "";
  history.replaceState(null, "", location.pathname);
  state.authMode = "reset";
  auth();
} else if (hasSession()) {
  try { showUser(await request("/auth/me")); } catch (error) { auth(error.message); }
} else {
  auth();
}
