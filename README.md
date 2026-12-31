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

### Keep the server running on Windows

When you start the server inside an editor or terminal, it stops when that
window closes. To keep the site open after the window closes:

1. Open PowerShell in the project folder and run:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/setup_autostart.ps1
   ```

   The script puts a **CareerNova** shortcut in your Windows Startup folder and
   starts the server in the background now. From then on the server starts by
   itself every time you log in to Windows, until you shut down or log out.

2. To start it by hand later, double-click `scripts/start_careernova.bat`.

3. To stop it, open Task Manager, find **pythonw.exe**, and press **End task**.

The server writes its log to `data/server.log`.

### Open the site from a phone on the same Wi-Fi

`scripts/start_server.py` reads `CN_HOST` and `CN_PORT` from `.env`. The
file sets `CN_HOST=0.0.0.0` and `CN_PORT=8000`, so the server listens on all
network connections and phones on the same Wi-Fi can open it. Set
`CN_HOST=127.0.0.1` in `.env` to allow only this computer.

1. Find this computer's address on the Wi-Fi, for example `192.168.1.4`. Run
   `ipconfig` and read **IPv4 Address**. The start log also prints it.
2. Allow port 8000 in Windows Firewall once (see below).
3. On the phone, open `http://<this-computer-ip>:8000`, for example
   `http://192.168.1.4:8000`. The phone and the computer must be on the same
   Wi-Fi, and the computer must stay on.

**Allow port 8000 in Windows Firewall (one time):**

- Easy way: open an administrator PowerShell in the project folder and run:

  ```powershell
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/allow_firewall.ps1
  ```

- Or by hand: open **Windows Security > Firewall & network protection >
  Advanced settings > Inbound Rules > New Rule**. Pick **Port**, **TCP**,
  port `8000`, **Allow the connection**, tick **Private**, name it
  `CareerNova 8000`, and press **Finish**. Make sure the Wi-Fi network is set
  to **Private** in Windows settings.

Do not open port 8000 on a public Wi-Fi network. For the internet, put the
app on a host as shown under "Put it online".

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
| `CN_JOB_SYNC_HOURS` | How often live jobs download from the internet | `6` |
| `CN_JOB_SYNC` | Set `off` to stop the automatic job download | on |

## Live jobs

The Job recommendations page gets real jobs from these free job sites. No API
key is needed:

- [Remotive](https://remotive.com/api/remote-jobs) (remote jobs)
- [Arbeitnow](https://www.arbeitnow.com/api/job-board-api) (mostly Europe)
- [Jobicy](https://jobicy.com/api) (remote, with India and worldwide feeds)
- [Remote OK](https://remoteok.com/api) (remote jobs)
- [We Work Remotely](https://weworkremotely.com) (remote RSS feeds)

The server downloads jobs at startup and again every 6 hours. Each job keeps
the skills it asks for, so the match score works on live jobs too.

Students can press **Refresh jobs** on the page to download new jobs at once.
The page shows the last update time and a **View job** button that opens the
full post on the job site. Saved jobs stay in the list even if the job site
removes the post.

The **Region** filter on the jobs page starts at **India & remote open to
India**. Pick **All regions** to see every job. Sample jobs have no direct
link, so their **Apply now** button opens a LinkedIn search for the same role.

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

## Front page and login with Google, Apple and phone

The first page is a landing page for the app. It has an animated background,
a typing text line, moving cards, feature cards, a short "How it works"
section, and then the login card. Press **Start free** or **I have an account**
to move to the login card.

The login card has three more ways to log in, plus email:

- **Phone number**: works now. With Twilio keys the 6-digit code goes by SMS
  only. The code is never shown on the page and never written to the log.
  If the SMS fails, the page shows the reason and asks you to try again.
  Without Twilio keys (local mode), a green box on the login page shows the
  6-digit code, and the code also goes to `data/server.log`. The code works for
  10 minutes and allows 5 tries. A 10-digit number is taken as an Indian
  number (+91).
- **Email**: always works. Use **Log in** or **Register** below the buttons.
  A phone login makes a student account with the email
  `phone-<number>@phone.careernova.ai` and the name `Phone user <last 4 digits>`.
- **Google**: needs keys from Google Cloud Console (free).
- **Apple**: needs a paid Apple Developer account and a Sign in with Apple key.

Set `CN_PUBLIC_URL` to your site address (for example
`https://careernova.onrender.com`, `http://127.0.0.1:8000` on your computer,
or an https tunnel link for a phone). It is used to build the callback links
and the links that bring you back to the site after login.

If `CN_PUBLIC_URL` is empty, the app uses the address in the browser. That
works for phone login on Wi-Fi. Google login on a phone needs more, because
Google does not accept a Wi-Fi address like `http://192.168.1.4:8000` (it
needs https, or `localhost` / `127.0.0.1`).

### Google login on a phone on the same Wi-Fi

1. Start a free https tunnel to port 8000. Pick one:
   - Cloudflare Tunnel: install `cloudflared`, then run
     `cloudflared tunnel --url http://127.0.0.1:8000`. It prints a link like
     `https://random-words.trycloudflare.com`.
   - ngrok: make a free account, install `ngrok`, then run
     `ngrok http 8000`. It gives a link like `https://your-name.ngrok-free.app`.
2. In Google Cloud Console > **Credentials** > your OAuth client, add the
   redirect URI: `https://<tunnel-link>/api/auth/google/callback`. Keep the
   local line `http://127.0.0.1:8000/api/auth/google/callback` too.
3. In `.env` set `CN_PUBLIC_URL=https://<tunnel-link>` and restart the server.
4. On the phone, open that same https tunnel link and press **Continue with
   Google**.

The tunnel link changes each time you start the tunnel (unless you use a paid
fixed domain). When it changes, update `CN_PUBLIC_URL` and the redirect URI.
Without the tunnel, Google login works only on this computer
(`http://127.0.0.1:8000`); email and phone login still work on the phone.

### Set up Google login

1. Open https://console.cloud.google.com and pick or make a project.
2. Open **APIs & Services > OAuth consent screen** and fill the basic fields.
3. Open **Credentials > Create credentials > OAuth client ID > Web application**.
4. Add the redirect URI: `https://your-site/api/auth/google/callback`.
   For this computer add `http://127.0.0.1:8000/api/auth/google/callback`.
   For a phone on Wi-Fi add `https://<tunnel-link>/api/auth/google/callback`
   (see the section above). Google takes only https links, except localhost.
5. Copy the client ID and client secret into `.env`:
   `CN_GOOGLE_CLIENT_ID=...` and `CN_GOOGLE_CLIENT_SECRET=...`.
6. Restart the server.

### Set up Apple login

1. In your Apple Developer account, make a **Services ID** for Sign in with Apple.
2. Add the return URL: `https://your-site/api/auth/apple/callback`.
3. Make a key with **Sign in with Apple** turned on. Download the `.p8` file.
4. Fill in `.env`: `CN_APPLE_CLIENT_ID` (the Services ID), `CN_APPLE_TEAM_ID`,
   `CN_APPLE_KEY_ID` (the key name), and `CN_APPLE_PRIVATE_KEY_PATH` (the `.p8` file).
5. Restart the server.

### Set up SMS for phone login (Twilio)

1. Make a Twilio account and buy a phone number (or use the trial number).
2. Copy the **Account SID** (it starts with `AC`) from the Twilio Console home
   page under **Account Info**. An API key SID (starts with `SK`) is not the
   account SID and cannot replace it.
3. Fill in `.env`: `CN_TWILIO_ACCOUNT_SID`, `CN_TWILIO_FROM`, and one login:
   either `CN_TWILIO_AUTH_TOKEN`, or `CN_TWILIO_API_KEY_SID` (starts with `SK`)
   and `CN_TWILIO_API_KEY_SECRET`.
4. Restart the server. Without these keys (local mode), the code shows on the
   login page. With these keys, the code goes by SMS only and never shows on
   the page, even if the SMS fails.

If Twilio is set up but the SMS does not arrive, the login page shows the
reason Twilio gave, for example an unverified trial number. In a trial
account, add the phone number under **Phone Numbers > Verified Caller IDs**
first, or upgrade the account.

Google and Apple login is not in the phone app (Kivy) yet. It works on the web
page only.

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
