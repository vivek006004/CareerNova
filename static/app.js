// CareerNova AI frontend
const state = { token: localStorage.getItem("cn_token"), user: null, roles: [], profile: null, resumes: [], active: "dashboard" };

const $ = (sel, root = document) => root.querySelector(sel);
const view = () => $("#view");

async function api(path, { method = "GET", body, raw = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch("/api" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401) {
    logout();
    throw new Error("Session expired. Please log in again.");
  }
  if (!res.ok) {
    let msg = "Request failed";
    try { const data = await res.json(); msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail); } catch (_) {}
    throw new Error(msg);
  }
  return raw ? res : res.json();
}

function toast(text, bad = false) {
  const el = $("#toast");
  el.textContent = text;
  el.style.borderColor = bad ? "var(--bad)" : "var(--accent)";
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), 3200);
}

const esc = (s = "") => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const chips = (items, cls = "") => (items || []).map(i => `<span class="chip ${cls}">${esc(i)}</span>`).join("") || '<span class="muted">None</span>';

/* ---------- auth ---------- */

$("#loginForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const data = await api("/login", { method: "POST", body: { email: f.get("email"), password: f.get("password") } });
    await startSession(data.token, data.name);
  } catch (err) { showAuthError(err.message); }
});

$("#registerForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  try {
    const data = await api("/register", { method: "POST", body: { name: f.get("name"), email: f.get("email"), password: f.get("password") } });
    await startSession(data.token, data.name);
  } catch (err) { showAuthError(err.message); }
});

function showAuthError(msg) {
  $("#authInfo").classList.add("hidden");
  const el = $("#authError");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function showAuthInfo(msg) {
  $("#authError").classList.add("hidden");
  const el = $("#authInfo");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function hideAuthMessages() {
  $("#authError").classList.add("hidden");
  $("#authInfo").classList.add("hidden");
}

function showPhoneCode(code) {
  const box = $("#phoneCodeBox");
  if (!box) return;
  box.innerHTML = `<small>Your login code</small><strong>${esc(code)}</strong>`;
  box.classList.remove("hidden");
}

function hidePhoneCode() {
  const box = $("#phoneCodeBox");
  if (!box) return;
  box.innerHTML = "";
  box.classList.add("hidden");
}

function hidePhoneForm() {
  const phone = $("#phoneForm");
  if (phone) phone.classList.add("hidden");
  hidePhoneCode();
  const tabs = $("#authTabs");
  if (tabs) tabs.classList.remove("hidden");
}

function showLoginForm(email = "") {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.toggle("active", b.dataset.auth === "login"));
  hidePhoneForm();
  $("#forgotForm").classList.add("hidden");
  $("#registerForm").classList.add("hidden");
  $("#loginForm").classList.remove("hidden");
  if (email) $("#loginForm [name=email]").value = email;
}

document.querySelectorAll("[data-auth]").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.toggle("active", b === btn));
  hidePhoneForm();
  $("#loginForm").classList.toggle("hidden", btn.dataset.auth !== "login");
  $("#registerForm").classList.toggle("hidden", btn.dataset.auth !== "register");
  $("#forgotForm").classList.add("hidden");
  hideAuthMessages();
}));

$("#forgotLink").addEventListener("click", () => {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.remove("active"));
  hidePhoneForm();
  $("#loginForm").classList.add("hidden");
  $("#registerForm").classList.add("hidden");
  $("#forgotForm").classList.remove("hidden");
  $("#forgotForm").reset();
  $("#forgotStep2").classList.add("hidden");
  $("#forgotSubmit").textContent = "Send reset code";
  $("#forgotNote").textContent = "Type your email. We will send you a 6-digit code. The code works for 15 minutes.";
  const email = $("#loginForm [name=email]").value.trim();
  if (email) $("#forgotForm [name=email]").value = email;
  hideAuthMessages();
});

$("#forgotBack").addEventListener("click", () => { showLoginForm(); hideAuthMessages(); });

$("#forgotForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  const email = String(f.get("email") || "").trim();
  const step2 = !$("#forgotStep2").classList.contains("hidden");
  try {
    if (!step2) {
      const data = await api("/forgot-password", { method: "POST", body: { email } });
      $("#forgotStep2").classList.remove("hidden");
      $("#forgotSubmit").textContent = "Set new password";
      $("#forgotNote").textContent = "Type the 6-digit code and your new password. In local mode, the code shows in the server window.";
      showAuthInfo(data.message);
      return;
    }
    const code = String(f.get("code") || "").trim();
    const newPassword = String(f.get("new_password") || "");
    if (code.length !== 6) return showAuthError("Type the 6-digit code.");
    if (newPassword.length < 6) return showAuthError("Use a password of 6 or more characters.");
    const data = await api("/reset-password", { method: "POST", body: { email, code, new_password: newPassword } });
    $("#forgotForm").reset();
    $("#forgotStep2").classList.add("hidden");
    $("#forgotSubmit").textContent = "Send reset code";
    showLoginForm(email);
    showAuthInfo(data.message);
  } catch (err) { showAuthError(err.message); }
});

/* ---------- login with Google, Apple and phone ---------- */

const AUTH_ERRORS = {
  google_not_set: "Google login is not set up yet. Add CN_GOOGLE_CLIENT_ID and CN_GOOGLE_CLIENT_SECRET in .env, then restart the server. See README.",
  apple_not_set: "Apple login is not set up yet. Add the CN_APPLE_* keys in .env, then restart the server. See README.",
  google_cancelled: "Google login was cancelled. Please try again.",
  apple_cancelled: "Apple login was cancelled. Please try again.",
  google_failed: "Google login did not work. Please try again.",
  google_needs_https: "Google login needs an https link. On a phone, open the https site link (for example an ngrok or Cloudflare tunnel link) or set CN_PUBLIC_URL in .env. See README.",
  apple_failed: "Apple login did not work. Please try again.",
  state: "This login link is old or was used. Please try again.",
};

let socialProviders = { google: false, apple: false, phone: true, sms: false };

async function loadProviders() {
  try { socialProviders = await api("/auth/providers"); } catch (_) { /* keep the defaults */ }
  const hint = $("#googleHint");
  if (hint) hint.classList.toggle("hidden", !!socialProviders.google);
}

function startOAuth(provider) {
  const label = provider === "google" ? "Google" : "Apple";
  if (!socialProviders[provider]) {
    showAuthError(`${label} login is not set up yet. Add the ${provider === "google" ? "CN_GOOGLE_*" : "CN_APPLE_*"} keys in .env and restart the server. See README.`);
    return;
  }
  location.href = `/api/auth/${provider}/start`;
}

$("#googleBtn").addEventListener("click", () => startOAuth("google"));
const appleBtn = $("#appleBtn");
if (appleBtn) appleBtn.addEventListener("click", () => startOAuth("apple"));

$("#phoneBtn").addEventListener("click", () => {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.remove("active"));
  ["#loginForm", "#registerForm", "#forgotForm"].forEach(s => $(s).classList.add("hidden"));
  $("#authTabs").classList.add("hidden");
  $("#phoneForm").classList.remove("hidden");
  $("#phoneForm").reset();
  $("#phoneStep2").classList.add("hidden");
  hidePhoneCode();
  $("#phoneSubmit").textContent = "Send code";
  $("#phoneNote").textContent = socialProviders.sms
    ? "Type your phone number. We will send you a 6-digit code by SMS."
    : "Type your phone number. We will show your 6-digit code on this screen.";
  hideAuthMessages();
});

$("#phoneBack").addEventListener("click", () => { showLoginForm(); hideAuthMessages(); });

$("#phoneForm").addEventListener("submit", async e => {
  e.preventDefault();
  const f = new FormData(e.target);
  const step2 = !$("#phoneStep2").classList.contains("hidden");
  try {
    if (!step2) {
      const data = await api("/auth/phone/start", { method: "POST", body: { phone: String(f.get("phone") || "").trim() } });
      $("#phoneStored").value = data.phone;
      $("#phoneStep2").classList.remove("hidden");
      $("#phoneSubmit").textContent = "Verify and log in";
      if (data.dev_code) {
        // Local mode only (Twilio is not set up).
        showPhoneCode(data.dev_code);
        $("#phoneNote").textContent = "SMS is off, so your code is shown here. It works for 10 minutes.";
        hideAuthMessages();
      } else {
        hidePhoneCode();
        $("#phoneNote").textContent = `Type the 6-digit code we sent to ${data.phone}.`;
        showAuthInfo(data.message);
      }
      return;
    }
    const code = String(f.get("code") || "").trim();
    if (!/^\d{6}$/.test(code)) return showAuthError("Type the 6-digit code.");
    const data = await api("/auth/phone/verify", { method: "POST", body: { phone: $("#phoneStored").value, code } });
    await startSession(data.token, data.name);
  } catch (err) { showAuthError(err.message); }
});

$("#logoutBtn").addEventListener("click", () => logout());

function logout() {
  stopVoiceSession();
  if (state.token) api("/logout", { method: "POST" }).catch(() => {});
  localStorage.removeItem("cn_token");
  state.token = null; state.user = null;
  $("#appView").classList.add("hidden");
  $("#landingView").classList.remove("hidden");
  $("#authView").classList.remove("hidden");
  $("#logoutBtn").classList.add("hidden");
  $("#userLabel").textContent = "";
  $("#userAvatar").classList.add("hidden");
  $("#userAvatar").textContent = "";
  $("#sideMeta").innerHTML = "";
  showLoginForm();
  hideAuthMessages();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

/* ---------- session ---------- */

async function startSession(token, name) {
  state.token = token;
  localStorage.setItem("cn_token", token);
  hideAuthMessages();
  await boot(name);
}

async function boot() {
  state.user = await api("/me");
  const { roles } = await api("/roles");
  state.roles = roles;
  state.profile = await api("/profile");
  $("#landingView").classList.add("hidden");
  $("#appView").classList.remove("hidden");
  $("#logoutBtn").classList.remove("hidden");
  $("#userLabel").textContent = state.user.role === "admin" ? state.user.name + " (admin)" : state.user.name;
  $("#userAvatar").textContent = initials(state.user.name);
  $("#userAvatar").classList.remove("hidden");
  if (state.user.role === "admin" && state.active === "dashboard") state.active = "admin";
  buildNav();
  await render();
}

const STUDENT_SECTIONS = [
  ["dashboard", "Dashboard", "🏠"],
  ["profile", "My profile", "👤"],
  ["resume", "Resume builder", "📄"],
  ["analysis", "Resume analysis", "🔍"],
  ["interview", "Interview practice", "🎤"],
  ["aptitude", "Aptitude practice", "🧠"],
  ["jobs", "Job recommendations", "💼"],
  ["skillgap", "Skill gap analysis", "📈"],
];

function sections() {
  const list = STUDENT_SECTIONS.slice();
  if (state.user && state.user.role === "admin") list.push(["admin", "Admin dashboard", "🛠️"]);
  return list;
}

function initials(name = "") {
  return String(name).trim().split(/\s+/).slice(0, 2).map(w => w[0] || "").join("").toUpperCase() || "?";
}

function go(section) {
  state.active = section;
  buildNav();
  render();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderSideMeta() {
  const el = $("#sideMeta");
  if (!el || !state.user) return;
  const p = state.profile || {};
  const skills = Object.keys(p.skills || {}).length;
  el.innerHTML = `
    <div class="side-user">
      <span class="avatar big">${esc(initials(state.user.name))}</span>
      <div><b>${esc(state.user.name)}</b><small>${p.target_role ? esc(p.target_role) : "No target role set"}</small></div>
    </div>
    <div class="side-tip">${skills
      ? `<b>${skills}</b> skill${skills === 1 ? "" : "s"} in your profile.`
      : "Add your skills in My profile to get better job matches."}</div>`;
}

function buildNav() {
  $("#nav").innerHTML = sections().map(([key, label, icon]) =>
    `<button data-section="${key}" class="${state.active === key ? "active" : ""}"><span class="nav-ico">${icon}</span><span>${label}</span></button>`).join("");
  $("#nav").querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
    go(b.dataset.section);
  }));
  renderSideMeta();
}

function roleOptions(selected = "") {
  return state.roles.map(r => `<option value="${esc(r.name)}" ${r.name === selected ? "selected" : ""}>${esc(r.name)}</option>`).join("");
}

async function render() {
  stopVoiceSession();
  const map = {
    dashboard: renderDashboard, profile: renderProfile, resume: renderResume,
    analysis: renderAnalysis, interview: renderInterview, aptitude: renderAptitude,
    jobs: renderJobs, skillgap: renderSkillGap, admin: renderAdmin,
  };
  try { await map[state.active](); } catch (err) { view().innerHTML = `<p class="error">${esc(err.message)}</p>`; }
}

/* ---------- dashboard ---------- */

async function renderDashboard() {
  const d = await api("/dashboard");
  const p = state.profile || {};
  const firstName = state.user && state.user.name ? state.user.name.trim().split(/\s+/)[0] : "there";
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const score = Math.round(
    0.35 * d.average_resume_score + 0.35 * d.average_interview_score + 0.30 * d.average_aptitude_percent
  );
  const ring = Math.max(0, Math.min(100, score));
  const level = ring >= 75 ? "Interview ready" : ring >= 45 ? "Good progress" : ring > 0 ? "Getting started" : "Start your prep";
  const stats = [
    { icon: "📄", label: "Resume analyses", value: d.resume_analyses, note: `avg score ${d.average_resume_score}`, to: "analysis", tone: "blue" },
    { icon: "🎤", label: "Interview answers", value: d.interview_answers, note: `avg score ${d.average_interview_score}`, to: "interview", tone: "violet" },
    { icon: "🧠", label: "Aptitude tests", value: d.aptitude_tests, note: `avg ${d.average_aptitude_percent}%`, to: "aptitude", tone: "green" },
    { icon: "💼", label: "Saved jobs", value: d.saved_jobs, note: "in your job list", to: "jobs", tone: "amber" },
  ];
  const actions = [
    ["profile", "👤", "My profile", p.target_role ? `Target: ${esc(p.target_role)}` : "Set your target role and skills"],
    ["resume", "📄", "Resume builder", "Make a clean resume and save it as PDF"],
    ["interview", "🎤", "Interview practice", "Answer real questions with Nova"],
    ["aptitude", "🧠", "Aptitude test", "150 questions in Easy, Medium and Hard"],
    ["jobs", "💼", "Find jobs", "See jobs that match your skills"],
    ["skillgap", "📈", "Skill gap", "See what to learn next"],
  ];

  view().innerHTML = `
    <div class="dash-hero">
      <div class="dash-hello">
        <span class="hero-badge"><span class="pulse-dot"></span>${greet}, ${esc(firstName)}</span>
        <h2>Your career prep dashboard</h2>
        <p class="section-note">${p.target_role ? `Target role: <b>${esc(p.target_role)}</b>. ` : "Set your target role in My profile. "}Track your practice and keep moving toward your first job.</p>
        <div class="dash-cta">
          <button class="btn primary" type="button" data-go="interview">🎤 Practice interview</button>
          <button class="btn" type="button" data-go="jobs">💼 View job matches</button>
        </div>
      </div>
      <div class="readiness">
        <div class="ring" style="--p:${ring}"><span><b>${ring}%</b><small>${level}</small></span></div>
        <p class="muted">Readiness score from your resume, interview and aptitude results.</p>
      </div>
    </div>

    <div class="stats">
      ${stats.map(s => `
        <button class="stat stat-btn" type="button" data-go="${s.to}">
          <span class="stat-ico ${s.tone}">${s.icon}</span>
          <span class="muted">${s.label}</span>
          <b>${s.value}</b>
          <small class="muted">${s.note}</small>
        </button>`).join("")}
    </div>

    <div class="dash-cols daily-cols">
      <div class="card daily-card">
        <div class="daily-head">
          <h3 class="card-title">Today's goal</h3>
          <span class="streak-chip" title="Days in a row with practice. Login alone does not count.">🔥 ${d.streak || 0} active-day${d.streak === 1 ? "" : "s"} streak</span>
        </div>
        <div class="daily-bar${d.daily.all_done ? " full" : ""}"><span style="width:${d.daily.percent}%"></span></div>
        <p class="daily-line${d.daily.all_done ? " done" : ""}">${d.daily.all_done
          ? `All ${d.daily.total} tasks done today. Great work!`
          : `${d.daily.done} of ${d.daily.total} tasks done today · ${d.daily.total - d.daily.done} left`}</p>
        <div class="daily-tasks">
          ${d.daily.tasks.map(t => `
            <button class="daily-task${t.done ? " done" : ""}" type="button" data-go="${t.go}">
              <span class="task-check">${t.done ? "✓" : ""}</span>
              <span>${esc(t.label)}</span>
              <small>${t.done ? "Done" : "Start →"}</small>
            </button>`).join("")}
        </div>
      </div>
      <div class="card">
        <div class="daily-head">
          <h3 class="card-title">Badges</h3>
          <span class="muted">${d.badges.filter(b => b.earned).length}/${d.badges.length} earned</span>
        </div>
        <div class="badge-grid">
          ${d.badges.map(b => `
            <div class="badge${b.earned ? " earned" : ""}" title="${esc(b.note)}">
              <span class="badge-ico">${b.earned ? b.icon : "🔒"}</span>
              <b>${esc(b.name)}</b>
              <small>${esc(b.note)}</small>
            </div>`).join("")}
        </div>
      </div>
    </div>

    <div class="dash-cols">
      <div class="card">
        <h3 class="card-title">Quick actions</h3>
        <div class="quick-grid">
          ${actions.map(([key, icon, title, note]) => `
            <button class="quick" type="button" data-go="${key}">
              <span class="quick-ico">${icon}</span>
              <b>${title}</b>
              <small>${note}</small>
            </button>`).join("")}
        </div>
      </div>
      <div class="card">
        <h3 class="card-title">Recent activity</h3>
        ${d.activity.length
          ? `<ol class="timeline">${d.activity.map(a => `<li><span class="tl-dot"></span><div><p>${esc(a.detail)}</p><small>${esc(a.created_at)}</small></div></li>`).join("")}</ol>`
          : `<div class="empty-box"><b>No activity yet</b><p class="muted">Save your profile first. Then try an interview or an aptitude set.</p><button class="btn primary small" type="button" data-go="profile">Set up profile</button></div>`}
      </div>
    </div>`;

  view().querySelectorAll("[data-go]").forEach(el => el.addEventListener("click", () => go(el.dataset.go)));
}

/* ---------- profile ---------- */

async function renderProfile() {
  const p = state.profile;
  view().innerHTML = `
    <h2>My profile</h2>
    <p class="section-note">Your profile feeds the job recommendations and skill gap analysis.</p>
    <div class="card stack">
      <div class="row">
        <label>Education<input id="pEducation" value="${esc(p.education)}" placeholder="BCA" /></label>
        <label>Branch or stream<input id="pBranch" value="${esc(p.branch)}" placeholder="Computer Applications" /></label>
        <label>Target role<select id="pRole"><option value="">Select a role</option>${roleOptions(p.target_role)}</select></label>
      </div>
      <label>Career interests<input id="pInterests" value="${esc(p.interests)}" placeholder="Data analytics, backend development" /></label>
      <div>
        <div id="skillChips" style="margin-bottom:8px"></div>
        <div class="row">
          <label>Skill<select id="skillName">${[...new Set([...state.roles.flatMap(r => r.skills), "Communication", "Problem Solving", "Flutter"])].map(s => `<option>${esc(s)}</option>`).join("")}</select></label>
          <label>Level<select id="skillLevel"><option value="0">Not learned</option><option value="1" selected>Needs improvement</option><option value="2">Learned</option></select></label>
          <button class="btn" id="addSkill" type="button">Add skill</button>
        </div>
      </div>
      <div><button class="btn primary" id="saveProfile" type="button">Save profile</button></div>
    </div>`;

  const levels = { 0: "Not learned", 1: "Needs improvement", 2: "Learned" };
  const draw = () => {
    const skills = Object.entries(state.profile.skills || {});
    $("#skillChips").innerHTML = skills.length
      ? skills.map(([name, lvl]) => `<span class="chip ${lvl == 2 ? "good" : lvl == 1 ? "" : "bad"}" title="${levels[lvl]}">${esc(name)} · ${levels[lvl]} <a href="#" data-rm="${esc(name)}" style="color:inherit">×</a></span>`).join("")
      : '<span class="muted">No skills added yet.</span>';
    $("#skillChips").querySelectorAll("[data-rm]").forEach(a => a.addEventListener("click", e => {
      e.preventDefault();
      delete state.profile.skills[a.dataset.rm];
      draw();
    }));
  };
  draw();

  $("#addSkill").addEventListener("click", () => {
    state.profile.skills = state.profile.skills || {};
    state.profile.skills[$("#skillName").value] = Number($("#skillLevel").value);
    draw();
  });

  $("#saveProfile").addEventListener("click", async () => {
    try {
      await api("/profile", { method: "PUT", body: {
        education: $("#pEducation").value, branch: $("#pBranch").value,
        interests: $("#pInterests").value, target_role: $("#pRole").value,
        skills: state.profile.skills || {},
      }});
      state.profile = await api("/profile");
      renderSideMeta();
      toast("Profile saved.");
    } catch (err) { toast(err.message, true); }
  });
}

/* ---------- resume builder ---------- */

const blankResume = { education: [{}], projects: [{}], experience: [] };

const resumeTips = [
  "Keep it one page. Use one column and plain headings like Summary, Skills, Projects, Education.",
  "Write each point as: action verb + what you did + tool + result. Add a number when you can.",
  "Add the skills from the job post. Group them by type, for example Languages, Libraries, Tools.",
  "As a fresher, put Projects above Education. Two or three good projects are enough.",
  "No photo, no skill bars, no graphics. Send a text PDF named Firstname_Lastname_Resume.pdf.",
];

function savedResumeList(resumes) {
  return resumes.length
    ? `<ul class="clean">${resumes.map(r => `<li>${esc(r.title)}<small>${esc(r.created_at)}</small></li>`).join("")}</ul>`
    : '<p class="muted">No saved resume yet.</p>';
}

async function renderResume() {
  const { resumes } = await api("/resumes");
  state.resumes = resumes;
  const p = state.profile;

  view().innerHTML = `
    <h2>Resume builder</h2>
    <p class="section-note">Fill the form, save the resume, then download it as a PDF. The PDF follows the format that top companies and their screening systems read best.</p>
    <div class="card" style="margin-bottom:16px">
      <h3 style="margin-top:0">What top companies look for</h3>
      <ul class="clean">${resumeTips.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
    </div>
    <div class="card stack">
      <div class="row">
        <label>Resume title<input id="rTitle" value="My Resume" /></label>
        <label>Full name<input id="rName" value="${esc(state.user.name)}" /></label>
        <label>Headline<input id="rHeadline" value="${p.target_role ? esc(p.target_role) : "Student"}" /></label>
      </div>
      <div class="row">
        <label>Email<input id="rEmail" value="${esc(state.user.email)}" /></label>
        <label>Phone<input id="rPhone" placeholder="10 digit number" /></label>
        <label>City<input id="rCity" placeholder="City, State" /></label>
      </div>
      <div class="row">
        <label>LinkedIn<input id="rLinkedin" placeholder="linkedin.com/in/yourname" /></label>
        <label>GitHub or portfolio<input id="rGithub" placeholder="github.com/yourname" /></label>
      </div>
      <label>Summary<textarea id="rSummary" placeholder="2-3 lines: who you are, your strongest skills and the role you want."></textarea></label>
      <small class="muted">Use action verbs and numbers in your points. Example: Built a model with Python and scikit-learn to predict scores, reached 85% accuracy.</small>
      <label>Skills (group with | and label with :)<input id="rSkills" value="${esc(Object.keys(p.skills || {}).join(", "))}" placeholder="Languages: Python, SQL | Libraries: Pandas, NumPy | Tools: Git, GitHub" /></label>

      <div>
        <h3>Projects</h3>
        <div id="projRows" class="rowset"></div>
        <button class="btn small" type="button" data-add="proj">Add project</button>
      </div>
      <div>
        <h3>Experience or internship</h3>
        <div id="expRows" class="rowset"></div>
        <button class="btn small" type="button" data-add="exp">Add experience</button>
      </div>
      <div>
        <h3>Education</h3>
        <div id="eduRows" class="rowset"></div>
        <button class="btn small" type="button" data-add="edu">Add education</button>
      </div>
      <div>
        <h3>Achievements and certifications</h3>
        <label>One per line<textarea id="rAchievements" rows="2" placeholder="Example: Solved 300+ problems on LeetCode.&#10;Example: Machine Learning certificate, Coursera, 2025."></textarea></label>
      </div>

      <div class="row">
        <button class="btn primary" id="saveResume" type="button">Save resume</button>
        <button class="btn" id="downloadPdf" type="button" disabled>Download PDF</button>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <h3 style="margin-top:0">Saved resumes</h3>
      <div id="savedResumes">${savedResumeList(resumes)}</div>
    </div>`;

  const rows = { edu: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Degree" data-k="degree" value="${esc(required.degree || "")}" />
      <input placeholder="Institute" data-k="institute" value="${esc(required.institute || "")}" />
      <input placeholder="Year" data-k="year" value="${esc(required.year || "")}" />
      <input placeholder="Score / CGPA" data-k="score" value="${esc(required.score || "")}" />
      <button class="btn small" type="button">Remove</button>`;
    line.querySelector("button").addEventListener("click", () => line.remove());
    $("#eduRows").appendChild(line);
  }, proj: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Project title" data-k="title" value="${esc(required.title || "")}" />
      <input placeholder="Tools used (Python, pandas)" data-k="tech" value="${esc(required.tech || "")}" />
      <input placeholder="Code or live link (optional)" data-k="link" value="${esc(required.link || "")}" />
      <textarea rows="2" placeholder="One point per line. Start with an action verb and add the result." data-k="description">${esc(required.description || "")}</textarea>
      <button class="btn small" type="button">Remove</button>`;
    line.querySelector("button").addEventListener("click", () => line.remove());
    $("#projRows").appendChild(line);
  }, exp: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Role" data-k="title" value="${esc(required.title || "")}" />
      <input placeholder="Organisation" data-k="org" value="${esc(required.org || "")}" />
      <input placeholder="Period (Jun 2025 - Aug 2025)" data-k="period" value="${esc(required.period || "")}" />
      <textarea rows="2" placeholder="One point per line: what you did and the result." data-k="description">${esc(required.description || "")}</textarea>
      <button class="btn small" type="button">Remove</button>`;
    line.querySelector("button").addEventListener("click", () => line.remove());
    $("#expRows").appendChild(line);
  }};

  blankResume.education.forEach(rows.edu);
  blankResume.projects.forEach(rows.proj);
  document.querySelectorAll("[data-add]").forEach(b => b.addEventListener("click", () => rows[b.dataset.add]({})));

  $("#saveResume").addEventListener("click", async () => {
    const collect = (sel, keys) => [...document.querySelectorAll(`${sel} .line`)].map(line => {
      const item = {};
      keys.forEach(k => { const el = line.querySelector(`[data-k="${k}"]`); if (el) item[k] = el.value.trim(); });
      return item;
    }).filter(item => Object.values(item).some(Boolean));
    const lines = value => value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    const rawSkills = $("#rSkills").value.trim();
    const skills = (rawSkills.includes("|") || rawSkills.includes(":"))
      ? rawSkills.split("|").map(s => s.trim()).filter(Boolean)
      : rawSkills.split(",").map(s => s.trim()).filter(Boolean);

    const body = {
      title: $("#rTitle").value || "My Resume",
      full_name: $("#rName").value, headline: $("#rHeadline").value,
      email: $("#rEmail").value, phone: $("#rPhone").value, city: $("#rCity").value,
      linkedin: $("#rLinkedin").value, github: $("#rGithub").value,
      summary: $("#rSummary").value,
      skills,
      projects: collect("#projRows", ["title", "tech", "link", "description"]),
      experience: collect("#expRows", ["title", "org", "period", "description"]),
      education: collect("#eduRows", ["degree", "institute", "year", "score"]),
      achievements: lines($("#rAchievements").value),
    };
    try {
      const res = await api("/resume", { method: "POST", body });
      $("#downloadPdf").disabled = false;
      $("#downloadPdf").dataset.id = res.id;
      const { resumes } = await api("/resumes");
      state.resumes = resumes;
      $("#savedResumes").innerHTML = savedResumeList(resumes);
      toast("Resume saved. You can download the PDF now.");
    } catch (err) { toast(err.message, true); }
  });

  $("#downloadPdf").addEventListener("click", async () => {
    const id = $("#downloadPdf").dataset.id;
    if (!id) return;
    const res = await fetch(`/api/resume/${id}/pdf`, { headers: { Authorization: "Bearer " + state.token } });
    if (!res.ok) return toast("Could not download the PDF.", true);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const name = ($("#rName").value || "Resume").replace(/[^a-zA-Z0-9 ]/g, "").trim().split(/\s+/).slice(0, 2).join("_") || "Resume";
    a.href = url; a.download = `${name}_Resume.pdf`; a.click();
    URL.revokeObjectURL(url);
  });
}

/* ---------- resume analysis ---------- */

async function renderAnalysis() {
  const { resumes } = await api("/resumes");
  state.resumes = resumes;
  view().innerHTML = `
    <h2>Resume analysis</h2>
    <p class="section-note">Compare your resume with a target role and find missing skills.</p>
    <div class="card stack">
      <div class="row">
        <label>Target role<select id="aRole">${roleOptions(state.profile.target_role)}</select></label>
        <label>Saved resume<select id="aResume"><option value="">Paste text below</option>${resumes.map(r => `<option value="${r.id}">${esc(r.title)}</option>`).join("")}</select></label>
      </div>
      <label>Upload resume PDF (optional)<input type="file" id="aFile" accept="application/pdf" /></label>
      <label>Resume text<textarea id="aText" placeholder="Paste your resume text here, or pick a saved resume."></textarea></label>
      <div><button class="btn primary" id="runAnalysis" type="button">Analyse resume</button></div>
    </div>
    <div id="analysisOut" style="margin-top:16px"></div>`;

  $("#aFile").addEventListener("change", async e => {
    const file = e.target.files[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/resume/upload", { method: "POST", headers: { Authorization: "Bearer " + state.token }, body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Upload failed.");
      $("#aText").value = data.text;
      toast("PDF text loaded.");
    } catch (err) { toast(err.message, true); }
  });

  $("#runAnalysis").addEventListener("click", async () => {
    try {
      const resumeId = $("#aResume").value;
      const result = await api("/analyse", { method: "POST", body: {
        target_role: $("#aRole").value, resume_id: resumeId ? Number(resumeId) : null, text: $("#aText").value,
      }});
      $("#analysisOut").innerHTML = `
        <div class="card">
          <h3 style="margin-top:0">Match score: ${result.score}%</h3>
          <div class="bar"><div style="width:${Math.min(100, result.score)}%"></div></div>
          <p><b>Skills found:</b><br>${chips(result.found_skills, "good")}</p>
          <p><b>Missing skills:</b><br>${chips(result.missing_skills, "bad")}</p>
          <h3>Suggestions</h3>
          <ul class="clean">${result.suggestions.map(s => `<li>${esc(s)}</li>`).join("")}</ul>
        </div>`;
    } catch (err) { toast(err.message, true); }
  });
}

/* ---------- interview ---------- */

let interviewState = null;
const bankState = { cards: [], index: 0, revealed: false };

function markBankButtons() {
  const ids = new Set(bankState.cards.map(c => c.question_id));
  document.querySelectorAll("#qList [data-bank]").forEach(btn => {
    btn.textContent = ids.has(Number(btn.dataset.bank)) ? "Saved ✓" : "Save to bank";
  });
}

function drawBank() {
  const body = $("#bankBody");
  const count = $("#bankCount");
  if (!body) return;
  const cards = bankState.cards;
  if (count) count.textContent = cards.length ? `${cards.length} saved` : "";
  if (!cards.length) {
    body.innerHTML = '<p class="muted" style="margin:0">No saved answers yet. Write an answer above and press "Save to bank".</p>';
    return;
  }
  if (bankState.index < 0) bankState.index = cards.length - 1;
  if (bankState.index >= cards.length) bankState.index = 0;
  const c = cards[bankState.index];
  body.innerHTML = `
    <div class="flash-top">
      <span class="chip">Card ${bankState.index + 1} of ${cards.length}</span>
      <span class="muted">${esc(c.role || "")}</span>
    </div>
    <div class="flash-card">
      <small class="muted">Question</small>
      <h3 class="flash-q">${esc(c.question)}</h3>
      ${bankState.revealed
        ? `<div class="flash-answer"><small class="muted">Your saved answer${c.score ? ` · score ${Math.round(c.score)}%` : ""}</small><p>${esc(c.answer)}</p></div>`
        : '<p class="muted flash-hint">Think of your answer first, then reveal it.</p>'}
      <div class="flash-actions">
        <button class="btn ${bankState.revealed ? "" : "primary"}" id="flashToggle" type="button">${bankState.revealed ? "Hide answer" : "Show answer"}</button>
        <button class="btn" id="flashPrev" type="button"${cards.length < 2 ? " disabled" : ""}>Previous</button>
        <button class="btn" id="flashNext" type="button"${cards.length < 2 ? " disabled" : ""}>Next</button>
        <button class="btn ghost" id="flashDel" type="button">Remove</button>
      </div>
    </div>`;
  $("#flashToggle").addEventListener("click", () => { bankState.revealed = !bankState.revealed; drawBank(); });
  $("#flashPrev").addEventListener("click", () => { bankState.index = (bankState.index - 1 + cards.length) % cards.length; bankState.revealed = false; drawBank(); });
  $("#flashNext").addEventListener("click", () => { bankState.index = (bankState.index + 1) % cards.length; bankState.revealed = false; drawBank(); });
  $("#flashDel").addEventListener("click", async () => {
    if (!confirm("Remove this answer from the bank?")) return;
    try {
      await api(`/interview/bank/${c.id}`, { method: "DELETE" });
      toast("Answer removed.");
      await loadBank();
    } catch (err) { toast(err.message, true); }
  });
}

async function loadBank() {
  try {
    const data = await api("/interview/bank");
    bankState.cards = data.cards || [];
    if (bankState.index >= bankState.cards.length) bankState.index = 0;
  } catch (_) { /* keep old cards */ }
  markBankButtons();
  drawBank();
}

async function renderInterview() {
  const role = state.profile.target_role || (state.roles[0] && state.roles[0].name);
  const { questions } = await api("/interview/questions?role=" + encodeURIComponent(role));
  const answered = new Set(questions.filter(q => q.best_score !== null && q.best_score !== undefined).map(q => q.id));
  const scores = new Map(questions.map(q => [q.id, q.best_score]));
  interviewState = { role, questions, answered, scores };

  view().innerHTML = `
    <h2>Interview practice</h2>
    <p class="section-note">Answer each question, get a score and tips. When you answer all questions, the AI voice agent Nova takes your full interview by voice.</p>
    <div class="row">
      <label>Role<select id="iRole">${roleOptions(role)}</select></label>
      <div class="iv-progress-wrap">
        <div class="muted" id="iProgressText"></div>
        <div class="bar" style="margin:6px 0 0"><div id="iProgressBar"></div></div>
      </div>
    </div>
    <div class="card voice-cta" id="voiceCta" style="margin-top:14px"></div>
    <div class="card" style="margin-top:14px">
      <ul class="clean" id="qList">
        ${questions.map((q, i) => `<li class="q-item ${answered.has(q.id) ? "done" : ""}" data-id="${q.id}">
          <div class="q-head">
            <span class="q-no">${i + 1}</span>
            <div class="q-title"><b>${esc(q.question)}</b><small>${esc(q.role)}</small></div>
            <span class="q-score" data-score="${q.id}">${answered.has(q.id) ? Math.round(q.best_score) + "%" : ""}</span>
          </div>
          <div class="answerBox hidden" style="margin-top:8px">
            <div class="q-hints">
              <button class="btn small ghost" type="button" data-hint="${q.id}">Show hints</button>
              <span class="hidden" data-hintlist="${q.id}">${chips(q.keywords)}</span>
            </div>
            <textarea placeholder="Type your answer"></textarea>
            <div class="q-actions">
              <button class="btn small primary" type="button" data-send="${q.id}">Check answer</button>
              <button class="btn small ghost" type="button" data-bank="${q.id}">Save to bank</button>
            </div>
            <div class="result" style="margin-top:8px"></div>
          </div>
        </li>`).join("")}
      </ul>
    </div>
    <div class="card" style="margin-top:16px" id="bankCard">
      <div class="daily-head">
        <h3 class="card-title" style="margin:0">Answer bank</h3>
        <span class="muted" id="bankCount"></span>
      </div>
      <p class="muted" style="margin:0 0 12px">Save your best answers and revise them like flashcards before an interview.</p>
      <div id="bankBody" class="muted">Loading…</div>
    </div>
    <div class="card" style="margin-top:16px"><h3 style="margin-top:0">Recent answers</h3><div id="iHistory" class="muted">Loading…</div></div>`;

  const drawProgress = () => {
    const total = questions.length;
    const done = questions.filter(q => answered.has(q.id)).length;
    const vals = questions.filter(q => answered.has(q.id) && scores.get(q.id) !== null && scores.get(q.id) !== undefined).map(q => scores.get(q.id));
    const avg = vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : 0;
    $("#iProgressText").textContent = `${done} of ${total} questions answered${vals.length ? ` · average score ${avg}%` : ""}`;
    $("#iProgressBar").style.width = `${total ? Math.round((done / total) * 100) : 0}%`;
    drawVoiceCta();
  };

  const drawVoiceCta = () => {
    const cta = $("#voiceCta");
    if (!cta) return;
    const unlocked = questions.length > 0 && questions.every(q => answered.has(q.id));
    const left = questions.length - questions.filter(q => answered.has(q.id)).length;
    cta.classList.toggle("unlocked", unlocked);
    cta.innerHTML = unlocked
      ? `<div class="voice-cta-row">
           <div class="voice-cta-orb"><i></i><i></i><i></i></div>
           <div style="flex:1 1 220px">
             <b>All questions answered. Ready for your AI voice interview?</b>
             <p class="muted" style="margin:4px 0 0">Nova will ask you real interview questions for ${esc(role)} by voice, listen to your spoken answers and give you a full report at the end.</p>
           </div>
           <button class="btn primary" type="button" id="startVoice">Start AI voice interview</button>
         </div>`
      : `<div class="voice-cta-row">
           <div class="voice-cta-orb locked"><i></i><i></i><i></i></div>
           <div style="flex:1 1 220px">
             <b>AI voice interview with Nova</b>
             <p class="muted" style="margin:4px 0 0">Answer all ${questions.length} questions above to unlock the voice interview. Nova will ask real company-style interview questions out loud and listen to your answer.</p>
           </div>
           <span class="chip">${left} left</span>
         </div>`;
    if (unlocked) $("#startVoice").addEventListener("click", () => startVoiceInterview(role));
  };

  $("#iRole").addEventListener("change", async e => {
    state.profile.target_role = e.target.value;
    await saveProfileTarget();
    renderInterview();
  });

  $("#qList").querySelectorAll("li").forEach(li => li.addEventListener("click", e => {
    if (e.target.closest("button, textarea, .q-hints")) return;
    li.querySelector(".answerBox").classList.toggle("hidden");
  }));

  $("#qList").querySelectorAll("[data-hint]").forEach(btn => btn.addEventListener("click", () => {
    const span = btn.parentElement.querySelector("[data-hintlist]");
    const open = span.classList.toggle("hidden");
    btn.textContent = open ? "Show hints" : "Hide hints";
  }));

  $("#qList").querySelectorAll("[data-send]").forEach(btn => btn.addEventListener("click", async () => {
    const li = btn.closest("li");
    const box = btn.closest(".answerBox");
    const answer = box.querySelector("textarea").value;
    if (answer.trim().split(/\s+/).filter(Boolean).length < 3) return toast("Write a longer answer.", true);
    btn.disabled = true;
    try {
      const id = Number(btn.dataset.send);
      const res = await api("/interview/answer", { method: "POST", body: { question_id: id, answer } });
      box.querySelector(".result").innerHTML = `
        <p><b>Score: ${res.score}%</b></p>
        <div class="bar"><div style="width:${Math.min(100, res.score)}%"></div></div>
        <ul class="clean">${res.feedback.map(f => `<li>${esc(f)}</li>`).join("")}</ul>`;
      li.classList.add("done");
      answered.add(id);
      scores.set(id, res.score);
      li.querySelector(".q-score").textContent = Math.round(res.score) + "%";
      drawProgress();
      loadInterviewHistory();
    } catch (err) { toast(err.message, true); }
    btn.disabled = false;
  }));

  $("#qList").querySelectorAll("[data-bank]").forEach(btn => btn.addEventListener("click", async () => {
    const li = btn.closest("li");
    const answer = li.querySelector("textarea").value;
    if (answer.trim().split(/\s+/).filter(Boolean).length < 3) return toast("Write a longer answer first.", true);
    btn.disabled = true;
    try {
      const res = await api("/interview/bank", { method: "POST", body: { question_id: Number(btn.dataset.bank), answer } });
      toast(res.updated ? "Saved answer updated in your bank." : "Saved to your answer bank.");
      await loadBank();
    } catch (err) { toast(err.message, true); }
    btn.disabled = false;
  }));

  drawProgress();
  loadBank();
  loadInterviewHistory();
}

async function loadInterviewHistory() {
  const { history } = await api("/interview/history");
  const el = $("#iHistory");
  if (!el) return;
  el.innerHTML = history.length
    ? `<ul class="clean">${history.map(h => `<li>${esc(h.question)}<small>${esc(h.role)} · score ${h.score}% · ${esc(h.created_at)}</small></li>`).join("")}</ul>`
    : '<p class="muted">No answers yet.</p>';
}

async function startVoiceInterview(role) {
  let list = [];
  try {
    const data = await api("/interview/questions?role=" + encodeURIComponent(role) + "&kind=real");
    list = data.questions || [];
  } catch (err) { toast(err.message, true); }
  if (!list.length) {
    toast("Real interview questions are not ready. Using your practice questions.", true);
    list = interviewState ? interviewState.questions : [];
  }
  if (!list.length) return;
  const rank = q => /^tell me about yourself/i.test(q.question) ? 0 : (q.role !== "General" ? 1 : 2);
  list = list.slice().sort((a, b) => rank(a) - rank(b));
  openVoiceInterview(role, list);
}

/* ---------- AI voice interviewer (Nova) ---------- */

const voiceState = {
  active: false, ending: false, role: "", questions: [], index: 0, results: [],
  muted: false, listening: false, recognition: null, transcript: "",
  resolveSpeak: null, speakTimer: null,
  supportedSTT: !!(window.SpeechRecognition || window.webkitSpeechRecognition),
};

function stopVoiceSession() {
  voiceState.active = false;
  voiceState.ending = false;
  voiceState.listening = false;
  if (voiceState.recognition) {
    const rec = voiceState.recognition;
    voiceState.recognition = null;
    try { rec.onresult = null; rec.onend = null; rec.onerror = null; rec.abort(); } catch (_) {}
  }
  if (voiceState.speakTimer) { clearTimeout(voiceState.speakTimer); voiceState.speakTimer = null; }
  const done = voiceState.resolveSpeak;
  voiceState.resolveSpeak = null;
  if (done) done();
  if ("speechSynthesis" in window) { try { speechSynthesis.cancel(); } catch (_) {} }
  const el = document.getElementById("voiceOverlay");
  if (el) el.remove();
}

function agentSpeak(text) {
  return new Promise(resolve => {
    voiceState.resolveSpeak = () => resolve();
    if (voiceState.muted || !("speechSynthesis" in window) || !text) {
      voiceState.resolveSpeak = null;
      return resolve();
    }
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      if (voiceState.speakTimer) { clearTimeout(voiceState.speakTimer); voiceState.speakTimer = null; }
      const r = voiceState.resolveSpeak;
      voiceState.resolveSpeak = null;
      if (r) r();
    };
    try { speechSynthesis.cancel(); } catch (_) {}
    const utter = new SpeechSynthesisUtterance(text);
    const voices = speechSynthesis.getVoices ? speechSynthesis.getVoices() : [];
    const pick = voices.find(v => /en-IN/i.test(v.lang)) || voices.find(v => /^en[-_]/i.test(v.lang)) || voices.find(v => /^en/i.test(v.lang));
    if (pick) utter.voice = pick;
    utter.lang = pick ? pick.lang : "en-IN";
    utter.rate = 0.95;
    utter.pitch = 1;
    utter.onend = finish;
    utter.onerror = finish;
    voiceState.speakTimer = setTimeout(finish, 6000 + text.length * 110);
    try { speechSynthesis.speak(utter); } catch (_) { finish(); }
  });
}

function setVoiceStage(stageState, status, caption) {
  const overlay = document.getElementById("voiceOverlay");
  if (!overlay) return;
  overlay.dataset.state = stageState;
  if (status !== undefined) { const el = $("#voiceStatus"); if (el) el.textContent = status; }
  if (caption !== undefined) { const el = $("#voiceCaption"); if (el) el.textContent = caption; }
}

function setVoiceTurn(enabled, note) {
  ["voiceMic", "voiceSubmit"].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = !enabled; });
  const ta = document.getElementById("voiceAnswer");
  if (ta) ta.disabled = !enabled;
  if (note !== undefined) { const n = document.getElementById("voiceNote"); if (n) n.textContent = note; }
}

function updateMicButton() {
  const btn = document.getElementById("voiceMic");
  if (!btn) return;
  btn.textContent = voiceState.listening ? "Stop recording" : "Record answer";
  btn.classList.toggle("recording", voiceState.listening);
}

function openVoiceInterview(role, questions) {
  stopVoiceSession();
  voiceState.active = true;
  voiceState.ending = false;
  voiceState.role = role;
  voiceState.questions = questions.map(q => ({ id: q.id, question: q.question, role: q.role }));
  voiceState.index = 0;
  voiceState.results = [];
  voiceState.muted = false;
  voiceState.transcript = "";

  const el = document.createElement("div");
  el.id = "voiceOverlay";
  el.className = "voice-overlay";
  el.dataset.state = "idle";
  el.setAttribute("role", "dialog");
  el.setAttribute("aria-modal", "true");
  el.innerHTML = `
    <div class="voice-panel card">
      <div class="voice-head">
        <div class="voice-brand"><span class="voice-dot"></span> Nova · AI Voice Interviewer</div>
        <div class="voice-head-actions">
          <button class="btn small" id="voiceMute" type="button">Mute voice</button>
          <button class="btn small" id="voiceClose" type="button">End interview</button>
        </div>
      </div>
      <div class="voice-stage">
        <div class="voice-orb"><i></i><i></i><i></i><b>AI</b></div>
        <div>
          <div class="voice-status" id="voiceStatus">Starting…</div>
          <div class="muted" id="voiceProgress"></div>
        </div>
      </div>
      <div class="voice-caption" id="voiceCaption"></div>
      <div class="voice-answer">
        <label>Your answer <span class="muted" id="voiceNote"></span>
          <textarea id="voiceAnswer" rows="3" placeholder="Press Record answer and speak. You can also type here."></textarea>
        </label>
        <div class="voice-actions">
          <button class="btn" id="voiceMic" type="button">Record answer</button>
          <button class="btn primary" id="voiceSubmit" type="button">Submit answer</button>
        </div>
      </div>
    </div>`;
  document.body.appendChild(el);

  $("#voiceMute").addEventListener("click", () => {
    voiceState.muted = !voiceState.muted;
    $("#voiceMute").textContent = voiceState.muted ? "Unmute voice" : "Mute voice";
    if (voiceState.muted && "speechSynthesis" in window) {
      try { speechSynthesis.cancel(); } catch (_) {}
      const r = voiceState.resolveSpeak;
      voiceState.resolveSpeak = null;
      if (r) r();
    }
  });

  $("#voiceClose").addEventListener("click", () => {
    if (!voiceState.results.length) return stopVoiceSession();
    if (!confirm("End the voice interview now and see your report?")) return;
    if ("speechSynthesis" in window) { try { speechSynthesis.cancel(); } catch (_) {} }
    const r = voiceState.resolveSpeak;
    voiceState.resolveSpeak = null;
    if (r) r();
    finishVoiceInterview();
  });

  $("#voiceMic").addEventListener("click", () => {
    if (voiceState.listening) {
      stopListening();
      const box = $("#voiceAnswer");
      const text = box ? box.value.trim() : "";
      setVoiceStage("idle", text
        ? "Your answer is ready. Check it, fix any word, then press Submit answer."
        : "I did not hear an answer. Press Record answer and try again, or type your answer.");
      setVoiceTurn(true, "Edit your answer, then press Submit answer.");
    } else {
      startListening();
    }
  });

  $("#voiceSubmit").addEventListener("click", submitVoiceAnswer);
  $("#voiceAnswer").addEventListener("keydown", e => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submitVoiceAnswer();
  });

  $("#voiceProgress").textContent = `${voiceState.questions.length} questions · ${role}`;
  runVoiceIntro();
}

async function runVoiceIntro() {
  const total = voiceState.questions.length;
  const greeting = `Hello! I am Nova, your AI interviewer for the ${voiceState.role} role. This is a real interview round with ${total} questions, just like a company interview. I will start with your introduction, then the technical questions, then a few HR questions. Speak clearly after each question. Let us start.`;
  setVoiceStage("speaking", `Nova is greeting you · ${voiceState.role}`, greeting);
  setVoiceTurn(false, "Nova is speaking…");
  await agentSpeak(greeting);
  if (!voiceState.active || voiceState.ending) return;
  askVoiceQuestion();
}

async function askVoiceQuestion() {
  if (!voiceState.active || voiceState.ending) return;
  if (voiceState.index >= voiceState.questions.length) return finishVoiceInterview();
  const q = voiceState.questions[voiceState.index];
  const n = voiceState.index + 1;
  const progress = $("#voiceProgress");
  if (progress) progress.textContent = `Question ${n} of ${voiceState.questions.length} · ${voiceState.role}`;
  const box = $("#voiceAnswer");
  if (box) box.value = "";
  voiceState.transcript = "";
  setVoiceStage("speaking", `Question ${n} of ${voiceState.questions.length} · Nova is asking…`, `Question ${n}: ${q.question}`);
  setVoiceTurn(false, "Listen to Nova's question.");
  await agentSpeak(`Question ${n}. ${q.question}`);
  if (!voiceState.active || voiceState.ending) return;
  beginVoiceTurn();
}

function beginVoiceTurn() {
  setVoiceTurn(true, voiceState.supportedSTT
    ? "Press Record answer and speak, or type your answer."
    : "Voice input is not supported in this browser. Type your answer.");
  if (voiceState.supportedSTT) {
    startListening();
  } else {
    setVoiceStage("idle", "Your turn. Type your answer and press Submit answer.");
    const box = document.getElementById("voiceAnswer");
    if (box) box.focus();
  }
}

function startListening() {
  if (!voiceState.active || voiceState.listening) return;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    setVoiceStage("idle", "Your turn. Type your answer and press Submit answer.");
    const box = document.getElementById("voiceAnswer");
    if (box) box.focus();
    return;
  }
  if ("speechSynthesis" in window) { try { speechSynthesis.cancel(); } catch (_) {} }
  const rec = new SR();
  rec.lang = "en-IN";
  rec.interimResults = true;
  rec.continuous = false;
  rec.maxAlternatives = 1;
  voiceState.recognition = rec;
  voiceState.listening = true;
  voiceState.transcript = "";
  const box = document.getElementById("voiceAnswer");
  if (box) box.value = "";
  setVoiceStage("listening", "Listening… speak your answer. Press Stop recording when you are done.");
  updateMicButton();

  rec.onresult = e => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript;
      if (e.results[i].isFinal) voiceState.transcript += (voiceState.transcript ? " " : "") + t.trim();
      else interim += t;
    }
    const ta = document.getElementById("voiceAnswer");
    if (ta) ta.value = (voiceState.transcript + (interim ? " " + interim : "")).trim();
  };
  rec.onerror = e => {
    voiceState.listening = false;
    voiceState.recognition = null;
    updateMicButton();
    if (!voiceState.active) return;
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      setVoiceStage("idle", "Microphone is blocked. Allow the microphone in your browser, or type your answer below.");
    } else if (e.error === "no-speech") {
      setVoiceStage("idle", "I did not hear anything. Press Record answer and try again, or type your answer.");
    } else if (e.error !== "aborted") {
      setVoiceStage("idle", `Voice input had a problem (${e.error}). Press Record answer again, or type your answer.`);
    }
    setVoiceTurn(true, "Edit your answer, then press Submit answer.");
  };
  rec.onend = () => {
    if (voiceState.recognition !== rec) return;
    voiceState.listening = false;
    voiceState.recognition = null;
    updateMicButton();
    if (!voiceState.active) return;
    const ta = document.getElementById("voiceAnswer");
    const text = ta ? ta.value.trim() : "";
    setVoiceStage("idle", text
      ? "Your answer is ready. Check it, fix any word, then press Submit answer. Or press Record answer to speak again."
      : "I did not hear an answer. Press Record answer and try again, or type your answer.");
    setVoiceTurn(true, "Speak again or edit, then press Submit answer.");
  };
  try {
    rec.start();
  } catch (_) {
    voiceState.listening = false;
    voiceState.recognition = null;
    updateMicButton();
    setVoiceStage("idle", "Could not start the microphone. Type your answer below.");
    setVoiceTurn(true, "Type your answer, then press Submit answer.");
  }
}

function stopListening() {
  const rec = voiceState.recognition;
  voiceState.listening = false;
  voiceState.recognition = null;
  if (rec) { try { rec.stop(); } catch (_) {} }
  updateMicButton();
}

async function submitVoiceAnswer() {
  if (!voiceState.active || voiceState.ending || voiceState.listening) return;
  const q = voiceState.questions[voiceState.index];
  if (!q) return;
  const box = document.getElementById("voiceAnswer");
  const answer = box ? box.value.trim() : "";
  if (answer.split(/\s+/).filter(Boolean).length < 3) return toast("Say or type a longer answer.", true);
  stopListening();
  setVoiceTurn(false, "Nova is checking your answer…");
  setVoiceStage("thinking", "Nova is checking your answer…", `Your answer: ${answer}`);
  try {
    const res = await api("/interview/answer", { method: "POST", body: { question_id: q.id, answer } });
    voiceState.results.push({ question_id: q.id, question: q.question, score: res.score, feedback: res.feedback });
    if (interviewState) {
      interviewState.answered.add(q.id);
      interviewState.scores.set(q.id, res.score);
      const li = document.querySelector(`#qList li[data-id="${q.id}"]`);
      if (li) {
        li.classList.add("done");
        const sc = li.querySelector(".q-score");
        if (sc) sc.textContent = Math.round(res.score) + "%";
      }
    }
    if (!voiceState.active || voiceState.ending) return;
    const head = res.score >= 70 ? "Good answer." : res.score >= 40 ? "Partly correct." : "This answer needs more work.";
    const fbText = res.feedback.slice(0, 3).join(" ");
    setVoiceStage("speaking", `Nova is giving feedback · score ${res.score}%`, fbText);
    await agentSpeak(`${head} Your score is ${Math.round(res.score)} percent. ${fbText}`);
    if (!voiceState.active || voiceState.ending) return;
    voiceState.index += 1;
    askVoiceQuestion();
  } catch (err) {
    toast(err.message, true);
    setVoiceStage("idle", "Your answer was not saved. Press Submit answer to try again.", `Your answer: ${answer}`);
    setVoiceTurn(true, "Press Submit answer to try again.");
  }
}

async function finishVoiceInterview() {
  if (!voiceState.active) return;
  voiceState.ending = true;
  stopListening();
  const ids = voiceState.results.map(r => r.question_id);
  if (!ids.length) {
    voiceState.ending = false;
    setVoiceStage("idle", "No answer was recorded yet. Press Record answer to continue.");
    return;
  }
  setVoiceTurn(false, "Nova is preparing your report…");
  setVoiceStage("thinking", "Nova is preparing your final report…", "Well done. Let me prepare your interview report.");
  let report;
  try {
    report = await api("/interview/report", { method: "POST", body: { role: voiceState.role, question_ids: ids } });
  } catch (err) {
    voiceState.ending = false;
    toast(err.message, true);
    setVoiceStage("idle", "Could not build the report. Please try again.", "");
    return;
  }
  if (!voiceState.active) return;
  await agentSpeak(`Interview complete. Your overall score is ${Math.round(report.overall)} percent. ${report.verdict}`);
  if (!voiceState.active) return;
  voiceState.index = voiceState.questions.length;
  showVoiceReport(report);
  loadInterviewHistory();
}

function showVoiceReport(report) {
  const overlay = document.getElementById("voiceOverlay");
  const panel = overlay && overlay.querySelector(".voice-panel");
  if (!overlay || !panel) return;
  overlay.dataset.state = "done";
  panel.innerHTML = `
    <div class="voice-head">
      <div class="voice-brand"><span class="voice-dot"></span> Nova · Interview report</div>
      <div class="voice-head-actions"><button class="btn small" id="voiceClose" type="button">Close</button></div>
    </div>
    <div class="card report-card" style="margin-top:14px">
      <div class="result-head">
        <div class="score-circle" style="--p:${report.overall}"><span>${Math.round(report.overall)}%</span></div>
        <div>
          <h3 style="margin:0">${esc(report.role || "Interview")} · ${report.total} questions</h3>
          <p style="margin:6px 0 0">${esc(report.verdict)}</p>
        </div>
      </div>
    </div>
    <div class="card" style="margin-top:12px">
      <h3 style="margin-top:0">Strong answers</h3>
      ${report.strengths.length ? `<ul class="clean">${report.strengths.map(s => `<li>${esc(s)}</li>`).join("")}</ul>` : '<p class="muted">No strong answer yet. Practise again.</p>'}
      <h3 style="margin-top:16px">Answers to improve</h3>
      ${report.improvements.length
        ? report.improvements.map(i => `<div class="review wrong">
            <p><b>${esc(i.question)}</b> · score ${Math.round(i.score)}%</p>
            <p>${i.missing && i.missing.length ? `Add these points: ${i.missing.map(m => `<span class="chip bad">${esc(m)}</span>`).join("")}` : "Give a longer answer with one example."}</p>
          </div>`).join("")
        : '<p class="muted">No weak answer. Good work.</p>'}
    </div>
    <div class="card" style="margin-top:12px">
      <h3 style="margin-top:0">Nova's tips</h3>
      <ul class="clean">${report.tips.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
    </div>
    <div class="card" style="margin-top:12px">
      <h3 style="margin-top:0">Your answers</h3>
      ${report.items.map((it, i) => `<div class="review ${it.score >= 70 ? "" : "wrong"}">
        <p><b>${i + 1}. ${esc(it.question)}</b> · score ${Math.round(it.score)}%</p>
        <p class="muted">Your answer: ${esc(it.answer)}</p>
      </div>`).join("")}
    </div>
    <div class="voice-actions" style="margin-top:14px">
      <button class="btn" id="voiceRetry" type="button">Take interview again</button>
      <button class="btn primary" id="voiceDone" type="button">Back to practice</button>
    </div>`;
  panel.scrollTop = 0;
  $("#voiceClose").addEventListener("click", stopVoiceSession);
  $("#voiceDone").addEventListener("click", stopVoiceSession);
  $("#voiceRetry").addEventListener("click", () => {
    const { role, questions } = voiceState;
    stopVoiceSession();
    openVoiceInterview(role, questions);
  });
}

/* ---------- aptitude ---------- */

let aptitudeTimer = null;

function stopAptitudeTimer() {
  if (aptitudeTimer) { clearInterval(aptitudeTimer); aptitudeTimer = null; }
}

async function renderAptitude() {
  stopAptitudeTimer();
  const { questions, difficulties, sets } = await api("/aptitude/questions");
  const levels = ["easy", "medium", "hard"].filter(d => difficulties.includes(d));
  const picked = { difficulty: levels[0] || "easy", set_no: (sets[levels[0]] || [1])[0] || 1 };
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1);
  const LEVEL_NOTES = { easy: "Warm-up basics", medium: "Exam style questions", hard: "Tricky problems" };
  const LETTERS = ["A", "B", "C", "D", "E", "F"];
  const fmtTime = sec => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
  const setQuestions = (diff, no) => questions.filter(q => q.difficulty === diff && q.set_no === no);
  const pickedLabel = () => `${cap(picked.difficulty)} · Set ${picked.set_no}`;
  let quiz = null;

  function showPick() {
    stopAptitudeTimer();
    quiz = null;
    view().innerHTML = `
      <h2>Aptitude practice</h2>
      <p class="section-note">Choose a level and a set. Each set has 10 questions. Move between questions with Next and Previous, then submit at the end.</p>
      <div class="card">
        <h3 class="step-title"><span class="step-no">1</span> Choose a level</h3>
        <div class="pick-grid" id="levelPick">
          ${levels.map(d => `<button type="button" class="pick ${d === picked.difficulty ? "active" : ""}" data-diff="${d}">
            <b>${cap(d)}</b><span>${LEVEL_NOTES[d] || ""} · ${(sets[d] || []).length} sets</span></button>`).join("")}
        </div>
        <h3 class="step-title"><span class="step-no">2</span> Choose a set</h3>
        <div class="pick-grid" id="setPick"></div>
        <div class="quiz-nav">
          <span class="muted" id="pickInfo"></span>
          <button class="btn primary" type="button" id="startTest">Start test</button>
        </div>
      </div>`;

    function drawSets() {
      const list = sets[picked.difficulty] || [];
      if (!list.includes(picked.set_no)) picked.set_no = list[0] || 1;
      $("#levelPick").querySelectorAll("[data-diff]").forEach(b => b.classList.toggle("active", b.dataset.diff === picked.difficulty));
      $("#setPick").innerHTML = list.map(n => {
        const count = setQuestions(picked.difficulty, n).length;
        return `<button type="button" class="pick ${n === picked.set_no ? "active" : ""}" data-set="${n}">
          <b>Set ${n}</b><span>${count} questions</span></button>`;
      }).join("");
      $("#setPick").querySelectorAll("[data-set]").forEach(b => b.addEventListener("click", () => {
        picked.set_no = Number(b.dataset.set);
        drawSets();
      }));
      $("#pickInfo").textContent = `${cap(picked.difficulty)} · Set ${picked.set_no} · ${setQuestions(picked.difficulty, picked.set_no).length} questions`;
    }

    $("#levelPick").querySelectorAll("[data-diff]").forEach(b => b.addEventListener("click", () => {
      picked.difficulty = b.dataset.diff;
      drawSets();
    }));
    drawSets();
    $("#startTest").addEventListener("click", () => {
      const list = setQuestions(picked.difficulty, picked.set_no);
      if (!list.length) return toast("No questions in this set.", true);
      quiz = { list, index: 0, answers: {}, started: Date.now() };
      showQuiz();
    });
  }

  function showQuiz() {
    stopAptitudeTimer();
    view().innerHTML = `
      <h2>Aptitude practice</h2>
      <div class="card quiz-card">
        <div class="quiz-top">
          <span class="chip">${esc(quiz.label || pickedLabel())}</span>
          <span class="muted" id="quizProgress"></span>
          <span class="muted" id="quizTimer">0:00</span>
        </div>
        <div class="bar"><div id="quizBar"></div></div>
        <p class="muted" id="quizTopic" style="margin-bottom:0"></p>
        <h3 id="quizQuestion" style="margin-top:6px"></h3>
        <div class="options" id="quizOptions"></div>
        <div class="quiz-nav">
          <button class="btn" type="button" id="prevQ">Previous</button>
          <button class="btn primary" type="button" id="nextQ">Next</button>
        </div>
        <div class="qdots" id="qdots"></div>
        <button class="btn small" type="button" id="abandonTest" style="margin-top:14px">Back to sets</button>
      </div>`;

    aptitudeTimer = setInterval(() => {
      const el = $("#quizTimer");
      if (!el || !quiz) return stopAptitudeTimer();
      el.textContent = fmtTime(Math.floor((Date.now() - quiz.started) / 1000));
    }, 1000);

    $("#prevQ").addEventListener("click", () => { if (quiz.index > 0) { quiz.index--; drawQuestion(); } });
    $("#nextQ").addEventListener("click", () => {
      if (quiz.index < quiz.list.length - 1) { quiz.index++; drawQuestion(); }
      else submitQuiz();
    });
    $("#abandonTest").addEventListener("click", () => showPick());
    drawQuestion();
  }

  function drawQuestion() {
    const q = quiz.list[quiz.index];
    const total = quiz.list.length;
    const chosen = quiz.answers[q.id];
    $("#quizProgress").textContent = `Question ${quiz.index + 1} of ${total}`;
    $("#quizBar").style.width = `${Math.round(((quiz.index + 1) / total) * 100)}%`;
    $("#quizTopic").textContent = `${q.category} · ${q.topic}`;
    $("#quizQuestion").textContent = q.question;
    $("#quizOptions").innerHTML = q.options.map((opt, i) => `
      <button type="button" class="opt ${chosen === i ? "selected" : ""}" data-opt="${i}">
        <span class="letter">${LETTERS[i] || i + 1}</span><span>${esc(opt)}</span>
      </button>`).join("");
    $("#quizOptions").querySelectorAll("[data-opt]").forEach(btn => btn.addEventListener("click", () => {
      quiz.answers[q.id] = Number(btn.dataset.opt);
      drawQuestion();
    }));
    const first = quiz.index === 0;
    $("#prevQ").disabled = first;
    $("#prevQ").style.visibility = first ? "hidden" : "";
    $("#nextQ").textContent = quiz.index === total - 1 ? "Submit test" : "Next";
    $("#qdots").innerHTML = quiz.list.map((item, i) =>
      `<button type="button" class="qdot ${quiz.answers[item.id] !== undefined ? "done" : ""} ${i === quiz.index ? "current" : ""}" data-i="${i}">${i + 1}</button>`).join("");
    $("#qdots").querySelectorAll("[data-i]").forEach(btn => btn.addEventListener("click", () => {
      quiz.index = Number(btn.dataset.i);
      drawQuestion();
    }));
  }

  async function submitQuiz() {
    const answered = {};
    quiz.list.forEach(q => { if (quiz.answers[q.id] !== undefined) answered[q.id] = quiz.answers[q.id]; });
    if (!Object.keys(answered).length) return toast("Answer at least one question.", true);
    const seconds = Math.floor((Date.now() - quiz.started) / 1000);
    stopAptitudeTimer();
    $("#nextQ").disabled = true;
    $("#nextQ").textContent = "Checking...";
    try {
      const res = await api("/aptitude/submit", { method: "POST", body: { answers: answered } });
      showResult(res, seconds);
    } catch (err) {
      const btn = $("#nextQ");
      if (btn) { btn.disabled = false; btn.textContent = "Submit test"; }
      toast(err.message, true);
    }
  }

  function showResult(res, seconds) {
    const review = res.review || [];
    view().innerHTML = `
      <h2>Aptitude practice</h2>
      <div class="card">
        <div class="result-head">
          <div class="score-circle" style="--p:${res.percent}"><span>${res.percent}%</span></div>
          <div>
            <h3 style="margin:0">Score: ${res.score}/${res.total} · ${esc(res.level)}</h3>
            <p class="muted" style="margin:6px 0 0">${esc(quiz.label || pickedLabel())} · Time ${fmtTime(seconds)}</p>
            <p class="muted" style="margin:4px 0 0">${review.length} answered · ${res.total - review.length} skipped</p>
          </div>
        </div>
        <div class="bar" style="margin-top:16px"><div style="width:${res.percent}%"></div></div>
        <p><b>Weak topics:</b> ${res.weak_topics.length
          ? res.weak_topics.map(w => `<span class="chip bad">${esc(w.topic)} · ${w.accuracy}%</span>`).join("")
          : '<span class="chip good">None. Good work.</span>'}</p>
        <h3 style="margin-top:22px">Review your answers</h3>
        ${review.map((r, i) => {
          const q = quiz.list.find(item => item.question === r.question) || { options: [] };
          const yourText = r.given === null || r.given === undefined ? "Not answered" : `${LETTERS[r.given] || r.given}. ${q.options[r.given] ?? ""}`;
          const rightText = `${LETTERS[r.correct] || r.correct}. ${q.options[r.correct] ?? ""}`;
          return `<div class="review ${r.is_right ? "" : "wrong"}">
            <p><b>${i + 1}. ${esc(r.question)}</b></p>
            <p class="muted">${esc(r.topic)}</p>
            <p>${r.is_right ? `<span class="ok">Correct</span>` : `<span class="error">Your answer: ${esc(yourText)}</span>`}</p>
            ${r.is_right ? "" : `<p>Correct answer: ${esc(rightText)}</p>`}
          </div>`;
        }).join("")}
        <div class="quiz-nav" style="margin-top:18px">
          <button class="btn" type="button" id="retrySet">Try this set again</button>
          ${res.weak_topics.length ? `<button class="btn primary" type="button" id="drillWeak">Practise weak topics</button>` : ""}
          <button class="btn${res.weak_topics.length ? "" : " primary"}" type="button" id="backPick">Choose another set</button>
        </div>
      </div>`;
    $("#retrySet").addEventListener("click", () => {
      quiz = { list: quiz.list, index: 0, answers: {}, started: Date.now(), label: quiz.label };
      showQuiz();
    });
    const drillBtn = $("#drillWeak");
    if (drillBtn) drillBtn.addEventListener("click", async () => {
      const topics = res.weak_topics.map(w => w.topic);
      drillBtn.disabled = true;
      drillBtn.textContent = "Loading drill...";
      try {
        const data = await api(`/aptitude/drill?topics=${encodeURIComponent(topics.join(","))}&limit=10`);
        quiz = {
          list: data.questions,
          index: 0,
          answers: {},
          started: Date.now(),
          label: `Weak-topic drill · ${topics.join(", ")}`,
        };
        toast(`Drill ready: ${data.questions.length} questions on ${topics.join(", ")}.`);
        showQuiz();
      } catch (err) {
        drillBtn.disabled = false;
        drillBtn.textContent = "Practise weak topics";
        toast(err.message, true);
      }
    });
    $("#backPick").addEventListener("click", () => showPick());
  }

  showPick();
}

/* ---------- jobs ---------- */

const jobState = { recs: [], all: [], saved: [], apps: [], appCounts: {}, appFilter: "All", tab: "rec", recError: "", updatedAt: "", live: 0 };

function jobUpdatedText() {
  if (!jobState.updatedAt) return "Live jobs are loading from the internet.";
  const d = new Date(jobState.updatedAt);
  const when = isNaN(d) ? jobState.updatedAt : d.toLocaleString();
  return `Jobs updated: ${when}` + (jobState.live ? ` · ${jobState.live} live jobs from job sites` : "");
}
const APP_STATUSES = ["Applied", "Interview", "Offer", "Rejected"];
const httpUrl = (u = "") => (/^https?:\/\//i.test(String(u).trim()) ? String(u).trim() : "");

function jobCard(j, opts = {}) {
  const id = j.job_id ?? j.id;
  const saved = opts.saved;
  const score = opts.showScore && j.score !== undefined;
  const scoreColor = j.score >= 75 ? "good" : j.score >= 50 ? "" : "bad";
  // Live jobs have a direct post link. Sample jobs open a LinkedIn search for the same role.
  // Only http(s) links are opened, so an unsafe link from a feed can never run.
  const direct = httpUrl(j.url);
  const applyUrl = direct || `https://www.linkedin.com/jobs/search/?keywords=${encodeURIComponent(`${j.title} ${j.company}`)}`;
  return `<div class="card job-card">
    <div class="job-head">
      <div>
        <b>${esc(j.title)}</b> · ${esc(j.company)}
        <div class="muted">${esc(j.location)} · ${esc(j.work_mode || "")} · ${esc(j.job_type || "")} · ${j.experience_months} months experience${j.salary ? " · " + esc(j.salary) : ""}${j.source ? " · via " + esc(j.source) : ""}</div>
      </div>
      <div class="job-actions">
        ${score ? `<div class="job-score"><b>${j.score}%</b><span class="chip ${scoreColor}">${esc(j.level || "")}</span></div>` : ""}
        <a class="btn small primary" href="${esc(applyUrl)}" target="_blank" rel="noopener" data-apply="${id}">${opts.applied ? "Applied ✓" : "Apply now"}</a>
        <a class="btn small ghost" href="${esc(applyUrl)}" target="_blank" rel="noopener">${direct ? "View job" : "Find job post"}</a>
        <button class="btn small ${saved ? "" : "ghost"}" type="button" data-save="${id}">${saved ? "Saved" : "Save job"}</button>
      </div>
    </div>
    ${score ? `<div class="bar"><div style="width:${j.score}%"></div></div>` : ""}
    <p class="muted" style="margin:8px 0 6px">${esc(j.description || "")}</p>
    ${score ? `<p style="margin:4px 0">${esc(j.reason || "")}</p>
      <p><b>Skills matched:</b> ${chips(j.matched_skills, "good")}</p>
      <p><b>Skills to learn:</b> ${chips(j.missing_skills, "bad")}</p>`
      : `<p><b>Skills:</b> ${chips(j.skills || [])}</p>`}
  </div>`;
}

const INDIA_PLACES = ["india", "bengaluru", "bangalore", "hyderabad", "pune", "mumbai", "delhi", "noida", "gurugram", "gurgaon", "chennai", "kolkata", "ahmedabad", "jaipur", "anywhere", "worldwide", "global", "apac", "asia"];
const NOT_INDIA = /\busa?\b|\bu\.?s\.?\b|united states|canada|europe|emea|united kingdom|\buk\b|germany|france|australia|brazil|poland|netherlands|latin america/;

function indiaFriendly(j) {
  // True for jobs in India and remote jobs open to India (not remote jobs tied to one country).
  const loc = (j.location || "").toLowerCase();
  if (INDIA_PLACES.some(w => loc.includes(w))) return true;
  return j.work_mode === "Remote" && !NOT_INDIA.test(loc);
}

function jobFiltered(list, opts) {
  const q = ($("#jobQ")?.value || "").trim().toLowerCase();
  const loc = $("#jobLoc")?.value || "";
  const mode = $("#jobMode")?.value || "";
  const type = $("#jobType")?.value || "";
  const region = $("#jobRegion")?.value || "india";
  const sort = $("#jobSort")?.value || "match";
  const out = list.filter(j => {
    const hay = [j.title, j.company, j.location, j.description, ...(j.skills || []),
      ...(j.matched_skills || []), ...(j.missing_skills || [])].join(" ").toLowerCase();
    if (q && !q.split(/\s+/).every(w => hay.includes(w))) return false;
    if (region === "india" && !indiaFriendly(j)) return false;
    if (loc) {
      const inLoc = (j.location || "").toLowerCase().includes(loc.toLowerCase());
      if (!inLoc && !(loc === "Remote" && j.work_mode === "Remote")) return false;
    }
    if (mode && j.work_mode !== mode) return false;
    if (type && j.job_type !== type) return false;
    return true;
  });
  if (sort === "experience") out.sort((a, b) => a.experience_months - b.experience_months || a.title.localeCompare(b.title));
  else if (sort === "company") out.sort((a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title));
  else if (opts.score) out.sort((a, b) => b.score - a.score);
  else out.sort((a, b) => a.experience_months - b.experience_months || a.title.localeCompare(b.title));
  return out;
}

async function loadApplications() {
  const data = await api("/applications");
  jobState.apps = data.applications || [];
  jobState.appCounts = data.counts || {};
}

function drawApplications() {
  const out = $("#jobOut");
  if (!out) return;
  const counts = jobState.appCounts || {};
  const statusClass = s => s === "Offer" ? "good" : s === "Rejected" ? "bad" : s === "Interview" ? "warn" : "";
  const list = jobState.appFilter === "All" ? jobState.apps : jobState.apps.filter(a => a.status === jobState.appFilter);
  out.innerHTML = `
    <div class="card stack tracker-form">
      <h3 class="card-title" style="margin:0">Add a job application</h3>
      <p class="muted" style="margin:0">Type a job you applied to. Pick its status and update it as you move forward.</p>
      <div class="row">
        <label>Job title<input id="appTitle" placeholder="Data Analyst" maxlength="120" /></label>
        <label>Company<input id="appCompany" placeholder="Company name" maxlength="120" /></label>
        <label>Location<input id="appLocation" placeholder="Pune or Remote" maxlength="120" /></label>
        <label>Status<select id="appStatus">${APP_STATUSES.map(s => `<option>${s}</option>`).join("")}</select></label>
      </div>
      <label>Notes (optional)<input id="appNotes" placeholder="Applied on LinkedIn, follow up next week" maxlength="1000" /></label>
      ${jobState.saved.length ? `<div class="row">
        <label>Or pick a saved job<select id="appPick"><option value="">Choose a saved job</option>${jobState.saved.map((j, i) => `<option value="${j.id}">${esc(j.title)} · ${esc(j.company)}</option>`).join("")}</select></label>
      </div>` : ""}
      <div><button class="btn primary" id="addApp" type="button">Add to tracker</button></div>
    </div>

    <div class="app-summary">
      <button class="app-count${jobState.appFilter === "All" ? " active" : ""}" type="button" data-afilter="All"><b>${jobState.apps.length}</b><span>All</span></button>
      ${APP_STATUSES.map(s => `<button class="app-count${jobState.appFilter === s ? " active" : ""}" type="button" data-afilter="${s}"><b>${counts[s] || 0}</b><span>${s}</span></button>`).join("")}
    </div>

    ${list.length ? list.map(a => `
      <div class="card job-card tracker-item">
        <div class="job-head">
          <div>
            <b>${esc(a.title)}</b> · ${esc(a.company)}
            <div class="muted">${a.location ? esc(a.location) + " · " : ""}Added ${esc(a.created_at || "")}</div>
            ${a.notes ? `<p class="muted" style="margin:6px 0 0">${esc(a.notes)}</p>` : ""}
          </div>
          <div class="job-actions">
            <span class="chip ${statusClass(a.status)}">${esc(a.status)}</span>
            ${httpUrl(a.job_url) ? `<a class="btn small ghost" href="${esc(httpUrl(a.job_url))}" target="_blank" rel="noopener">View job</a>` : ""}
            <select class="tracker-status" data-status="${a.id}" aria-label="Status">${APP_STATUSES.map(s => `<option${s === a.status ? " selected" : ""}>${s}</option>`).join("")}</select>
            <button class="btn small ghost" type="button" data-delapp="${a.id}">Remove</button>
          </div>
        </div>
      </div>`).join("")
      : `<p class="muted">${jobState.apps.length ? `No applications with status ${esc(jobState.appFilter)}.` : "No applications yet. Add the first job you applied to above."}</p>`}`;

  const pick = $("#appPick");
  if (pick) pick.addEventListener("change", () => {
    const job = jobState.saved.find(j => String(j.id) === pick.value);
    if (!job) return;
    $("#appTitle").value = job.title || "";
    $("#appCompany").value = job.company || "";
    $("#appLocation").value = job.location || "";
  });
  $("#addApp").addEventListener("click", async () => {
    const title = $("#appTitle").value.trim();
    const company = $("#appCompany").value.trim();
    if (!title || !company) return toast("Type a job title and company.", true);
    const pickedJob = pick && pick.value ? jobState.saved.find(j => String(j.id) === pick.value) : null;
    try {
      await api("/applications", { method: "POST", body: {
        title, company,
        location: $("#appLocation").value.trim(),
        status: $("#appStatus").value,
        notes: $("#appNotes").value.trim(),
        job_id: pickedJob ? pickedJob.id : null,
      }});
      toast("Application added.");
      await loadApplications();
      drawJobs();
    } catch (err) { toast(err.message, true); }
  });
  out.querySelectorAll("[data-afilter]").forEach(btn => btn.addEventListener("click", () => {
    jobState.appFilter = btn.dataset.afilter;
    drawApplications();
  }));
  out.querySelectorAll("[data-status]").forEach(sel => sel.addEventListener("change", async () => {
    try {
      await api(`/applications/${sel.dataset.status}`, { method: "PATCH", body: { status: sel.value } });
      toast(`Status changed to ${sel.value}.`);
      await loadApplications();
      drawJobs();
    } catch (err) { toast(err.message, true); }
  }));
  out.querySelectorAll("[data-delapp]").forEach(btn => btn.addEventListener("click", async () => {
    if (!confirm("Remove this application from the tracker?")) return;
    try {
      await api(`/applications/${btn.dataset.delapp}`, { method: "DELETE" });
      toast("Application removed.");
      await loadApplications();
      drawJobs();
    } catch (err) { toast(err.message, true); }
  }));
}

function drawJobs() {
  const out = $("#jobOut");
  if (!out) return;
  if (jobState.tab === "apps") { drawApplications(); return; }
  const savedIds = new Set(jobState.saved.map(j => j.id));
  const base = jobState.tab === "rec" ? jobState.recs
    : jobState.tab === "saved" ? jobState.saved : jobState.all;
  const list = jobFiltered(base, { score: jobState.tab === "rec" });
  const stats = $("#jobStats");
  if (stats) {
    const strong = jobState.recs.filter(j => j.score >= 75).length;
    const top = jobState.recs[0];
    stats.innerHTML = `
      <div class="stat"><span class="muted">Jobs found</span><b>${jobState.all.length}</b><span class="muted">${jobState.recs.length} matched to your profile</span></div>
      <div class="stat"><span class="muted">Strong matches</span><b>${strong}</b><span class="muted">score 75% or more</span></div>
      <div class="stat"><span class="muted">Saved jobs</span><b>${jobState.saved.length}</b><span class="muted">${top ? "Top pick: " + esc(top.title) : "Save jobs to apply later"}</span></div>
      <div class="stat"><span class="muted">Live from job sites</span><b>${jobState.live}</b><span class="muted">${jobState.updatedAt ? "Updated " + esc(new Date(jobState.updatedAt).toLocaleString()) : "Auto-updates every 6 hours"}</span></div>`;
  }
  if (!list.length) {
    if (jobState.tab === "rec") {
      out.innerHTML = `<p class="muted">${jobState.recError ? esc(jobState.recError) : "No jobs match these filters."}</p>`;
    } else if (jobState.tab === "saved" && !jobState.saved.length) {
      out.innerHTML = '<p class="muted">No saved jobs yet. Press "Save job" on any job to keep it here.</p>';
    } else {
      out.innerHTML = '<p class="muted">No jobs match these filters. Clear the search or change the filters.</p>';
    }
    return;
  }
  const appliedIds = new Set(jobState.apps.map(a => a.job_id).filter(Boolean));
  out.innerHTML = `<p class="muted" style="margin-bottom:10px">Showing ${list.length} of ${base.length} jobs.</p>` +
    list.map(j => jobCard(j, {
      saved: savedIds.has(j.job_id ?? j.id),
      applied: appliedIds.has(j.job_id ?? j.id),
      showScore: jobState.tab === "rec",
    })).join("");
  out.querySelectorAll("[data-save]").forEach(btn => btn.addEventListener("click", () => toggleJobSave(Number(btn.dataset.save))));
  out.querySelectorAll("[data-apply]").forEach(btn => btn.addEventListener("click", () => applyToJob(Number(btn.dataset.apply))));
}

async function applyToJob(jobId) {
  try {
    const res = await api(`/jobs/${jobId}/apply`, { method: "POST" });
    await loadApplications();
    if (res.already_applied) {
      toast("Already in your Applications tracker. Check its status there.");
    } else {
      toast("Job post opened in a new tab. Added to your Applications tracker as Applied.");
    }
    drawJobs();
  } catch (err) { toast(err.message, true); }
}

async function toggleJobSave(jobId) {
  try {
    const res = await api(`/jobs/${jobId}/save`, { method: "POST" });
    if (res.saved) {
      const found = jobState.recs.find(j => j.job_id === jobId) || jobState.all.find(j => j.id === jobId);
      if (found && !jobState.saved.some(j => j.id === jobId)) {
        jobState.saved.unshift({ ...found, id: jobId, saved: true });
      }
    } else {
      jobState.saved = jobState.saved.filter(j => j.id !== jobId);
    }
    jobState.recs.forEach(j => { if (j.job_id === jobId) j.saved = res.saved; });
    jobState.all.forEach(j => { if (j.id === jobId) j.saved = res.saved; });
    toast(res.saved ? "Job saved." : "Job removed from saved jobs.");
    drawJobs();
  } catch (err) { toast(err.message, true); }
}

async function renderJobs() {
  const p = state.profile;
  view().innerHTML = `
    <h2>Job recommendations</h2>
    <p class="section-note">Matches use your profile, skills and target role. Press <b>Apply now</b> on a job to open its job post and add it to your <b>Applications</b> tracker. Change the status there as you move forward. Sample jobs without a direct link open a LinkedIn search for the same role. The <b>Region</b> filter shows India and remote jobs open to India by default.</p>
    <div class="stats" id="jobStats"></div>
    <div class="card stack">
      <div class="row job-filters">
        <label>Search jobs<input id="jobQ" placeholder="Title, company or skill" /></label>
        <label>Region<select id="jobRegion"><option value="india" selected>India & remote open to India</option><option value="">All regions</option></select></label>
        <label>Location<select id="jobLoc"><option value="">All locations</option></select></label>
        <label>Work mode<select id="jobMode"><option value="">All modes</option><option>Remote</option><option>Hybrid</option><option>On-site</option></select></label>
        <label>Job type<select id="jobType"><option value="">All types</option><option>Full-time</option><option>Internship</option></select></label>
        <label>Sort<select id="jobSort"><option value="match">Best match</option><option value="experience">Experience: low to high</option><option value="company">Company A to Z</option></select></label>
      </div>
      <div class="tabs" style="margin:0">
        <button class="tab active" type="button" data-jtab="rec">Recommended</button>
        <button class="tab" type="button" data-jtab="all">All jobs</button>
        <button class="tab" type="button" data-jtab="saved">Saved jobs</button>
        <button class="tab" type="button" data-jtab="apps">Applications</button>
      </div>
      <div class="muted">Target role: ${esc(p.target_role || "not set")} · Skills: ${Object.keys(p.skills || {}).length}</div>
      <div class="job-actions">
        <span class="muted" id="jobUpdated"></span>
        <button class="btn small ghost" id="jobRefresh" type="button">Refresh jobs</button>
      </div>
    </div>
    <div id="jobOut" style="margin-top:16px"><p class="muted">Loading jobs...</p></div>`;

  $("#jobRefresh").addEventListener("click", async () => {
    const btn = $("#jobRefresh");
    btn.disabled = true;
    btn.textContent = "Refreshing...";
    try {
      const res = await api("/jobs/refresh", { method: "POST" });
      toast(`Jobs updated: ${res.live_jobs} live jobs.`);
      await renderJobs();
    } catch (err) {
      toast(err.message, true);
      btn.disabled = false;
      btn.textContent = "Refresh jobs";
    }
  });

  ["jobQ", "jobLoc", "jobMode", "jobType", "jobSort", "jobRegion"].forEach(id => {
    $("#" + id).addEventListener(id === "jobQ" ? "input" : "change", drawJobs);
  });
  view().querySelectorAll("[data-jtab]").forEach(btn => btn.addEventListener("click", () => {
    jobState.tab = btn.dataset.jtab;
    view().querySelectorAll("[data-jtab]").forEach(b => b.classList.toggle("active", b === btn));
    drawJobs();
  }));

  try {
    const [recData, searchData, savedData] = await Promise.all([
      api("/jobs/recommend?limit=200").catch(err => ({ recommendations: [], error: err.message })),
      api("/jobs/search?limit=200"),
      api("/jobs/saved"),
      loadApplications().catch(() => {}),
    ]);
    jobState.recs = recData.recommendations || [];
    jobState.recError = recData.error || "";
    jobState.all = searchData.jobs || [];
    jobState.saved = savedData.jobs || [];
    jobState.updatedAt = searchData.updated_at || recData.updated_at || "";
    jobState.live = searchData.live_jobs ?? recData.live_jobs ?? 0;
    const updatedEl = $("#jobUpdated");
    if (updatedEl) updatedEl.textContent = jobUpdatedText();
    jobState.tab = jobState.recs.length ? "rec" : "all";
    view().querySelectorAll("[data-jtab]").forEach(b => b.classList.toggle("active", b.dataset.jtab === jobState.tab));
    const locs = [...new Set([...jobState.all.map(j => j.location), ...jobState.recs.map(j => j.location)].filter(Boolean))].sort();
    $("#jobLoc").innerHTML = '<option value="">All locations</option>' + locs.map(l => `<option>${esc(l)}</option>`).join("");
    drawJobs();
  } catch (err) {
    $("#jobOut").innerHTML = `<p class="error">${esc(err.message)}</p>`;
  }
}

/* ---------- skill gap ---------- */

async function renderSkillGap() {
  view().innerHTML = `
    <h2>Skill gap analysis</h2>
    <p class="section-note">Compare your current skills with the skills a role needs.</p>
    <div class="card row">
      <label>Role<select id="gRole">${roleOptions(state.profile.target_role)}</select></label>
      <button class="btn primary" id="runGap" type="button">Check my gaps</button>
    </div>
    <div id="gapOut" style="margin-top:16px"></div>`;
  $("#runGap").addEventListener("click", async () => {
    try {
      const res = await api("/skillgap", { method: "POST", body: { target_role: $("#gRole").value } });
      $("#gapOut").innerHTML = `
        <div class="card">
          <h3 style="margin-top:0">${esc(res.target_role)} readiness: ${res.readiness}%</h3>
          <div class="bar"><div style="width:${res.readiness}%"></div></div>
          <table>
            <tr><th>Skill</th><th>Status</th><th>Action</th></tr>
            ${res.requirements.map(r => `<tr><td>${esc(r.skill)}</td>
              <td><span class="chip ${r.level == 2 ? "good" : r.level == 1 ? "" : "bad"}">${esc(r.status)}</span></td>
              <td>${esc(r.action)}</td></tr>`).join("")}
          </table>
        </div>
        <div class="card" style="margin-top:14px">
          <h3 style="margin-top:0">Your week-by-week roadmap</h3>
          <p class="muted" style="margin-top:0">Follow one week at a time. Each week covers your missing skills for ${esc(res.target_role)}.</p>
          ${(res.roadmap || []).length ? `<ol class="roadmap">${res.roadmap.map(w => `
            <li class="road-week">
              <div class="road-head">
                <span class="road-no">Week ${w.week}</span>
                <b>${esc(w.title)}</b>
                <span class="chip">${esc(w.focus)}</span>
              </div>
              <ul class="clean road-tasks">${w.tasks.map(t => `<li>${esc(t)}</li>`).join("")}</ul>
              <p class="road-practice"><b>Practice task:</b> ${esc(w.practice)}</p>
            </li>`).join("")}</ol>`
            : '<p class="muted">You already have every skill for this role. Keep practising to stay ready.</p>'}
          ${res.extra_skills.length ? `<p style="margin-top:12px"><b>Other skills you have:</b> ${chips(res.extra_skills)}</p>` : ""}
        </div>`;
    } catch (err) { toast(err.message, true); }
  });
}

/* ---------- admin ---------- */

async function renderAdmin() {
  const [stats, { students }] = await Promise.all([api("/admin/stats"), api("/admin/students")]);
  view().innerHTML = `
    <h2>Admin dashboard</h2>
    <p class="section-note">Platform use, popular roles and the skills students miss most.</p>
    <div class="stats">
      <div class="stat"><span class="muted">Students</span><b>${stats.students}</b><span class="muted">${stats.resumes} resumes built</span></div>
      <div class="stat"><span class="muted">Resume analyses</span><b>${stats.resume_analyses}</b><span class="muted">avg score ${stats.average_resume_score}</span></div>
      <div class="stat"><span class="muted">Interview answers</span><b>${stats.interview_answers}</b><span class="muted">avg score ${stats.average_interview_score}</span></div>
      <div class="stat"><span class="muted">Aptitude tests</span><b>${stats.aptitude_tests}</b><span class="muted">avg ${stats.average_aptitude_percent}%</span></div>
    </div>

    <div class="card">
      <h3 style="margin-top:0">Most requested roles</h3>
      ${stats.requested_roles.length
        ? `<table><tr><th>Role</th><th>Students</th></tr>${stats.requested_roles.map(r => `<tr><td>${esc(r.role)}</td><td>${r.count}</td></tr>`).join("")}</table>`
        : '<p class="muted">No target role is set yet.</p>'}
    </div>

    <div class="card" style="margin-top:14px">
      <h3 style="margin-top:0">Skills students miss most</h3>
      ${stats.top_missing_skills.length
        ? chips(stats.top_missing_skills.map(m => `${m.skill} (${m.count})`), "bad")
        : '<p class="muted">No resume analysis yet.</p>'}
      <p class="muted" style="margin-top:12px">Content: ${stats.content.interview_questions} interview questions, ${stats.content.aptitude_questions} aptitude questions, ${stats.content.jobs} jobs.</p>
    </div>

    <div class="card" style="margin-top:14px">
      <h3 style="margin-top:0">Users</h3>
      <table>
        <tr><th>Name</th><th>Email</th><th>Role</th><th>Target role</th><th>Resumes</th><th>Interviews</th><th>Aptitude</th><th>Last active</th><th></th></tr>
        ${students.map(s => `<tr data-user="${s.id}">
          <td>${esc(s.name)}</td><td>${esc(s.email)}</td><td>${esc(s.role)}</td>
          <td>${esc(s.target_role || "—")}</td><td>${s.resumes}</td><td>${s.interviews}</td>
          <td>${s.aptitude_percent}%</td><td>${esc(s.last_active || "—")}</td>
          <td>${s.role === "admin" ? "" : `<button class="btn small" type="button" data-del="${s.id}">Delete</button>`}</td>
        </tr>`).join("")}
      </table>
    </div>`;

  view().querySelectorAll("[data-del]").forEach(btn => btn.addEventListener("click", async () => {
    const row = btn.closest("tr");
    const name = row.querySelector("td").textContent;
    if (!confirm(`Delete ${name} and all their data?`)) return;
    try {
      await api(`/admin/students/${btn.dataset.del}`, { method: "DELETE" });
      toast("User deleted.");
      await renderAdmin();
    } catch (err) { toast(err.message, true); }
  }));
}

async function saveProfileTarget() {
  const p = state.profile;
  await api("/profile", { method: "PUT", body: {
    education: p.education, branch: p.branch, interests: p.interests,
    skills: p.skills || {}, target_role: p.target_role,
  }});
  state.profile = await api("/profile");
}

/* ---------- landing page animations ---------- */

function scrollToAuth(focusSelector) {
  const card = $("#authView");
  if (!card) return;
  card.scrollIntoView({ behavior: "smooth", block: "center" });
  if (!focusSelector) return;
  setTimeout(() => { const el = $(focusSelector); if (el) el.focus({ preventScroll: true }); }, 550);
}

$("#ctaStart").addEventListener("click", () => {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.toggle("active", b.dataset.auth === "register"));
  hidePhoneForm();
  $("#loginForm").classList.add("hidden");
  $("#forgotForm").classList.add("hidden");
  $("#registerForm").classList.remove("hidden");
  hideAuthMessages();
  scrollToAuth("#registerForm [name=name]");
});

$("#ctaLogin").addEventListener("click", () => {
  showLoginForm();
  hideAuthMessages();
  scrollToAuth("#loginForm [name=email]");
});

function initLanding() {
  const typed = $("#typeWord");
  const words = ["resume.", "interviews.", "aptitude tests.", "job matches.", "skill plan."];
  if (typed) {
    let w = 0, ch = 0, back = false;
    (function tick() {
      const word = words[w];
      ch += back ? -1 : 1;
      typed.textContent = word.slice(0, ch);
      let wait = back ? 45 : 95;
      if (!back && ch === word.length) { back = true; wait = 1400; }
      else if (back && ch === 0) { back = false; w = (w + 1) % words.length; wait = 260; }
      setTimeout(tick, wait);
    })();
  }

  const counters = document.querySelectorAll("[data-count]");
  counters.forEach(el => {
    const target = Number(el.dataset.count) || 0;
    const start = performance.now();
    const run = now => {
      const p = Math.min(1, (now - start) / 1200);
      el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(run);
    };
    requestAnimationFrame(run);
  });

  const items = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window)) {
    items.forEach(el => el.classList.add("in"));
    return;
  }
  const io = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) { entry.target.classList.add("in"); io.unobserve(entry.target); }
    });
  }, { threshold: 0.12 });
  items.forEach(el => io.observe(el));
}

/* ---------- boot ---------- */

(async () => {
  initLanding();
  loadProviders();
  const params = new URLSearchParams(location.search);
  const oauthToken = params.get("oauth_token");
  const authError = params.get("auth_error");
  if (oauthToken || authError) history.replaceState(null, "", location.pathname);
  if (oauthToken) {
    try { await startSession(oauthToken); return; }
    catch (_) { localStorage.removeItem("cn_token"); state.token = null; showLoginForm(); showAuthError("Login did not work. Please try again."); }
  }
  if (authError) showAuthError(AUTH_ERRORS[authError] || "Login did not work. Please try again.");
  if (!state.token) return;
  try { await boot(); } catch (_) { localStorage.removeItem("cn_token"); state.token = null; }
})();
