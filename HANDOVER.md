# Handover guide — Lead Automation CRM (Phase 1)

A buyer-facing one-pager. For full details see [README.md](README.md).

## What you got

| Layer        | Tech                                       | Folder       |
| ------------ | ------------------------------------------ | ------------ |
| Backend API  | Django 5 + DRF                             | `backend/`   |
| Frontend UI  | React 18 + Vite + Tailwind (mobile-ready)  | `frontend/`  |
| Automation   | n8n importable workflow                    | `n8n/`       |
| Database     | PostgreSQL-ready (SQLite fallback for dev) | `backend/`   |

End-to-end flow:
**LinkedIn CSV → Clodura enrichment → Django CRM → React UI → MSG91 WhatsApp / SMTP Email → Pipeline tracking.**

## Run it locally (≈5 minutes)

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                        # then fill in credentials
python manage.py migrate
python manage.py runserver 0.0.0.0:8000

# 2. Frontend (new terminal)
cd frontend
cp .env.example .env
npm install
npm run dev                                 # http://localhost:5173

# 3. Tests
cd backend && python manage.py test         # expects "OK" on 16 tests
```

## Credentials you need to set in `backend/.env`

| Variable                              | Purpose                                                                    |
| ------------------------------------- | -------------------------------------------------------------------------- |
| `DJANGO_SECRET_KEY`                   | Random long string                                                         |
| `DATABASE_URL`                        | Postgres URL — leave blank for SQLite fallback in dev                      |
| `CLODURA_API_KEY`                     | From the Clodura dashboard                                                 |
| `MSG91_AUTH_KEY`                      | MSG91 → Profile → Auth Key                                                 |
| `MSG91_WHATSAPP_INTEGRATED_NUMBER`    | The registered WhatsApp sender number (digits only)                        |
| `MSG91_WHATSAPP_TEMPLATE_NAME`        | Approved WhatsApp template name                                            |
| `MSG91_WHATSAPP_TEMPLATE_LANG`        | `en`, `en_US`, etc.                                                        |
| `MSG91_WHATSAPP_NAMESPACE`            | Only if your account uses one                                              |
| `EMAIL_HOST_USER`                     | Sender Gmail address                                                       |
| `EMAIL_HOST_PASSWORD`                 | Gmail **App Password** (https://myaccount.google.com/apppasswords)         |
| `EMAIL_DEFAULT_FROM`                  | `Your Name <you@gmail.com>`                                                |
| `EMAIL_DEFAULT_SUBJECT`               | Subject template (supports `{first_name}`, `{company_name}`, etc.)         |
| `EMAIL_DEFAULT_BODY`                  | Body template (`\n` for newlines)                                          |

`backend/.env.example` lists every variable with comments. Nothing is
hardcoded — secrets only live in `.env`, which is gitignored.

## Day-to-day usage

1. **Upload a CSV** at `/upload`. The CSV must contain a `Linkedin URL` column
   (case/spacing-tolerant).
2. **Enrich** — open a lead and click **Enrich**, or click **Enrich all
   pending** on the leads page to bulk-enrich every `pending` / `failed` lead.
3. **Outreach** — on a lead detail page click **Send WhatsApp**, **Send
   Email**, or **Send Outreach** (both in one click). On the leads page,
   click **Send outreach (enriched)** to run WhatsApp + Email for every
   enriched lead with pending/failed outreach.
4. **Pipeline** — change a lead's stage via the dropdown
   (`new → contacted → replied → interested → converted`).
5. **Activity log** — every enrichment, outreach send, and stage change is
   recorded on each lead's detail page.
6. **Mobile** — fully responsive. Tap a phone number to open the native
   dialer (`tel:` link).

## Failure handling

- WhatsApp / Email failures persist as `whatsapp_status=failed` /
  `email_status=failed` with the provider error in `last_error`. Re-clicking
  the same button (or running the bulk endpoint) retries automatically.
- Clodura failures behave the same way — `enrichment_status=failed` is
  retryable via `Enrich all pending`.
- The full Activity log on each lead shows every attempt.

## n8n automation

1. Open n8n → *Workflows → Import from File* → `n8n/lead-automation.workflow.json`.
2. Set environment variables `CRM_API_BASE_URL` (e.g. `http://localhost:8000/api`)
   and `N8N_WEBHOOK_TOKEN` (any random string).
3. Activate the workflow.
4. Trigger per lead:
   ```bash
   curl -X POST http://<n8n-host>/webhook/lead-automation \
     -H "Content-Type: application/json" \
     -d '{"lead_id": 1}'
   ```
   The hourly *Schedule Trigger* automatically retries any pending/failed
   leads. See [n8n/README.md](n8n/README.md) for full details.

## Phase 1 scope

**Included.** Django backend with PostgreSQL-ready config, React mobile
frontend, CSV ingestion, Clodura enrichment, MSG91 WhatsApp, SMTP/Gmail
email, lead lifecycle pipeline, activity tracking, click-to-call, n8n
importable workflow, automated tests.

**Excluded by design** (can be added later): voice agents, AI lead scoring,
drag-and-drop pipeline boards, advanced analytics dashboards, native mobile
app.

## Production deployment notes

- Set `DJANGO_DEBUG=False`, real `DJANGO_SECRET_KEY`, real `DJANGO_ALLOWED_HOSTS` and `DJANGO_CORS_ALLOWED_ORIGINS`.
- Backend: `gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3`.
- Frontend: `npm run build`, deploy `dist/` to any static host (Netlify,
  Vercel, S3, Nginx). Set `VITE_API_BASE_URL` at build time.
- Postgres: any managed provider (Supabase, RDS, Neon) — set `DATABASE_URL`.
- Rotate keys via `.env` — never commit it.

## Support

- Backend code: `backend/leads/` (models, views, serializers, services,
  enrichment).
- Provider adapters: `backend/leads/services/clodura.py`,
  `msg91.py`, `email_outreach.py` — each is a single file under 200 lines.
- Tests: `backend/leads/tests.py` — 16 tests covering CSV, enrichment,
  WhatsApp, email, outreach, retry, and bulk operations.
