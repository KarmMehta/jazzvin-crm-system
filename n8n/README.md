# n8n Workflow — Lead Automation

This workflow ties together the Django CRM, Clodura enrichment, MSG91
WhatsApp, and SMTP email outreach. **All credentials live in the Django
backend** — n8n acts purely as the orchestrator that decides *when* to call
each CRM endpoint. No third-party API keys ever live in n8n.

## Workflow overview

The importable file `lead-automation.workflow.json` contains two independent
flows that share a workflow:

```
A) Per-lead webhook (event-driven)
   Webhook (lead created)  ── POST {"lead_id": 42}
        ↓
   POST /api/leads/{id}/enrich/                  (Clodura via Django)
        ↓
   IF enrichment_status == "enriched"
        ↓
   POST /api/leads/{id}/outreach/                (WhatsApp + Email in one call)


B) Hourly retry sweeper (schedule-driven)
   Schedule Trigger (every 1 hour)
        ↓
   POST /api/leads/enrich-pending/               (retry pending / failed enrichments)
        ↓
   POST /api/leads/outreach-pending/             (retry pending / failed outreach)
```

Why two flows? The webhook handles **new leads as they arrive**. The schedule
trigger guarantees that **transient failures are retried automatically**
without anyone clicking a button.

## Files

- `lead-automation.workflow.json` — importable workflow.

## Step-by-step setup

1. **Run the Django backend.** Make sure
   `https://<your-host>/api/leads/` is reachable from the n8n instance.
2. **Import the workflow.** In n8n: *Workflows → Import from File →
   `lead-automation.workflow.json`*.
3. **Set environment variables in n8n** (Settings → Environments, or the
   `.env` file of a self-hosted instance):
   | Variable             | Example                              | Notes                                  |
   | -------------------- | ------------------------------------ | -------------------------------------- |
   | `CRM_API_BASE_URL`   | `https://crm.example.com/api`        | Django backend base URL (no trailing /)|
   | `N8N_WEBHOOK_TOKEN`  | long random string                   | Sent as `X-N8N-Token` to the CRM       |
4. **Activate the workflow.** The Webhook node now exposes a public URL.
5. **Trigger a test run.** From your CRM, Postman, or curl:
   ```bash
   curl -X POST https://<n8n-host>/webhook/lead-automation \
     -H "Content-Type: application/json" \
     -d '{"lead_id": 1}'
   ```
6. **Verify in the CRM** that the lead transitions to
   `enrichment_status=enriched`, then `whatsapp_status=sent` and
   `email_status=sent`. Each transition leaves an entry in the lead's
   Activity log.
7. **Optional — enable the hourly retry trigger.** Open the
   *Hourly retry trigger* node and confirm it is enabled in the workflow
   header.

## Webhook payload

```json
{ "lead_id": 123 }
```

The Django API returns the full lead object, which is piped through the IF
node. The downstream nodes use the lead's `id` (from the enrichment
response), so the same workflow works whether the trigger sends `lead_id` or
the full lead.

## Credentials required

Everything is delegated to the Django backend:

- **Clodura** — `CLODURA_API_KEY` in `backend/.env`. n8n does not call
  Clodura directly.
- **MSG91 WhatsApp** — `MSG91_AUTH_KEY`, `MSG91_WHATSAPP_INTEGRATED_NUMBER`,
  `MSG91_WHATSAPP_TEMPLATE_NAME`, `MSG91_WHATSAPP_TEMPLATE_LANG`,
  `MSG91_WHATSAPP_NAMESPACE` (only if your account uses one).
- **SMTP/Gmail** — `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`,
  `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_DEFAULT_FROM`,
  `EMAIL_DEFAULT_SUBJECT`, `EMAIL_DEFAULT_BODY`.

This keeps n8n credential-free for third parties and makes key rotation a
single-system operation in `backend/.env`.

## Alternatives & extensions

- **Replace the webhook with a CSV-import poller** — add an HTTP Request node
  that calls `GET /api/leads/?enrichment_status=pending` and a SplitInBatches
  node to loop. Useful when n8n is the source of truth instead of your CRM.
- **Per-channel control** — replace the *Send Outreach* node with separate
  *Send WhatsApp* (`/leads/{id}/send-whatsapp/`) and *Send Email*
  (`/leads/{id}/send-email/`) nodes if you want to run them in parallel
  branches.
- **Wait between sends** — drop a Wait node before the outreach call to
  respect MSG91 / Gmail rate limits when processing large CSVs.
- **Slack / email notifications** — append a Slack node after the bulk
  outreach call and post `{{ $json.summary }}`.
