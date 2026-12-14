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

## Notes

- Passwords are stored as PBKDF2-SHA256 hashes with 120000 rounds.
- Login tokens are random strings kept in the `tokens` table.
- Uploaded resumes must be PDF files with selectable text.
- Skill levels are 0 = not learned, 1 = needs improvement, 2 = learned.
