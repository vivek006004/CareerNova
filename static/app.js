// CareerNova AI frontend
const state = { token: localStorage.getItem("cn_token"), user: null, roles: [], profile: null, resumes: [], active: "dashboard" };

const $ = (sel, root = document) => root.querySelector(sel);
const view = () => $("#view");

async function api(path, { method = "GET", body, raw = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (state.token) headers.Authorization = "Bearer " + state.token;
  const res = await fetch("/api" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  if (res.status === 401) return logout();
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

function hidePhoneForm() {
  const phone = $("#phoneForm");
  if (phone) phone.classList.add("hidden");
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
  apple_failed: "Apple login did not work. Please try again.",
  state: "This login link is old or was used. Please try again.",
};

let socialProviders = { google: false, apple: false, phone: true, sms: false };

async function loadProviders() {
  try { socialProviders = await api("/auth/providers"); } catch (_) { /* keep the defaults */ }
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
$("#appleBtn").addEventListener("click", () => startOAuth("apple"));

$("#phoneBtn").addEventListener("click", () => {
  document.querySelectorAll("[data-auth]").forEach(b => b.classList.remove("active"));
  ["#loginForm", "#registerForm", "#forgotForm"].forEach(s => $(s).classList.add("hidden"));
  $("#authTabs").classList.add("hidden");
  $("#phoneForm").classList.remove("hidden");
  $("#phoneForm").reset();
  $("#phoneStep2").classList.add("hidden");
  $("#phoneSubmit").textContent = "Send code";
  $("#phoneNote").textContent = "Type your phone number with the country code. We will send you a 6-digit code.";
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
      $("#phoneNote").textContent = "Type the 6-digit code we sent. In local mode, the code shows in the server window.";
      showAuthInfo(data.message);
      return;
    }
    const code = String(f.get("code") || "").trim();
    if (code.length !== 6) return showAuthError("Type the 6-digit code.");
    const data = await api("/auth/phone/verify", { method: "POST", body: { phone: $("#phoneStored").value, code } });
    await startSession(data.token, data.name);
  } catch (err) { showAuthError(err.message); }
});

$("#logoutBtn").addEventListener("click", () => logout());

function logout() {
  if (state.token) api("/logout", { method: "POST" }).catch(() => {});
  localStorage.removeItem("cn_token");
  state.token = null; state.user = null;
  $("#appView").classList.add("hidden");
  $("#landingView").classList.remove("hidden");
  $("#authView").classList.remove("hidden");
  $("#logoutBtn").classList.add("hidden");
  $("#userLabel").textContent = "";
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
  if (state.user.role === "admin" && state.active === "dashboard") state.active = "admin";
  buildNav();
  await render();
}

const STUDENT_SECTIONS = [
  ["dashboard", "Progress dashboard"],
  ["profile", "My profile"],
  ["resume", "Resume builder"],
  ["analysis", "Resume analysis"],
  ["interview", "Interview practice"],
  ["aptitude", "Aptitude practice"],
  ["jobs", "Job recommendations"],
  ["skillgap", "Skill gap analysis"],
];

function sections() {
  const list = STUDENT_SECTIONS.slice();
  if (state.user && state.user.role === "admin") list.push(["admin", "Admin dashboard"]);
  return list;
}

function buildNav() {
  $("#nav").innerHTML = sections().map(([key, label]) =>
    `<button data-section="${key}" class="${state.active === key ? "active" : ""}">${label}</button>`).join("");
  $("#nav").querySelectorAll("button").forEach(b => b.addEventListener("click", () => {
    state.active = b.dataset.section;
    buildNav();
    render();
  }));
}

function roleOptions(selected = "") {
  return state.roles.map(r => `<option value="${esc(r.name)}" ${r.name === selected ? "selected" : ""}>${esc(r.name)}</option>`).join("");
}

async function render() {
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
  const p = state.profile;
  view().innerHTML = `
    <h2>Progress dashboard</h2>
    <p class="section-note">Your preparation at a glance${p.target_role ? ` · Target role: ${esc(p.target_role)}` : ""}.</p>
    <div class="stats">
      <div class="stat"><span class="muted">Resume analyses</span><b>${d.resume_analyses}</b><span class="muted">avg score ${d.average_resume_score}</span></div>
      <div class="stat"><span class="muted">Interview answers</span><b>${d.interview_answers}</b><span class="muted">avg score ${d.average_interview_score}</span></div>
      <div class="stat"><span class="muted">Aptitude tests</span><b>${d.aptitude_tests}</b><span class="muted">avg ${d.average_aptitude_percent}%</span></div>
    </div>
    <div class="card">
      <h3 style="margin-top:0">Recent activity</h3>
      ${d.activity.length ? `<ul class="clean">${d.activity.map(a => `<li>${esc(a.detail)}<small>${esc(a.created_at)}</small></li>`).join("")}</ul>` : '<p class="muted">No activity yet. Start with your profile.</p>'}
    </div>`;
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
          <label>Skill<select id="skillName">${state.roles.flatMap(r => r.skills).filter((v, i, a) => a.indexOf(v) === i).map(s => `<option>${esc(s)}</option>`).join("")}</select></label>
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
      toast("Profile saved.");
    } catch (err) { toast(err.message, true); }
  });
}

/* ---------- resume builder ---------- */

const blankResume = { education: [{}], projects: [{}], experience: [] };

async function renderResume() {
  const { resumes } = await api("/resumes");
  state.resumes = resumes;
  const p = state.profile;

  view().innerHTML = `
    <h2>Resume builder</h2>
    <p class="section-note">Fill the form, save the resume, then download it as a PDF.</p>
    <div class="card stack">
      <div class="row">
        <label>Resume title<input id="rTitle" value="My Resume" /></label>
        <label>Full name<input id="rName" value="${esc(state.user.name)}" /></label>
        <label>Headline<input id="rHeadline" value="${p.target_role ? esc(p.target_role) + " Aspirant" : "Student"}" /></label>
      </div>
      <div class="row">
        <label>Email<input id="rEmail" value="${esc(state.user.email)}" /></label>
        <label>Phone<input id="rPhone" placeholder="10 digit number" /></label>
      </div>
      <label>Profile summary<textarea id="rSummary" placeholder="Short profile: education, strong skills and the role you want."></textarea></label>
      <label>Skills (comma separated)<input id="rSkills" value="${esc(Object.keys(p.skills || {}).join(", "))}" /></label>

      <div>
        <h3>Education</h3>
        <div id="eduRows" class="rowset"></div>
        <button class="btn small" type="button" data-add="edu">Add education</button>
      </div>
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

      <div class="row">
        <button class="btn primary" id="saveResume" type="button">Save resume</button>
        <button class="btn" id="downloadPdf" type="button" disabled>Download PDF</button>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <h3 style="margin-top:0">Saved resumes</h3>
      ${resumes.length ? `<ul class="clean">${resumes.map(r => `<li>${esc(r.title)}<small>${esc(r.created_at)}</small></li>`).join("")}</ul>` : '<p class="muted">No saved resume yet.</p>'}
    </div>`;

  const rows = { edu: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Degree" data-k="degree" value="${esc(required.degree || "")}" />
      <input placeholder="Institute" data-k="institute" value="${esc(required.institute || "")}" />
      <input placeholder="Year" data-k="year" value="${esc(required.year || "")}" />
      <input placeholder="Score" data-k="score" value="${esc(required.score || "")}" />
      <button class="btn small" type="button">Remove</button>`;
    line.querySelector("button").addEventListener("click", () => line.remove());
    $("#eduRows").appendChild(line);
  }, proj: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Project title" data-k="title" value="${esc(required.title || "")}" style="grid-column: span 2" />
      <input placeholder="Description and tools" data-k="description" value="${esc(required.description || "")}" style="grid-column: span 3" />
      <button class="btn small" type="button">Remove</button>`;
    line.querySelector("button").addEventListener("click", () => line.remove());
    $("#projRows").appendChild(line);
  }, exp: required => {
    const line = document.createElement("div");
    line.className = "line";
    line.innerHTML = `<input placeholder="Role" data-k="title" value="${esc(required.title || "")}" />
      <input placeholder="Organisation" data-k="org" value="${esc(required.org || "")}" />
      <input placeholder="Period" data-k="period" value="${esc(required.period || "")}" />
      <input placeholder="What you did" data-k="description" value="${esc(required.description || "")}" style="grid-column: span 2" />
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

    const body = {
      title: $("#rTitle").value || "My Resume",
      full_name: $("#rName").value, headline: $("#rHeadline").value,
      email: $("#rEmail").value, phone: $("#rPhone").value,
      summary: $("#rSummary").value,
      skills: $("#rSkills").value.split(",").map(s => s.trim()).filter(Boolean),
      education: collect("#eduRows", ["degree", "institute", "year", "score"]),
      projects: collect("#projRows", ["title", "description"]),
      experience: collect("#expRows", ["title", "org", "period", "description"]),
    };
    try {
      const res = await api("/resume", { method: "POST", body });
      $("#downloadPdf").disabled = false;
      $("#downloadPdf").dataset.id = res.id;
      const { resumes } = await api("/resumes");
      state.resumes = resumes;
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
    a.href = url; a.download = `CareerNova_Resume_${id}.pdf`; a.click();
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

async function renderInterview() {
  const role = state.profile.target_role || (state.roles[0] && state.roles[0].name);
  const { questions } = await api("/interview/questions?role=" + encodeURIComponent(role));
  view().innerHTML = `
    <h2>Interview practice</h2>
    <p class="section-note">Answer a question and get a score with points you missed.</p>
    <div class="row"><label>Role<select id="iRole">${roleOptions(role)}</select></label></div>
    <div class="card" style="margin-top:14px">
      <ul class="clean" id="qList">
        ${questions.map(q => `<li data-id="${q.id}" data-q="${esc(q.question)}">
          <b>${esc(q.question)}</b><small>${esc(q.role)}</small>
          <div class="answerBox hidden" style="margin-top:8px">
            <textarea placeholder="Type your answer"></textarea>
            <div style="margin-top:8px"><button class="btn small primary" type="button" data-send="${q.id}">Check answer</button></div>
            <div class="result" style="margin-top:8px"></div>
          </div>
        </li>`).join("")}
      </ul>
    </div>
    <div class="card" style="margin-top:16px"><h3 style="margin-top:0">Recent answers</h3><div id="iHistory" class="muted">Loading…</div></div>`;

  $("#iRole").addEventListener("change", async e => {
    state.profile.target_role = e.target.value;
    await saveProfileTarget();
    renderInterview();
  });

  $("#qList").querySelectorAll("li").forEach(li => li.addEventListener("click", e => {
    if (e.target.tagName === "BUTTON" || e.target.tagName === "TEXTAREA") return;
    li.querySelector(".answerBox").classList.toggle("hidden");
  }));

  $("#qList").querySelectorAll("[data-send]").forEach(btn => btn.addEventListener("click", async () => {
    const box = btn.closest(".answerBox");
    const answer = box.querySelector("textarea").value;
    try {
      const res = await api("/interview/answer", { method: "POST", body: { question_id: Number(btn.dataset.send), answer } });
      box.querySelector(".result").innerHTML = `
        <p><b>Score: ${res.score}%</b></p>
        <ul class="clean">${res.feedback.map(f => `<li>${esc(f)}</li>`).join("")}</ul>`;
      loadInterviewHistory();
    } catch (err) { toast(err.message, true); }
  }));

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
          <span class="chip">${pickedLabel()}</span>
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
            <p class="muted" style="margin:6px 0 0">${pickedLabel()} · Time ${fmtTime(seconds)}</p>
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
          <button class="btn primary" type="button" id="backPick">Choose another set</button>
        </div>
      </div>`;
    $("#retrySet").addEventListener("click", () => {
      quiz = { list: quiz.list, index: 0, answers: {}, started: Date.now() };
      showQuiz();
    });
    $("#backPick").addEventListener("click", () => showPick());
  }

  showPick();
}

/* ---------- jobs ---------- */

async function renderJobs() {
  view().innerHTML = `
    <h2>Job recommendations</h2>
    <p class="section-note">Matches are based on your profile, skills and target role.</p>
    <div class="card">
      <button class="btn primary" id="loadJobs" type="button">Find my matches</button>
      <span class="muted" style="margin-left:10px">Target role: ${esc(state.profile.target_role || "not set")}</span>
    </div>
    <div id="jobOut" style="margin-top:16px"></div>`;
  $("#loadJobs").addEventListener("click", async () => {
    try {
      const { recommendations } = await api("/jobs/recommend");
      $("#jobOut").innerHTML = recommendations.length
        ? recommendations.map(j => `<div class="card" style="margin-bottom:12px">
            <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap">
              <div><b>${esc(j.title)}</b> · ${esc(j.company)}<div class="muted">${esc(j.location)} · ${j.experience_months} months experience</div></div>
              <div style="font-size:22px;font-weight:700">${j.score}%</div>
            </div>
            <p style="margin:10px 0 4px">${esc(j.reason)}</p>
            <p><b>You have:</b> ${chips(j.matched_skills, "good")}</p>
            <p><b>Learn:</b> ${chips(j.missing_skills, "bad")}</p>
          </div>`).join("")
        : '<p class="muted">Complete your profile and skills to get matches.</p>';
    } catch (err) { toast(err.message, true); }
  });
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
          <h3 style="margin-top:0">Your learning plan</h3>
          ${res.plan.length ? `<ul class="clean">${res.plan.map(p => `<li>${esc(p)}</li>`).join("")}</ul>` : '<p class="muted">No gaps for this role. Keep practising.</p>'}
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
