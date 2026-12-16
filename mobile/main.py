"""CareerNova AI phone app (Kivy).

Run on a computer:  python mobile/main.py
Run on Android:     buildozer android debug   (see the notes in the final answer)

The app talks to the FastAPI backend. Set CN_API_URL if the backend is not on this computer.
"""
import os
import sys
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.properties import ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_client import ApiError, CareerNovaClient  # noqa: E402

ACCENT = (0.29, 0.55, 1, 1)
TEXT = (0.92, 0.94, 1, 1)
MUTED = (0.62, 0.67, 0.78, 1)
BG = (0.08, 0.10, 0.14, 1)
CARD_BG = (0.13, 0.16, 0.22, 1)

LEVELS = {0: "Not learned", 1: "Needs improvement", 2: "Learned"}


# ---------- small widgets ----------

def wrapped(text="", font_size="14sp", bold=False, color=TEXT):
    """A label that wraps and grows with its text."""
    label = Label(text=text, font_size=font_size, bold=bold, color=color,
                  size_hint_y=None, halign="left", valign="top")
    label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    label.bind(texture_size=lambda w, v: setattr(w, "height", max(dp(20), v[1])))
    return label


def heading(text):
    return wrapped(text, font_size="19sp", bold=True)


def note(text):
    return wrapped(text, font_size="13sp", color=MUTED)


class Card(BoxLayout):
    def __init__(self, **kw):
        kw.setdefault("orientation", "vertical")
        kw.setdefault("padding", dp(12))
        kw.setdefault("spacing", dp(8))
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.bind(minimum_height=self.setter("height"))


def button(text, on_press=None, primary=False, height=dp(44)):
    btn = Button(text=text, size_hint_y=None, height=height, bold=True)
    if primary:
        btn.background_normal = ""
        btn.background_color = ACCENT
    if on_press:
        btn.bind(on_release=lambda *_: on_press())
    return btn


def field(caption, text="", multiline=False, password=False, height=None):
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
    box.add_widget(note(caption))
    inner = height or (dp(110) if multiline else dp(42))
    box.height = inner + dp(26)
    ti = TextInput(text=text, multiline=multiline, password=password, size_hint_y=None,
                   height=inner, font_size="14sp", padding=[dp(8), dp(8)],
                   background_color=CARD_BG, foreground_color=TEXT, cursor_color=TEXT)
    box.add_widget(ti)
    return box, ti


def scroll_body(widget, size_hint=(0.95, 0.85)):
    """Wrap a widget in a scroll view for a popup."""
    scroll = ScrollView(size_hint=size_hint)
    holder = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
    holder.bind(minimum_height=holder.setter("height"))
    holder.add_widget(widget)
    scroll.add_widget(holder)
    return scroll


# ---------- login ----------

class LoginScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10), size_hint_y=None)
        root.bind(minimum_height=root.setter("height"))

        root.add_widget(wrapped("CareerNova AI", font_size="26sp", bold=True))
        root.add_widget(note("One place for your resume, interview practice, aptitude tests and job matches."))

        card = Card()
        card.add_widget(wrapped("Log in", font_size="17sp", bold=True))
        email_box, self.email = field("Email")
        pass_box, self.password = field("Password", password=True)
        card.add_widget(email_box)
        card.add_widget(pass_box)
        card.add_widget(button("Log in", self.do_login, primary=True))
        card.add_widget(button("Forgot password?", self.open_forgot))
        root.add_widget(card)

        new_card = Card()
        new_card.add_widget(wrapped("New here? Create an account", font_size="17sp", bold=True))
        name_box, self.name_input = field("Full name")
        remail_box, self.remail_input = field("Email")
        rpass_box, self.rpass_input = field("Password (at least 6 characters)", password=True)
        for box in (name_box, remail_box, rpass_box):
            new_card.add_widget(box)
        new_card.add_widget(button("Create account", self.do_register))
        root.add_widget(new_card)

        self.status = note("")
        root.add_widget(self.status)

        scroll = ScrollView()
        scroll.add_widget(root)
        self.add_widget(scroll)

    def set_status(self, text, bad=False):
        self.status.text = text
        self.status.color = (1, 0.45, 0.45, 1) if bad else MUTED

    def do_login(self):
        app = App.get_running_app()
        email, password = self.email.text.strip(), self.password.text
        if not email or not password:
            return self.set_status("Type your email and password.", bad=True)
        self.set_status("Checking…")
        app.call(lambda: app.client.login(email, password), app.after_login,
                 lambda msg: self.set_status(msg, bad=True))

    def open_forgot(self):
        app = App.get_running_app()
        box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        box.add_widget(wrapped("Reset your password", font_size="17sp", bold=True))
        box.add_widget(note("Press Send code first. Then type the 6-digit code and a new password. "
                              "In local mode, the code shows in the server window."))
        email_box, email = field("Email")
        email.text = self.email.text.strip()
        code_box, code = field("Reset code")
        pass_box, newpass = field("New password (at least 6 characters)", password=True)
        status = note("")
        popup = Popup(title="Forgot password", content=box, size_hint=(0.92, 0.9))

        def send():
            address = email.text.strip()
            if not address:
                status.text = "Type your email first."
                return
            status.text = "Sending…"
            app.call(lambda: app.client.forgot_password(address),
                     lambda r: setattr(status, "text", r.get("message", "Code sent.")),
                     lambda m: setattr(status, "text", m))

        def save():
            address, reset_code, password = email.text.strip(), code.text.strip(), newpass.text
            if len(reset_code) != 6:
                status.text = "Type the 6-digit code."
                return
            if len(password) < 6:
                status.text = "Use a password of 6 or more characters."
                return
            status.text = "Saving…"

            def done(_):
                self.password.text = ""
                self.set_status("Password changed. Log in with your new password.")
                popup.dismiss()

            app.call(lambda: app.client.reset_password(address, reset_code, password), done,
                     lambda m: setattr(status, "text", m))

        box.add_widget(email_box)
        box.add_widget(button("Send code", send))
        box.add_widget(code_box)
        box.add_widget(pass_box)
        box.add_widget(button("Set new password", save, primary=True))
        box.add_widget(status)
        popup.open()

    def do_register(self):
        app = App.get_running_app()
        name = self.name_input.text.strip()
        email = self.remail_input.text.strip()
        password = self.rpass_input.text
        if len(name) < 2 or not email or len(password) < 6:
            return self.set_status("Add your name, email and a password of 6 or more characters.", bad=True)
        self.set_status("Creating your account…")
        app.call(lambda: app.client.register(name, email, password), app.after_login,
                 lambda msg: self.set_status(msg, bad=True))


# ---------- home ----------

SECTIONS = [
    ("dashboard", "Home"),
    ("profile", "Profile"),
    ("resume", "Resume"),
    ("analysis", "Analyse"),
    ("interview", "Interview"),
    ("aptitude", "Test"),
    ("jobs", "Jobs"),
    ("skillgap", "Gap"),
]


class HomeScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation="vertical")
        self.nav = BoxLayout(orientation="horizontal", size_hint=(None, None), height=dp(46), spacing=dp(4))
        self.nav.bind(minimum_width=self.nav.setter("width"))
        nav_scroll = ScrollView(size_hint_y=None, height=dp(50), do_scroll_y=False)
        nav_scroll.add_widget(self.nav)

        self.container = BoxLayout(orientation="vertical", size_hint_y=None,
                                   padding=[dp(12)] * 2, spacing=dp(12))
        self.container.bind(minimum_height=self.container.setter("height"))
        body = ScrollView()
        body.add_widget(self.container)

        root.add_widget(nav_scroll)
        root.add_widget(body)
        self.add_widget(root)
        self.section = None

    # ---------- helpers ----------

    def add(self, widget):
        self.container.add_widget(widget)

    def clear(self):
        self.container.clear_widgets()

    def message(self, text, bad=False):
        self.add(wrapped(text, color=(1, 0.45, 0.45, 1) if bad else MUTED))

    def toast(self, text, title="CareerNova"):
        Popup(title=title, content=scroll_body(wrapped(text)), size_hint=(0.9, 0.5)).open()

    def build_nav(self):
        self.nav.clear_widgets()
        for key, label in SECTIONS:
            btn = ToggleButton(text=label, group="nav", size_hint=(None, None),
                               width=dp(78), height=dp(42), bold=True)
            btn.state = "down" if key == self.section else "normal"
            btn.bind(on_release=lambda b, k=key: self.show(k))
            self.nav.add_widget(btn)
        self.nav.add_widget(button("Log out", self.logout, height=dp(42)))

    def logout(self):
        app = App.get_running_app()
        app.client.logout()
        app.user, app.profile, app.roles = None, {}, []
        app.sm.current = "login"

    def show(self, key):
        self.section = key
        self.build_nav()
        self.clear()
        self.message("Loading…")
        getattr(self, "render_" + key)()
        Clock.schedule_once(lambda dt: setattr(App.get_running_app(), "user", App.get_running_app().user), 0)

    def role_spinner(self, selected="", height=dp(44)):
        app = App.get_running_app()
        names = [r["name"] for r in app.roles]
        values = ["Not set"] + names
        shown = selected if selected in names else "Not set"
        return Spinner(text=shown, values=values, size_hint_y=None, height=height)

    def picked_role(self, spinner):
        return "" if spinner.text == "Not set" else spinner.text

    # ---------- dashboard ----------

    def render_dashboard(self):
        app = App.get_running_app()
        app.call(app.client.dashboard, self.draw_dashboard, lambda m: self.fail(m))

    def draw_dashboard(self, d):
        app = App.get_running_app()
        self.clear()
        self.add(heading("Progress dashboard"))
        role = app.profile.get("target_role") or "not set"
        self.add(note(f"Target role: {role}"))

        card = Card()
        rows = [
            ("Resume analyses", d["resume_analyses"], f"avg score {d['average_resume_score']}"),
            ("Interview answers", d["interview_answers"], f"avg score {d['average_interview_score']}"),
            ("Aptitude tests", d["aptitude_tests"], f"avg {d['average_aptitude_percent']}%"),
        ]
        for caption, big, small in rows:
            line = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(28))
            line.add_widget(wrapped(caption, color=MUTED))
            line.add_widget(wrapped(f"{big} · {small}", bold=True))
            card.add_widget(line)
        self.add(card)

        activity = Card()
        activity.add_widget(wrapped("Recent activity", font_size="16sp", bold=True))
        if d["activity"]:
            for item in d["activity"]:
                activity.add_widget(wrapped(item["detail"], font_size="13sp"))
        else:
            activity.add_widget(note("No activity yet. Start with your profile."))
        self.add(activity)

    def fail(self, msg):
        self.clear()
        self.message(msg, bad=True)

    # ---------- profile ----------

    def render_profile(self):
        app = App.get_running_app()
        p = app.profile
        self.skills = dict(p.get("skills") or {})
        self.clear()
        self.add(heading("My profile"))
        self.add(note("Your profile feeds job matches and skill gap analysis."))

        card = Card()
        edu_box, self.edu = field("Education", p.get("education", ""))
        br_box, self.branch = field("Branch or stream", p.get("branch", ""))
        in_box, self.interests = field("Career interests", p.get("interests", ""))
        for box in (edu_box, br_box, in_box):
            card.add_widget(box)
        card.add_widget(note("Target role"))
        self.role = self.role_spinner(p.get("target_role", ""))
        card.add_widget(self.role)

        card.add_widget(wrapped("Skills", font_size="16sp", bold=True))
        self.skill_text = note("")
        self.draw_skills()
        all_skills = []
        for role in app.roles:
            for skill in role["skills"]:
                if skill not in all_skills:
                    all_skills.append(skill)
        self.skill_name = Spinner(text=all_skills[0] if all_skills else "", values=all_skills,
                                  size_hint_y=None, height=dp(40))
        self.skill_level = Spinner(text="Needs improvement", values=list(LEVELS.values()),
                                   size_hint_y=None, height=dp(40))
        card.add_widget(self.skill_text)
        card.add_widget(self.skill_name)
        card.add_widget(self.skill_level)
        card.add_widget(button("Add this skill", self.add_skill, height=dp(40)))
        card.add_widget(button("Save profile", self.save_profile, primary=True))
        self.add(card)

    def draw_skills(self):
        if not self.skills:
            self.skill_text.text = "No skills added yet."
            return
        parts = [f"{name} · {LEVELS.get(level, '')}" for name, level in self.skills.items()]
        self.skill_text.text = ", ".join(parts)

    def add_skill(self):
        name = self.skill_name.text.strip()
        if not name:
            return
        reverse = {v: k for k, v in LEVELS.items()}
        self.skills[name] = reverse.get(self.skill_level.text, 1)
        self.draw_skills()

    def save_profile(self):
        app = App.get_running_app()
        self.message("Saving…")
        app.call(
            lambda: app.client.save_profile(
                self.edu.text, self.branch.text, self.skills,
                self.interests.text, self.picked_role(self.role),
            ),
            lambda _: self.after_profile_save(),
            lambda msg: self.message(msg, bad=True),
        )

    def after_profile_save(self):
        app = App.get_running_app()
        app.call(app.client.get_profile, lambda p: (setattr(app, "profile", p), self.toast("Profile saved.")),
                 lambda m: self.message(m, bad=True))

    # ---------- resume ----------

    def render_resume(self):
        app = App.get_running_app()
        p = app.profile
        self.clear()
        self.add(heading("Resume builder"))
        self.add(note("Fill the form, save, then download the PDF."))

        card = Card()
        title_box, self.r_title = field("Resume title", "My Resume")
        name_box, self.r_name = field("Full name", app.user["name"])
        head_box, self.r_head = field("Headline",
                                      f"{p.get('target_role')} Aspirant" if p.get("target_role") else "Student")
        for box in (title_box, name_box, head_box):
            card.add_widget(box)
        sum_box, self.r_summary = field("Profile summary", multiline=True)
        skill_box, self.r_skills = field("Skills (comma separated)", ", ".join(p.get("skills") or {}))
        for box in (sum_box, skill_box):
            card.add_widget(box)
        degree_box, self.r_degree = field("Education (degree)", p.get("education", ""))
        inst_box, self.r_institute = field("Institute", "")
        card.add_widget(degree_box)
        card.add_widget(inst_box)
        proj_box, self.r_project = field("Project and tools", "")
        card.add_widget(proj_box)
        card.add_widget(button("Save resume", self.save_resume, primary=True))
        self.add(card)

        self.resume_list = Card()
        self.resume_list.add_widget(wrapped("Saved resumes", font_size="16sp", bold=True))
        self.add(self.resume_list)
        self.load_resumes()

    def resume_body(self):
        return {
            "title": self.r_title.text or "My Resume",
            "full_name": self.r_name.text,
            "headline": self.r_head.text,
            "email": App.get_running_app().user["email"],
            "phone": "",
            "summary": self.r_summary.text,
            "skills": [s.strip() for s in self.r_skills.text.split(",") if s.strip()],
            "education": [{"degree": self.r_degree.text, "institute": self.r_institute.text}],
            "projects": [{"title": "", "description": self.r_project.text}],
            "experience": [],
        }

    def save_resume(self):
        app = App.get_running_app()
        self.message("Saving resume…")
        app.call(lambda: app.client.create_resume(self.resume_body()), self.after_resume_save,
                 lambda msg: self.message(msg, bad=True))

    def after_resume_save(self, data):
        self.toast("Resume saved. Pick it below to download the PDF.")
        self.load_resumes()

    def load_resumes(self):
        app = App.get_running_app()
        app.call(app.client.resumes, self.draw_resumes, lambda m: self.message(m, bad=True))

    def draw_resumes(self, resumes):
        self.resume_list.clear_widgets()
        self.resume_list.add_widget(wrapped("Saved resumes", font_size="16sp", bold=True))
        if not resumes:
            self.resume_list.add_widget(note("No saved resume yet."))
            return
        for item in resumes:
            row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(44), spacing=dp(8))
            row.add_widget(wrapped(f"{item['title']}  ({item['created_at']})", font_size="13sp"))
            row.add_widget(button("PDF", lambda i=item["id"]: self.download_pdf(i), height=dp(38)))
            self.resume_list.add_widget(row)

    def download_pdf(self, resume_id):
        app = App.get_running_app()
        self.message("Getting the PDF…")

        def work():
            data = app.client.resume_pdf(resume_id)
            path = os.path.join(app.user_data_dir, f"careernova_resume_{resume_id}.pdf")
            with open(path, "wb") as handle:
                handle.write(data)
            return path

        app.call(work, lambda path: self.toast(f"PDF saved to:\n{path}"), lambda m: self.message(m, bad=True))

    # ---------- resume analysis ----------

    def render_analysis(self):
        app = App.get_running_app()
        self.clear()
        self.add(heading("Resume analysis"))
        self.add(note("Paste your resume text and pick a target role."))
        card = Card()
        card.add_widget(note("Target role"))
        self.a_role = self.role_spinner(app.profile.get("target_role", ""))
        card.add_widget(self.a_role)
        text_box, self.a_text = field("Resume text", multiline=True, height=dp(180))
        card.add_widget(text_box)
        card.add_widget(button("Analyse resume", self.run_analysis, primary=True))
        self.add(card)
        self.analysis_out = Card()
        self.add(self.analysis_out)

    def run_analysis(self):
        app = App.get_running_app()
        self.message("Analysing…")
        app.call(lambda: app.client.analyse(self.picked_role(self.a_role), self.a_text.text),
                 self.draw_analysis, lambda m: self.message(m, bad=True))

    def draw_analysis(self, r):
        self.analysis_out.clear_widgets()
        self.analysis_out.add_widget(wrapped(f"Match score: {r['score']}%", font_size="17sp", bold=True))
        self.analysis_out.add_widget(wrapped("Skills found: " + (", ".join(r["found_skills"]) or "none")))
        self.analysis_out.add_widget(wrapped("Missing skills: " + (", ".join(r["missing_skills"]) or "none"),
                                             color=(1, 0.6, 0.55, 1)))
        self.analysis_out.add_widget(wrapped("Suggestions", font_size="15sp", bold=True))
        for tip in r["suggestions"]:
            self.analysis_out.add_widget(wrapped("• " + tip, font_size="13sp"))

    # ---------- interview ----------

    def render_interview(self):
        app = App.get_running_app()
        self.clear()
        self.add(heading("Interview practice"))
        self.add(note("Answer a question and get a score with points you missed."))
        card = Card()
        card.add_widget(note("Role"))
        self.i_role = self.role_spinner(app.profile.get("target_role", ""))
        card.add_widget(self.i_role)
        card.add_widget(button("Load questions", self.load_questions, primary=True))
        self.add(card)
        self.q_box = Card()
        self.add(self.q_box)
        self.load_questions()

    def load_questions(self):
        app = App.get_running_app()
        app.call(lambda: app.client.interview_questions(self.picked_role(self.i_role)),
                 self.draw_questions, lambda m: self.message(m, bad=True))

    def draw_questions(self, questions):
        self.q_box.clear_widgets()
        self.q_box.add_widget(wrapped(f"{len(questions)} questions", font_size="16sp", bold=True))
        for q in questions:
            block = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
            block.bind(minimum_height=block.setter("height"))
            block.add_widget(wrapped(q["question"], font_size="14sp"))
            block.add_widget(wrapped(q["role"], font_size="12sp", color=MUTED))
            block.add_widget(button("Answer", lambda item=q: self.answer_popup(item), height=dp(38)))
            self.q_box.add_widget(block)

    def answer_popup(self, question):
        app = App.get_running_app()
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        box.add_widget(wrapped(question["question"], font_size="14sp"))
        answer = TextInput(multiline=True, font_size="14sp", background_color=CARD_BG,
                           foreground_color=TEXT, cursor_color=TEXT)
        box.add_widget(answer)
        result = note("")
        box.add_widget(result)
        popup = Popup(title="Your answer", content=box, size_hint=(0.95, 0.85))

        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        row.add_widget(button("Close", lambda: popup.dismiss()))

        def done(res):
            lines = [f"Score: {res['score']}%"]
            lines.extend(res["feedback"])
            result.text = "\n".join(lines)
            result.color = TEXT

        def check():
            result.text = "Checking…"
            app.call(lambda: app.client.answer_question(question["id"], answer.text), done,
                     lambda m: setattr(result, "text", m))

        row.add_widget(button("Check answer", check, primary=True))
        box.add_widget(row)
        popup.open()

    # ---------- aptitude ----------

    def render_aptitude(self):
        self.clear()
        self.add(heading("Aptitude practice"))
        self.add(note("Pick a level and a set, load the questions, then submit."))
        card = Card()
        card.add_widget(note("Level"))
        self.a_diff = Spinner(text="easy", values=["easy", "medium", "hard"],
                              size_hint_y=None, height=dp(44))
        card.add_widget(self.a_diff)
        card.add_widget(note("Set"))
        self.a_set = Spinner(text="1", values=["1", "2", "3", "4", "5"], size_hint_y=None, height=dp(44))
        card.add_widget(self.a_set)
        card.add_widget(button("Load questions", self.load_test, primary=True))
        self.add(card)
        self.apt_status = note("")
        self.add(self.apt_status)
        self.apt_box = Card()
        self.add(self.apt_box)

    def load_test(self):
        app = App.get_running_app()
        self.answers = {}
        self.apt_box.clear_widgets()
        self.apt_status.text = "Loading…"
        difficulty, set_no = self.a_diff.text, int(self.a_set.text)
        app.call(lambda: app.client.aptitude_questions(difficulty, set_no), self.draw_questions_test,
                 lambda m: self.message(m, bad=True))

    def draw_questions_test(self, questions):
        if not questions:
            self.apt_status.text = "No questions for this level and set."
            return
        self.apt_status.text = f"{len(questions)} questions. Answer them, then press Submit test."
        for q in questions:
            card = Card()
            card.add_widget(wrapped(q["question"], font_size="14sp", bold=True))
            card.add_widget(note(f"{q['category']} · {q['topic']}"))
            group = f"q{q['id']}"
            for index, option in enumerate(q["options"]):
                btn = ToggleButton(text=option, group=group, size_hint_y=None, height=dp(42),
                                   font_size="13sp")
                btn.bind(on_release=lambda b, qid=q["id"], i=index: self.answers.__setitem__(qid, i))
                card.add_widget(btn)
            self.apt_box.add_widget(card)
        self.apt_box.add_widget(button("Submit test", self.submit_test, primary=True))

    def submit_test(self):
        app = App.get_running_app()
        if not self.answers:
            return self.message("Answer at least one question.", bad=True)
        app.call(lambda: app.client.submit_test(dict(self.answers)), self.draw_test_result,
                 lambda m: self.message(m, bad=True))

    def draw_test_result(self, r):
        weak = ", ".join(f"{w['topic']} ({w['accuracy']}%)" for w in r["weak_topics"]) or "none"
        self.toast(
            f"Score: {r['score']}/{r['total']} ({r['percent']}%)\n{r['level']}\n\nWeak topics: {weak}",
            title="Test result",
        )

    # ---------- jobs ----------

    def render_jobs(self):
        app = App.get_running_app()
        self.clear()
        self.add(heading("Job recommendations"))
        self.add(note(f"Target role: {app.profile.get('target_role') or 'not set'}"))
        self.add(button("Find my matches", self.load_jobs, primary=True))
        self.job_box = Card()
        self.job_box.add_widget(note("Tap the button to see your matches."))
        self.add(self.job_box)

    def load_jobs(self):
        app = App.get_running_app()
        self.message("Matching jobs…")
        app.call(app.client.recommend_jobs, self.draw_jobs, lambda m: self.message(m, bad=True))

    def draw_jobs(self, items):
        self.job_box.clear_widgets()
        if not items:
            self.job_box.add_widget(note("Add skills to your profile to get matches."))
            return
        for job in items:
            self.job_box.add_widget(wrapped(f"{job['title']} · {job['company']}", font_size="15sp", bold=True))
            self.job_box.add_widget(note(f"{job['location']} · {job['experience_months']} months · match {job['score']}%"))
            self.job_box.add_widget(wrapped(job["reason"], font_size="13sp"))
            self.job_box.add_widget(wrapped("You have: " + (", ".join(job["matched_skills"]) or "none"),
                                            font_size="12sp", color=(0.55, 0.9, 0.6, 1)))
            self.job_box.add_widget(wrapped("Learn: " + (", ".join(job["missing_skills"]) or "none"),
                                            font_size="12sp", color=(1, 0.6, 0.55, 1)))

    # ---------- skill gap ----------

    def render_skillgap(self):
        app = App.get_running_app()
        self.clear()
        self.add(heading("Skill gap analysis"))
        self.add(note("Compare your skills with the skills a role needs."))
        card = Card()
        card.add_widget(note("Role"))
        self.g_role = self.role_spinner(app.profile.get("target_role", ""))
        card.add_widget(self.g_role)
        card.add_widget(button("Check my gaps", self.run_gap, primary=True))
        self.add(card)
        self.gap_box = Card()
        self.add(self.gap_box)

    def run_gap(self):
        app = App.get_running_app()
        self.message("Checking…")
        app.call(lambda: app.client.skill_gap(self.picked_role(self.g_role)), self.draw_gap,
                 lambda m: self.message(m, bad=True))

    def draw_gap(self, r):
        self.gap_box.clear_widgets()
        self.gap_box.add_widget(wrapped(f"{r['target_role']} readiness: {r['readiness']}%",
                                        font_size="17sp", bold=True))
        for req in r["requirements"]:
            self.gap_box.add_widget(wrapped(f"{req['skill']} — {req['status']}", font_size="13sp"))
            if req["action"]:
                self.gap_box.add_widget(wrapped(req["action"], font_size="12sp", color=MUTED))
        self.gap_box.add_widget(wrapped("Your learning plan", font_size="15sp", bold=True))
        if r["plan"]:
            for step in r["plan"]:
                self.gap_box.add_widget(wrapped("• " + step, font_size="13sp"))
        else:
            self.gap_box.add_widget(note("No gaps for this role. Keep practising."))


# ---------- app ----------

class CareerNovaApp(App):
    roles = ListProperty([])
    profile = {}

    def build(self):
        self.title = "CareerNova AI"
        Window.clearcolor = BG
        self.client = CareerNovaClient()
        self.user = None
        self.sm = ScreenManager()
        self.sm.add_widget(LoginScreen(name="login"))
        self.sm.add_widget(HomeScreen(name="home"))
        return self.sm

    def call(self, func, on_success=None, on_error=None):
        """Run a network call in a thread, then update the screen on the main thread."""
        def worker():
            try:
                result = func()
            except ApiError as exc:
                if on_error:
                    Clock.schedule_once(lambda dt: on_error(str(exc)))
                return
            except Exception as exc:  # keep the app alive on any unexpected error
                if on_error:
                    Clock.schedule_once(lambda dt: on_error(f"Something went wrong: {exc}"))
                return
            if on_success:
                Clock.schedule_once(lambda dt: on_success(result))

        threading.Thread(target=worker, daemon=True).start()

    def after_login(self, data):
        def work():
            return self.client.me(), self.client.roles(), self.client.get_profile()

        def done(values):
            self.user, roles, self.profile = values
            self.roles = roles
            self.sm.current = "home"
            self.sm.get_screen("home").show("dashboard")

        self.call(work, done, lambda msg: self.sm.get_screen("login").set_status(msg, bad=True))


if __name__ == "__main__":
    CareerNovaApp().run()
