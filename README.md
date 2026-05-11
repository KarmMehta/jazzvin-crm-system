# Lead Automation CRM — Phase 1

A production-ready MVP that ingests LinkedIn URLs from a CSV, enriches them
via Clodura, stores them in a Django/PostgreSQL CRM, and drives outreach via
MSG91 WhatsApp and SMTP email — all orchestrated by an n8n workflow.

## Stack

| Layer        | Tech                                  |
| ------------ | ------------------------------------- |
| Frontend     | React 18 + Vite + Tailwind CSS        |
| Backend      | Django 5 + Django REST Framework      |
| Database     | PostgreSQL (SQLite fallback for dev)  |
| Enrichment   | Clodura Search People API             |
| Outreach     | MSG91 WhatsApp + SMTP/Gmail           |
| Automation   | n8n                                   |

## Repository layout

```
.
├── backend/          Django project (config/) + leads app
│   ├── config/       settings, urls, wsgi, asgi
│   ├── leads/
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── enrichment.py
│   │   ├── services/    clodura.py, msg91.py, email_outreach.py
│   │   └── management/commands/import_csv.py
│   ├── requirements.txt
│   └── .env.example
├── frontend/         React + Vite + Tailwind
│   ├── src/
│   │   ├── api/client.js
│   │   ├── components/  Nav.jsx, StatusBadge.jsx
│   │   └── pages/       UploadPage, LeadsPage, LeadDetailPage
│   ├── package.json
│   └── .env.example
├── n8n/              Workflow JSON + setup guide
│   ├── lead-automation.workflow.json
│   └── README.md
├── sample.csv        Example CSV with a 'Linkedin URL' column
└── README.md         (this file)
```

---

## Quick start (5 minutes)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env       # then edit with your CLODURA_API_KEY, MSG91, SMTP creds
python manage.py migrate
python manage.py runserver 0.0.0.0:8000     # API at http://localhost:8000/api/

# Frontend (new terminal)
cd frontend
cp .env.example .env       # VITE_API_BASE_URL=http://localhost:8000/api
npm install
npm run dev                # UI at http://localhost:5173

# Optional one-shot pipeline test
curl -X POST http://localhost:8000/api/leads/upload-csv/ -F "file=@../sample.csv"
curl -X POST http://localhost:8000/api/leads/enrich-pending/
curl -X POST http://localhost:8000/api/leads/outreach-pending/
```

No Postgres install? Leave `DATABASE_URL` blank in `.env` and the backend
falls back to SQLite. See [HANDOVER.md](HANDOVER.md) for the buyer-facing
delivery checklist.

---

## 1. Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL 14+ (optional for local dev — SQLite works out of the box)
- n8n (self-hosted or cloud, optional for Phase 1)

## 2. Backend setup (Django)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env — at minimum set DJANGO_SECRET_KEY, optionally DATABASE_URL,
# CLODURA_API_KEY, MSG91_AUTH_KEY, EMAIL_HOST_USER / EMAIL_HOST_PASSWORD.

python manage.py migrate
python manage.py createsuperuser   # optional, for Django admin
python manage.py runserver 0.0.0.0:8000
```

The API now lives at `http://localhost:8000/api/`.
Health check: `GET /api/health/`.

### Import the sample CSV from the CLI

```bash
python manage.py import_csv ../sample.csv
```

### Running tests

```bash
python manage.py test
```

## 3. Frontend setup (React)

```bash
cd frontend
cp .env.example .env
# VITE_API_BASE_URL should point at your Django backend, e.g.
# VITE_API_BASE_URL=http://localhost:8000/api
npm install
npm run dev
```

The app opens at `http://localhost:5173`.

## 4. PostgreSQL (production)

Set `DATABASE_URL` in `backend/.env`:

```
DATABASE_URL=postgres://crm_user:crm_pass@db.example.com:5432/crm_db
```

Django automatically switches to Postgres when `DATABASE_URL` is set.

```bash
createdb crm_db
python manage.py migrate
```

## 5. Third-party credentials

All credentials live in `backend/.env`. Nothing is hardcoded.

### Clodura

- `CLODURA_API_KEY` — your API key
- `CLODURA_BASE_URL` — default `https://clodura.dev`
- `CLODURA_SEARCH_PEOPLE_PATH` — default `/api/v1/search/people`
- `CLODURA_TIMEOUT_SECONDS` — default `20`
- Reference: <https://kb.clodura.ai/api/search_people/search-people/>

The integration calls `POST /api/v1/search/people` with the `x-api-key` header
and a JSON body of:

```json
{ "linkedinUrl": "<lead.linkedin_url>", "page": 1, "perPage": 1 }
```

`page` and `perPage` are required by the API — omitting them returns HTTP 422.
The adapter (`leads/services/clodura.py`) defensively unwraps the `people[0]`
record and maps Clodura's field names (`fullName`, `position`,
`personLocation`, `email.emailId`, `phoneNumbers[].raw_number`,
`organization.name`) onto our internal Lead schema. Every request and response
is logged at INFO level (status + body preview) for debugging. Failed
enrichments can be retried via `POST /api/leads/enrich-pending/`, which
re-processes both `pending` and `failed` leads.

### MSG91 WhatsApp

- `MSG91_AUTH_KEY` — your auth key (MSG91 dashboard → Profile → Auth Key)
- `MSG91_WHATSAPP_INTEGRATED_NUMBER` — the registered WhatsApp number (digits only)
- `MSG91_WHATSAPP_TEMPLATE_NAME` — **approved** template name
- `MSG91_WHATSAPP_TEMPLATE_LANG` — template language code (e.g. `en`, `en_US`)
- `MSG91_WHATSAPP_NAMESPACE` — template namespace (only required if your account uses one; leave blank otherwise)

The CRM sends one variable into the template: `{{1}} = first_name` (falls
back to `full_name` then `there`). If your approved template uses a different
number of variables, edit
[`backend/leads/views.py`](backend/leads/views.py) →
`_send_whatsapp_for_lead` and pass the values you need:

```python
template_variables=[lead.first_name, lead.company_name, lead.job_title]
```

If MSG91 sends fail, the error returned by the API is stored on the lead's
`last_error` and as an `whatsapp_failed` activity log entry — re-running the
endpoint (or the bulk `/outreach-pending/`) will retry the send.

### Email (SMTP/Gmail)

- `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`
- `EMAIL_HOST_USER` — sender email
- `EMAIL_HOST_PASSWORD` — Gmail **App Password** (not your account password —
  generate one at <https://myaccount.google.com/apppasswords>)
- `EMAIL_DEFAULT_FROM` — RFC-5322 from address, e.g. `Your Name <you@gmail.com>`
- `EMAIL_DEFAULT_SUBJECT`, `EMAIL_DEFAULT_BODY` — message templates. Both
  support these placeholders (rendered per-lead):
  - `{first_name}`, `{last_name}`, `{full_name}`
  - `{company_name}`, `{job_title}`

  In `.env` you can use `\n` for newlines, e.g.
  `EMAIL_DEFAULT_BODY=Hi {first_name},\n\nNice to meet you.\n\n— Karm`

Failed sends are persisted as `email_status=failed` with the SMTP error in
`last_error`. The same lead is automatically retried by
`/api/leads/outreach-pending/` (and the n8n hourly schedule trigger).

## 6. API reference

All endpoints are JSON except where noted.

| Method | Path                                    | Purpose                                    |
| ------ | --------------------------------------- | ------------------------------------------ |
| GET    | `/api/health/`                          | Health check                               |
| POST   | `/api/leads/upload-csv/`                | Multipart CSV upload (`file` field)        |
| GET    | `/api/leads/`                           | List leads (filters: `pipeline_stage`, `enrichment_status`, `search`) |
| GET    | `/api/leads/{id}/`                      | Lead detail + activity log                 |
| PATCH  | `/api/leads/{id}/stage/`                | Body: `{"pipeline_stage": "contacted"}`    |
| POST   | `/api/leads/{id}/enrich/`               | Trigger Clodura enrichment for a lead      |
| POST   | `/api/leads/enrich-pending/`            | Enrich every pending / failed lead         |
| POST   | `/api/leads/{id}/send-whatsapp/`        | Send the configured MSG91 template         |
| POST   | `/api/leads/{id}/send-email/`           | Send outreach email (optional `subject`, `body` in body) |
| POST   | `/api/leads/{id}/outreach/`             | Send WhatsApp **and** Email for one lead   |
| POST   | `/api/leads/outreach-pending/`          | Bulk-send WhatsApp + Email to every enriched lead with pending or failed outreach |
| GET    | `/api/leads/{id}/activities/`           | Per-lead activity log                      |
| GET    | `/api/activities/`                      | Global activity log (filter: `?lead=<id>`) |

### Example — upload CSV with curl

```bash
curl -X POST http://localhost:8000/api/leads/upload-csv/ \
  -F "file=@sample.csv"
```

### Example — full pipeline with curl

```bash
# 1. Import the sample CSV (creates leads in 'pending' state)
curl -X POST http://localhost:8000/api/leads/upload-csv/ -F "file=@sample.csv"

# 2. Enrich every pending / failed lead via Clodura
curl -X POST http://localhost:8000/api/leads/enrich-pending/

# 3. Send WhatsApp + Email to every enriched lead with pending / failed outreach
curl -X POST http://localhost:8000/api/leads/outreach-pending/

# Per-lead alternatives:
curl -X POST http://localhost:8000/api/leads/1/enrich/
curl -X POST http://localhost:8000/api/leads/1/outreach/        # both channels
curl -X POST http://localhost:8000/api/leads/1/send-whatsapp/   # WhatsApp only
curl -X POST http://localhost:8000/api/leads/1/send-email/      # Email only
```

## 7. n8n workflow

See [`n8n/README.md`](n8n/README.md). Import `n8n/lead-automation.workflow.json`
and set `CRM_API_BASE_URL` + `N8N_WEBHOOK_TOKEN` in the n8n environment.

## 8. Pipeline stages

`new` → `contacted` → `replied` → `interested` → `converted`

Successful WhatsApp or email sends auto-advance `new` → `contacted`. All
other transitions are manual via the stage dropdown or the
`PATCH /leads/{id}/stage/` endpoint.

## 9. Deployment notes

### Backend

- Set `DJANGO_DEBUG=False` and a real `DJANGO_SECRET_KEY`.
- Add your domain to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CORS_ALLOWED_ORIGINS`.
- Run with Gunicorn behind Nginx / Caddy:
  ```
  gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3
  ```
- Run `python manage.py collectstatic` if you serve static files directly.
- Rotate Clodura / MSG91 keys via the environment only — never commit `.env`.

### Frontend

```
npm run build    # outputs to dist/
```

Deploy `dist/` to any static host (Netlify, Vercel, S3+CloudFront, Nginx).
Set `VITE_API_BASE_URL` to your production backend URL at build time.

### Database

- Managed Postgres (Supabase, RDS, Neon, etc.) works out of the box via
  `DATABASE_URL`.
- Backups: standard `pg_dump` or provider snapshots.

## 10. What Phase 1 intentionally excludes

- Voice agents / auto-calling
- Advanced analytics dashboards
- Advanced UI/UX (drag-and-drop pipeline boards, etc.)
- React Native app
- AI lead scoring

The codebase is structured so these can be added later:

- `leads/services/` is a natural place for new providers (e.g. `voice.py`).
- Additional model fields (e.g. `score`) can be added via a migration without
  touching the API contract.
- The frontend API client and routing are already split by resource.

## 11. Testing checklist (delivery acceptance)

Run these in order to validate the full Phase 1 flow end-to-end.

1. **Tests** — `cd backend && python manage.py test` returns `OK`.
2. **CSV upload** — `POST /api/leads/upload-csv/` with `sample.csv` returns
   `created > 0`; the **Leads** page lists every imported row.
3. **Enrichment (single)** — open a lead, click **Enrich** → name, title,
   company, phone, location populate; the Activity log shows
   `enrichment_started` then `enrichment_success`.
4. **Enrichment (bulk)** — on the Leads page, click **Enrich all pending** →
   the banner reports `processed`, `enriched`, `failed`, `not_found` counts.
5. **WhatsApp** — on a lead detail page with a phone, click **Send WhatsApp**
   → status badge flips to `sent`; the recipient receives the template.
6. **Email** — on a lead with an email, click **Send Email** → status badge
   flips to `sent`; the recipient inbox shows the message.
7. **Combined outreach (single)** — click **Send Outreach** → both WhatsApp
   and Email run; the activity log shows two send entries.
8. **Combined outreach (bulk)** — on the Leads page, click
   **Send outreach (enriched)** → banner reports per-channel sent/failed/skipped.
9. **Failure path** — wipe `MSG91_AUTH_KEY` in `.env`, restart, click **Send
   WhatsApp** → status flips to `failed`, `last_error` shows the config
   message, the `whatsapp_failed` activity is logged. Restoring the key and
   clicking again retries successfully.
10. **Pipeline stage** — change a stage in the dropdown → activity log
    records `stage_changed`.
11. **Mobile** — tap a phone number → the native dialer opens (`tel:` link).
12. **n8n** — import `n8n/lead-automation.workflow.json`, set
    `CRM_API_BASE_URL`, POST `{"lead_id": 1}` to the webhook URL, and
    confirm the lead transitions in the CRM UI.
