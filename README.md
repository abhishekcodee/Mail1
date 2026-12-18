# Sendwise: Bulk Email Automation

Upload a list of email addresses (Excel or CSV), write one email, and send it **individually** to
every recipient. Each person gets their own message with only their address in `To:`. The app never
uses CC or BCC. Every email's status is tracked.

| Part | Technology |
|---|---|
| Frontend | React 19 + Vite + Tailwind CSS 4 (Tiptap rich-text editor, Recharts) |
| Backend | Python 3.12 · Flask REST API · SQLAlchemy 2 · Alembic migrations · JWT auth |
| Database | PostgreSQL (Neon or Supabase) in production · SQLite for local development |
| Email | Gmail SMTP with an App Password (any SMTP server works) |
| Hosting | Vercel (frontend) · Render (backend) |

> **Use responsibly.** Send only to people who agreed to receive email from you. Gmail allows
> about **500 messages per 24 h** on personal accounts (about 2,000 on Google Workspace). The app
> enforces a configurable daily limit (default 450) and pauses automatically when the limit is reached.

---

## Features

- **Dashboard** with totals (campaigns, recipients, sent, failed, pending, active), a 14-day delivery
  chart, a 24-hour quota meter, live campaign progress, recent activity and campaign history.
- **Campaigns** can be created, edited, deleted, duplicated, started, scheduled, paused, resumed,
  stopped, and failed emails can be retried. Statuses are Draft, Scheduled, Running, Paused,
  Completed, Failed and Cancelled.
- **Recipient import** from `.xlsx`, `.xls` and `.csv`. The email column is detected automatically,
  and you can change it. Addresses are validated, case-insensitive duplicates are removed, and invalid
  rows are reported. You can preview the list and remove individual addresses before importing.
  You can also paste addresses, and export the list to Excel or CSV.
- **Composer**: sender name and email, reply-to, subject, rich-text body, a live preview for desktop
  and mobile (rendered in a sandboxed iframe), and test emails. The HTML is sanitised on the server.
- **Sending engine** (see [Architecture](#sending-engine-architecture)):
  - one SMTP message per recipient
  - configurable delay between emails
  - limited retries with exponential back-off for temporary errors (network problems, SMTP 4xx)
  - no retries for permanent errors (SMTP 5xx or a rejected mailbox)
  - protection against sending the same email twice
  - recovery after a crash or restart
  - a daily limit
- **Logs**: Campaign ID, recipient, subject, date, time, status, retry count and error, with search,
  filters (campaign, status, date range), pagination, and export to Excel or CSV.
- **SMTP settings**: test the connection, send a test email, and use Gmail defaults. The password is
  **encrypted at rest** (Fernet) and never returned to the browser or logged.
- **Security**:
  - admin login with scrypt password hashing and JWT bearer tokens
  - every API route is protected
  - per-IP rate limiting (stricter on login)
  - CORS limited to your frontend URL
  - upload checks (extension, file signature, size and row limits; files are never written to disk)
  - CSV/Excel formula-injection protection in exports
  - security headers
  - production refuses to start with weak secrets
  - CSRF does not apply: the app uses no cookies, and the token is sent in the `Authorization` header.

## Project structure

```
backend/
  app/
    config/        environment-based configuration
    database/      SQLAlchemy + Alembic setup
    models/        users, smtp_settings, campaigns, campaign_settings, recipients, email_logs, campaign_jobs
    routes/        HTTP layer (blueprints)
    controllers/   business logic
    services/      SMTP delivery, file import, CSV/Excel export
    workers/       sending engine and background runner
    utils/         auth, validation/sanitising, encryption, errors
  migrations/      Alembic migrations (0001_initial)
  tests/           pytest suite (runs against SQLite and PostgreSQL, with a real local SMTP server)
  wsgi.py          production entry (gunicorn)
  run.py           local development server
frontend/
  src/{components,pages,layouts,services,hooks,assets,styles}
  vercel.json      SPA routing + headers
render.yaml        Render blueprint
.github/workflows  CI (tests on SQLite + Postgres, lint, build) and the optional keep-alive cron
```

---

## Run locally on Windows 10

Prerequisites: [Python 3.12+](https://www.python.org/downloads/) (tick "Add to PATH"),
[Node.js 22+](https://nodejs.org/) and Git.

**1. Backend** (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy .env.example .env              # then edit .env: set ADMIN_EMAIL / ADMIN_PASSWORD
flask --app app:create_app db upgrade
python run.py                       # http://127.0.0.1:5000  (SQLite, background sender included)
```

**2. Frontend** (second terminal):

```powershell
cd frontend
npm install
npm run dev                         # http://localhost:5173  (/api is proxied to the backend)
```

Open <http://localhost:5173> and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `backend/.env`.
To add or reset an admin later, run `flask --app app:create_app create-admin`.

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`.

## Gmail SMTP setup

1. Turn on **2-Step Verification** for your Google account.
2. Open <https://myaccount.google.com/apppasswords>, create an app password named "Sendwise", and copy
   the 16 characters.
3. In the app, open **SMTP Settings** and click **Use Gmail defaults** (`smtp.gmail.com`, port `587`,
   STARTTLS). Then enter:
   - Username: your full Gmail address
   - App password: the 16-character password
   - Sender email: the same address (or a verified alias)
4. Click **Save settings**, then **Test connection**, then send a test email to yourself.
5. Start with a **small list of your own addresses** before sending a real campaign.

---

## Live deployment

| Part | URL / service |
|---|---|
| App (Vercel) | <https://mail1-frontend.vercel.app> |
| App (Render static site, same backend) | <https://sendwise-tj31.onrender.com> |
| Backend API (Render `sendwise-api`) | <https://sendwise-api.onrender.com> · health: `/api/health` |
| Database | Neon PostgreSQL (`neon-bistre-basket`, pooled connection in Render's `DATABASE_URL`) |

The Vercel site forwards `/api/*` to the Render backend (see `frontend/vercel.json`), so it works
without `VITE_API_URL`. The backend allows the Vercel origin through `CORS_EXTRA_ORIGINS`.
Credentials live only in Render's environment settings, never in this repository.

---

## Deploy (free tiers)

### 1. Supabase (PostgreSQL)
1. Create a project at <https://supabase.com> and choose a strong database password.
2. Go to **Connect → Session pooler** (IPv4, works from Render) and copy the URI:
   `postgresql://postgres.<ref>:<PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres`
3. You don't need to create any tables. The backend runs `flask db upgrade` on every deploy.

### 2. Render (backend)
1. Go to **New → Blueprint** in <https://dashboard.render.com> and select this GitHub repository.
   `render.yaml` creates the `sendwise-api` web service on the free plan.
2. Fill in the prompted variables:
   - `DATABASE_URL`: the Supabase URI from step 1
   - `FRONTEND_URL`: your Vercel URL (you can update it after step 3)
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD`

   `SECRET_KEY`, `JWT_SECRET_KEY` and `CRON_SECRET` are generated automatically. Optionally set
   `SMTP_USERNAME` / `SMTP_PASSWORD` here, or save them later in the app.
3. Once the service is live, open `https://<service>.onrender.com/api/health`. It should return
   `"status":"ok"`.

### 3. Vercel (frontend)
1. Go to **Add New → Project** in <https://vercel.com>, import the repository, and set
   **Root Directory** to `frontend`. Vercel detects Vite and uses `vercel.json` for SPA routing.
2. Add the environment variable `VITE_API_URL=https://<service>.onrender.com`, then deploy.
3. Copy the production URL (for example `https://sendwise.vercel.app`) into Render's `FRONTEND_URL`.
   For preview deployments, add them to `CORS_EXTRA_ORIGINS`.

### 4. Keep campaigns running on the free plan (recommended)
In GitHub, go to **Settings → Secrets and variables → Actions** and add:
- the variable `BACKEND_URL` = `https://<service>.onrender.com`
- the secret `CRON_SECRET` = the value Render generated

The `keep-alive.yml` workflow then calls `/api/cron/tick` every 10 minutes.

### Environment variables

| Where | Variable | Purpose |
|---|---|---|
| Vercel | `VITE_API_URL` | Backend base URL |
| Render | `DATABASE_URL` | Supabase Postgres connection string |
| Render | `SECRET_KEY`, `JWT_SECRET_KEY` | Random values of at least 32 characters (generated by the blueprint) |
| Render | `ENCRYPTION_KEY` | Optional Fernet key for the SMTP password (derived from `SECRET_KEY` if unset) |
| Render | `FRONTEND_URL`, `CORS_EXTRA_ORIGINS` | Allowed browser origins |
| Render | `ADMIN_EMAIL`, `ADMIN_PASSWORD` | First admin, created at startup if missing |
| Render | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Optional default SMTP account (the SMTP Settings page overrides these) |
| Render | `CRON_SECRET` | Protects `/api/cron/tick` |
| Render | `DEFAULT_DAILY_LIMIT`, `DEFAULT_SEND_DELAY_SECONDS`, `DEFAULT_MAX_RETRIES` | Sending defaults |

---

## Sending engine architecture

Render's free plan has **no free background-worker service**, and free web services **sleep after
about 15 minutes** without HTTP traffic. The engine is designed for that environment:

- **All state is in PostgreSQL.** Each campaign has a status. Each recipient has its own status
  (`pending → sending → sent/failed`). A `campaign_jobs` row holds a time-limited **lease**. No
  in-memory queue is used.
- A daemon thread inside the single gunicorn worker polls the database, claims a job with an atomic
  conditional `UPDATE` (the lease), and sends one email at a time. A pause or stop takes effect
  before the next email, including during the delay between emails.
- Before each SMTP call, the recipient is committed as `sending`. After the call it is committed as
  `sent`. **An email is therefore never sent twice:** if the process dies mid-send, that recipient is
  marked *"delivery unknown"* (failed) and is not re-sent. You can still re-queue it with **Retry failed**.
- **Recovery:** when a process dies (deploy, crash or spin-down), its lease expires after about 90 s.
  The next running process picks the campaign up where it stopped. This was tested by killing the
  server with `SIGKILL` mid-campaign: all 8 emails were delivered exactly once.
- **Free-tier sleep:** while you have the dashboard open, its polling keeps the service awake. For
  unattended sending (and scheduled campaigns), enable the keep-alive workflow above. Both GitHub
  Actions and the Render free plan are free, and one always-on free service fits within Render's 750
  free instance-hours per month. GitHub's cron can run a few minutes late.
- **Fully reliable alternative (paid):** Render **Starter ($7/month)** does not sleep. You can also
  run a dedicated worker with `flask --app app:create_app run-worker` (Render background workers are
  paid).

## Testing report (local)

| # | Test | How it was verified | Result |
|---|---|---|---|
| 1 | Admin login | pytest + browser (wrong password rejected, redirect to the requested page) | ✅ |
| 2 | Excel upload (.xlsx, .xls) | pytest + browser upload of an .xlsx file | ✅ |
| 3 | CSV upload (comma/semicolon, with/without header) | pytest | ✅ |
| 4 | Email validation | pytest + browser (invalid rows listed) | ✅ |
| 5 | Duplicate removal (case-insensitive, within the file and against the campaign) | pytest + browser | ✅ |
| 6 | Campaign create/edit/delete/duplicate | pytest + browser | ✅ |
| 7 | SMTP connection test (good and bad credentials) | pytest + browser against a real local SMTP server | ✅ |
| 8 | Test email | pytest + browser | ✅ |
| 9 | Individual sending (one RCPT per message, `To` = that recipient only, no Cc/Bcc, identical content) | checked in the raw SMTP envelopes | ✅ |
| 10 | Pause/resume (no sends while paused, including mid-delay) | pytest + browser | ✅ |
| 11 | Stop campaign | pytest + browser | ✅ |
| 12 | Failed email handling (550 → failed, logged) | pytest + browser | ✅ |
| 13 | Retry mechanism (451 → retried → sent; retry limit; "Retry failed") | pytest | ✅ |
| 14 | Persistence and recovery (SIGKILL mid-campaign → resumed, no duplicates) | manual test | ✅ |
| 15 | Campaign history and logs (search, filter, pagination, CSV/XLSX export) | pytest + browser | ✅ |
| – | Daily limit, scheduling, auth failure handling, lease exclusivity, per-user isolation, rate limit, CORS | pytest | ✅ |
| – | Production config (gunicorn + migrations on PostgreSQL, CORS lock-down, weak-secret refusal) | manual test | ✅ |

The automated suite has 35 tests and passes on both SQLite and PostgreSQL 16. Real Gmail delivery
and the live Vercel/Render/Supabase deployment have to be checked after you deploy with your own
credentials.
