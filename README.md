# CareerNova AI

A career preparation platform. It builds resumes, analyses them against a job
role, runs interview practice, sets aptitude tests, recommends jobs and shows
the skills you still need. Students use the web page or the phone app. An
admin sees usage numbers for all students.

## What is inside

| Folder | What it holds |
|---|---|
| `app/` | FastAPI backend, database code and the five study modules |
| `app/modules/` | `resume`, `interview`, `aptitude`, `jobs`, `skillgap` |
| `static/` | Web page for students and admins (HTML, CSS, JavaScript) |
| `mobile/` | Kivy phone app and its API client |
| `scripts/smoke_test.py` | Tests every route against a running server |
| `data/` | SQLite file, created on first start (not in git) |

## Run it on your computer

1. Install Python 3.10 or newer.
2. Install the packages:

   ```bash
   python -m pip install -r requirements.txt
   ```

   If `psycopg` fails to install, run:

   ```bash
   python -m pip install --only-binary :all: -r requirements.txt
   ```

3. Start the server:

   ```bash
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

4. Open http://127.0.0.1:8000 in a browser.

The first start makes the database file `data/careernova.db` and fills it with
questions, jobs and an admin account.

## Accounts

- Admin: `admin@careernova.ai` / `admin123`. Change these before you go live:

  ```bash
  CN_ADMIN_EMAIL=you@example.com CN_ADMIN_PASSWORD=a-long-password python -m uvicorn app.main:app
  ```

- Students make their own account on the sign-up page.

## Database

By default the app uses SQLite, so it runs with no setup. To use PostgreSQL,
set `DATABASE_URL` before you start the server:

```bash
DATABASE_URL="postgresql://user:password@host:5432/careernova" python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The app makes the tables and the seed data on the first start. Free hosted
PostgreSQL is available from Neon, Supabase and Render. Copy the connection
string from the provider and put it in `DATABASE_URL`.

Other settings:

| Variable | Meaning | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string. Empty means SQLite. | empty |
| `CN_DB_PATH` | Where the SQLite file goes | `data/careernova.db` |
| `CN_ADMIN_EMAIL` | Admin login name | `admin@careernova.ai` |
| `CN_ADMIN_PASSWORD` | Admin password | `admin123` |
| `CN_SMTP_HOST` | Mail server for password reset codes. Empty means the code prints in the server window. | empty |
| `CN_SMTP_PORT` | Mail server port. 465 uses SSL, other ports use STARTTLS. | `587` |
| `CN_SMTP_USER` | Mail server login name | empty |
| `CN_SMTP_PASSWORD` | Mail server password, or an app password | empty |
| `CN_SMTP_FROM` | Sender address on the reset email | `CN_SMTP_USER` |

## Forgot password

On the log-in page, press **Forgot password?**. Type your email. The app sends
a 6-digit code. Type the code and a new password on the same form. The code
works for 15 minutes and stops working after 5 wrong tries. A new password also
logs out all old sessions.

The code goes in two ways:

- With `CN_SMTP_HOST` set, the app sends the code by email.
- Without it, the code prints in the server window, for example
  `[CareerNova] Password reset code for you@example.com: 123456`.

The reset form tells you where the code went. If the email fails, it shows
the reason and says that the code is in the server window.

### Send the code to Gmail

Put the mail settings in a file named `.env` in the project folder. Copy
`.env.example` to `.env` and fill it in. The app reads `.env` on start. Restart
the server after you change it. `.env` is not in git.

```
CN_SMTP_HOST=smtp.gmail.com
CN_SMTP_PORT=587
CN_SMTP_USER=you@gmail.com
CN_SMTP_PASSWORD=your-16-letter-app-password
CN_SMTP_FROM=you@gmail.com
```

Gmail does not accept your normal password for this. Make an **app password**:

1. Turn on 2-Step Verification in your Google account.
2. Open https://myaccount.google.com/apppasswords.
3. Type a name such as `CareerNova` and press **Create**.
4. Copy the 16-letter password into `CN_SMTP_PASSWORD`. Spaces are fine.
5. Restart the server.

Port 465 uses SSL. Port 587 uses STARTTLS and falls back to 465 if port 587 is
blocked. If the code does not arrive, check the spam folder and the server
window for the `[CareerNova]` lines.

## Test it

## Test it

Start the server on a free port, then run the smoke test:

```bash
CN_TEST_URL=http://127.0.0.1:8100 python scripts/smoke_test.py
```

It covers sign-up, login, profile, resume, PDF, analysis, interview, aptitude,
jobs, skill gap, dashboard and the admin routes. It prints PASS or FAIL for each
check and exits with 1 if any check fails.

## Phone app

```bash
python -m pip install -r mobile/requirements.txt
CN_API_URL=http://127.0.0.1:8000 python mobile/main.py
```

On a real phone, set `CN_API_URL` to your computer address, for example
`http://192.168.1.5:8000`, and keep both on the same Wi-Fi. The Android
emulator uses `http://10.0.2.2:8000`.

### Build the APK

The APK needs Linux, WSL or Google Colab. Windows alone cannot build it.

1. Move `mobile/buildozer.spec` next to `mobile/main.py`. The file now sits in
   the same folder, so the paths already match.
2. Install Buildozer and its tools on Linux:

   ```bash
   python -m pip install buildozer cython
   sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
       pkg-config zlib1g-dev libncurses-dev libncursesw5-dev cmake libffi-dev libssl-dev
   ```

3. Build and install on a connected phone:

   ```bash
   cd mobile
   buildozer -v android debug deploy run
   ```

The APK lands in `mobile/bin/`.

## Put it online

The app already includes its own web page, so any host that runs Python works.
A free Render account is enough:

1. Make a Render account and pick **New > Web Service**.
2. Connect the GitHub repo `vivek006004/CareerNova`.
3. Set these values:
   - Build command: `pip install -r requirements.txt`
   - Start command: `python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add `DATABASE_URL` from a Postgres provider (Neon or Supabase) and a strong
   `CN_ADMIN_PASSWORD` in the environment settings. Render free disks do not
   keep the SQLite file between restarts, so use Postgres in production.

Render gives you a public link like `https://careernova.onrender.com`.

## Aptitude practice

The question bank has 150 questions. Each question has a level (`easy`,
`medium` or `hard`) and belongs to one set. Each level has 5 sets of 10
questions (50 questions per level), so a student can pick a level and a set.

- Web page: the aptitude page is a step-by-step quiz. Step 1: choose a level.
  Step 2: choose a set. Then press **Start test**. The quiz shows one question
  at a time, with a progress bar, a timer, question number buttons, and
  **Previous** / **Next** buttons. On the last question press **Submit test**.
  The result shows your score, time, weak topics, and a review of each
  answered question with the correct answer.
- Phone app: pick the level and the set, then press **Load questions**.
- Only the answered questions count in the score. The progress log shows the
  level and set, for example `Aptitude test (Hard, set 2): 7/10.`

The question list is in `app/seed_data.py`. On start, the app adds the level
and set columns to an old database and adds new questions to it.

## Notes

- Passwords are stored as PBKDF2-SHA256 hashes with 120000 rounds.
- Login tokens are random strings kept in the `tokens` table.
- Uploaded resumes must be PDF files with selectable text.
- Skill levels are 0 = not learned, 1 = needs improvement, 2 = learned.
