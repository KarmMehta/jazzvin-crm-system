"""Smoke tests for the leads app."""
from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .models import ActivityLog, EnrichmentStatus, Lead, OutreachStatus, PipelineStage
from .services.clodura import normalize_clodura_person
from .services.email_outreach import EmailOutreachError, EmailResult
from .services.msg91 import MSG91Error, MSG91NotConfigured, WhatsAppResult


class CSVUploadTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_upload_creates_leads_and_skips_duplicates(self):
        csv_bytes = b"Linkedin URL\nhttps://linkedin.com/in/a\nhttps://linkedin.com/in/b\nhttps://linkedin.com/in/a\n"
        file = BytesIO(csv_bytes)
        file.name = "sample.csv"
        resp = self.client.post(
            "/api/leads/upload-csv/", {"file": file}, format="multipart"
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.assertEqual(resp.json()["created"], 2)
        self.assertEqual(Lead.objects.count(), 2)

    def test_upload_accepts_alternative_header_casings(self):
        # Matches the real sample.csv header exactly, plus a couple of variants.
        for header in (b"Linkedin URL", b"linkedin_url", b"LinkedIn URL", b"linkedinurl"):
            Lead.objects.all().delete()
            file = BytesIO(header + b"\nhttps://linkedin.com/in/a\n")
            file.name = "sample.csv"
            resp = self.client.post(
                "/api/leads/upload-csv/", {"file": file}, format="multipart"
            )
            self.assertEqual(resp.status_code, 201, f"header={header!r}: {resp.content}")
            self.assertEqual(Lead.objects.count(), 1)

    def test_upload_rejects_missing_column(self):
        file = BytesIO(b"wrong_column\nhttps://linkedin.com/in/a\n")
        file.name = "sample.csv"
        resp = self.client.post(
            "/api/leads/upload-csv/", {"file": file}, format="multipart"
        )
        self.assertEqual(resp.status_code, 400)


class PipelineStageTests(TestCase):
    def test_stage_update_creates_activity(self):
        lead = Lead.objects.create(linkedin_url="https://linkedin.com/in/x")
        client = APIClient()
        resp = client.patch(
            f"/api/leads/{lead.id}/stage/",
            {"pipeline_stage": PipelineStage.INTERESTED},
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        lead.refresh_from_db()
        self.assertEqual(lead.pipeline_stage, PipelineStage.INTERESTED)
        self.assertTrue(lead.activities.filter(action="stage_changed").exists())


class CloduraAdapterTests(TestCase):
    def test_normalize_unwraps_data_and_maps_fields(self):
        payload = {
            "data": {
                "full_name": "Jane Doe",
                "title": "VP Eng",
                "company": {"name": "Acme"},
                "location": {"city": "Bangalore", "country": "India"},
                "emails": [{"email": "jane@acme.com"}],
                "phones": ["+91-9000000000"],
            }
        }
        person = normalize_clodura_person(payload)
        self.assertEqual(person.full_name, "Jane Doe")
        self.assertEqual(person.first_name, "Jane")
        self.assertEqual(person.last_name, "Doe")
        self.assertEqual(person.job_title, "VP Eng")
        self.assertEqual(person.company_name, "Acme")
        self.assertEqual(person.email, "jane@acme.com")
        self.assertIn("9000000000", person.phone)
        self.assertTrue(person.location)

    def test_normalize_real_clodura_v1_search_people_shape(self):
        """Mirrors the live response from POST /api/v1/search/people."""
        payload = {
            "pagination": {"page": 1, "perPage": 1, "totalEntries": 1, "totalPages": 1},
            "people": [
                {
                    "personId": "2415575604955971584",
                    "firstName": "Satya",
                    "lastName": "Nadella",
                    "fullName": "Satya Nadella",
                    "position": "Chairman and CEO",
                    "personLocation": {
                        "city": "Redmond",
                        "state": "Washington",
                        "country": "United States",
                    },
                    "linkedinUrl": "https://linkedin.com/in/satyanadella",
                    "email": {"emailId": "satya@microsoft.com", "emailStatus": "valid"},
                    "phoneNumbers": [
                        {"raw_number": "+14255551234", "type": "mobile", "source": "clodura"}
                    ],
                    "organization": {
                        "id": "3383535297022133225",
                        "name": "Microsoft",
                        "website": "microsoft.com",
                    },
                }
            ],
        }
        person = normalize_clodura_person(payload)
        self.assertEqual(person.full_name, "Satya Nadella")
        self.assertEqual(person.first_name, "Satya")
        self.assertEqual(person.last_name, "Nadella")
        self.assertEqual(person.job_title, "Chairman and CEO")
        self.assertEqual(person.company_name, "Microsoft")
        self.assertEqual(person.email, "satya@microsoft.com")
        self.assertEqual(person.phone, "+14255551234")
        self.assertIn("Redmond", person.location)
        self.assertIn("United States", person.location)

    def test_normalize_handles_null_email_dict(self):
        """Email dict with all-null fields should yield empty email, not crash."""
        payload = {
            "people": [
                {
                    "fullName": "No Email",
                    "position": "Engineer",
                    "email": {"emailId": None, "emailStatus": None},
                    "phoneNumbers": None,
                    "organization": {"name": "Co"},
                }
            ]
        }
        person = normalize_clodura_person(payload)
        self.assertEqual(person.full_name, "No Email")
        self.assertEqual(person.email, "")
        self.assertEqual(person.phone, "")
        self.assertEqual(person.company_name, "Co")


def _make_enriched_lead(**overrides) -> Lead:
    defaults = dict(
        linkedin_url="https://linkedin.com/in/test",
        full_name="Test Lead",
        first_name="Test",
        last_name="Lead",
        company_name="Acme",
        email="test@example.com",
        phone="+15551234567",
        enrichment_status=EnrichmentStatus.ENRICHED,
    )
    defaults.update(overrides)
    return Lead.objects.create(**defaults)


@override_settings(
    EMAIL_HOST_USER="from@example.com",
    EMAIL_HOST_PASSWORD="pw",
    DEFAULT_FROM_EMAIL="from@example.com",
)
class OutreachEndpointTests(TestCase):
    """Cover send-whatsapp / send-email / outreach / outreach-pending."""

    def setUp(self):
        self.client = APIClient()

    @patch("leads.views.send_whatsapp_template")
    def test_send_whatsapp_success_logs_activity_and_advances_stage(self, mock_send):
        mock_send.return_value = WhatsAppResult(ok=True, provider_message_id="abc-1")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/send-whatsapp/")

        self.assertEqual(resp.status_code, 200, resp.content)
        lead.refresh_from_db()
        self.assertEqual(lead.whatsapp_status, OutreachStatus.SENT)
        self.assertEqual(lead.pipeline_stage, PipelineStage.CONTACTED)
        self.assertTrue(lead.activities.filter(action=ActivityLog.Action.WHATSAPP_SENT).exists())

    @patch("leads.views.send_whatsapp_template")
    def test_send_whatsapp_failure_persists_error_and_is_retryable(self, mock_send):
        # First call: provider error.
        mock_send.side_effect = MSG91Error("MSG91 HTTP 401: bad authkey")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/send-whatsapp/")

        self.assertEqual(resp.status_code, 502)
        lead.refresh_from_db()
        self.assertEqual(lead.whatsapp_status, OutreachStatus.FAILED)
        self.assertIn("MSG91", lead.last_error)
        self.assertTrue(lead.activities.filter(action=ActivityLog.Action.WHATSAPP_FAILED).exists())

        # Retry: provider now succeeds — failed lead should flip to sent.
        mock_send.side_effect = None
        mock_send.return_value = WhatsAppResult(ok=True, provider_message_id="abc-2")

        resp2 = self.client.post(f"/api/leads/{lead.id}/send-whatsapp/")

        self.assertEqual(resp2.status_code, 200)
        lead.refresh_from_db()
        self.assertEqual(lead.whatsapp_status, OutreachStatus.SENT)
        self.assertEqual(lead.last_error, "")

    @patch("leads.views.send_whatsapp_template")
    def test_send_whatsapp_not_configured_returns_503(self, mock_send):
        mock_send.side_effect = MSG91NotConfigured("MSG91_AUTH_KEY is not configured.")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/send-whatsapp/")

        self.assertEqual(resp.status_code, 503)
        self.assertIn("MSG91_AUTH_KEY", resp.json()["detail"])

    @patch("leads.views.send_outreach_email")
    def test_send_email_success_logs_activity(self, mock_send):
        mock_send.return_value = EmailResult(ok=True, detail="Sent to test@example.com")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/send-email/")

        self.assertEqual(resp.status_code, 200, resp.content)
        lead.refresh_from_db()
        self.assertEqual(lead.email_status, OutreachStatus.SENT)
        self.assertTrue(lead.activities.filter(action=ActivityLog.Action.EMAIL_SENT).exists())

    @patch("leads.views.send_outreach_email")
    def test_send_email_smtp_failure_returns_502_and_persists_error(self, mock_send):
        mock_send.side_effect = EmailOutreachError("SMTP send failed: bad credentials")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/send-email/")

        self.assertEqual(resp.status_code, 502)
        lead.refresh_from_db()
        self.assertEqual(lead.email_status, OutreachStatus.FAILED)
        self.assertIn("SMTP", lead.last_error)

    @patch("leads.views.send_outreach_email")
    @patch("leads.views.send_whatsapp_template")
    def test_combined_outreach_runs_both_channels(self, mock_wa, mock_em):
        mock_wa.return_value = WhatsAppResult(ok=True, provider_message_id="wa-1")
        mock_em.return_value = EmailResult(ok=True, detail="Sent")
        lead = _make_enriched_lead()

        resp = self.client.post(f"/api/leads/{lead.id}/outreach/")

        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        self.assertTrue(body["whatsapp"]["ok"])
        self.assertTrue(body["email"]["ok"])
        lead.refresh_from_db()
        self.assertEqual(lead.whatsapp_status, OutreachStatus.SENT)
        self.assertEqual(lead.email_status, OutreachStatus.SENT)

    @patch("leads.views.send_outreach_email")
    @patch("leads.views.send_whatsapp_template")
    def test_outreach_skips_channel_when_contact_missing(self, mock_wa, mock_em):
        mock_em.return_value = EmailResult(ok=True, detail="Sent")
        # phone="" — WhatsApp must be skipped, mock not called.
        lead = _make_enriched_lead(phone="")

        resp = self.client.post(f"/api/leads/{lead.id}/outreach/")

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["whatsapp"]["skipped"])
        self.assertFalse(body["whatsapp"]["ok"])
        self.assertTrue(body["email"]["ok"])
        mock_wa.assert_not_called()

    @patch("leads.views.send_outreach_email")
    @patch("leads.views.send_whatsapp_template")
    def test_outreach_pending_bulk_processes_only_retryable(self, mock_wa, mock_em):
        mock_wa.return_value = WhatsAppResult(ok=True, provider_message_id="wa-1")
        mock_em.return_value = EmailResult(ok=True, detail="Sent")

        retryable_pending = _make_enriched_lead(linkedin_url="https://x/1")
        retryable_failed = _make_enriched_lead(
            linkedin_url="https://x/2",
            whatsapp_status=OutreachStatus.FAILED,
            email_status=OutreachStatus.FAILED,
        )
        already_done = _make_enriched_lead(
            linkedin_url="https://x/3",
            whatsapp_status=OutreachStatus.SENT,
            email_status=OutreachStatus.SENT,
        )
        not_enriched = Lead.objects.create(
            linkedin_url="https://x/4",
            phone="+15550000000",
            email="ne@example.com",
            enrichment_status=EnrichmentStatus.PENDING,
        )

        resp = self.client.post("/api/leads/outreach-pending/")

        self.assertEqual(resp.status_code, 200, resp.content)
        body = resp.json()
        # Only retryable enriched leads (the first two) should be processed.
        self.assertEqual(body["summary"]["processed"], 2)
        self.assertEqual(body["summary"]["whatsapp_sent"], 2)
        self.assertEqual(body["summary"]["email_sent"], 2)

        already_done.refresh_from_db()
        self.assertEqual(already_done.whatsapp_status, OutreachStatus.SENT)
        not_enriched.refresh_from_db()
        # Not enriched: untouched.
        self.assertEqual(not_enriched.whatsapp_status, OutreachStatus.PENDING)
        self.assertEqual(not_enriched.email_status, OutreachStatus.PENDING)

    @patch("leads.views.send_outreach_email")
    @patch("leads.views.send_whatsapp_template")
    def test_outreach_pending_aggregates_failures(self, mock_wa, mock_em):
        mock_wa.side_effect = MSG91Error("MSG91 down")
        mock_em.return_value = EmailResult(ok=True, detail="Sent")
        _make_enriched_lead(linkedin_url="https://x/a")
        _make_enriched_lead(linkedin_url="https://x/b")

        resp = self.client.post("/api/leads/outreach-pending/")

        self.assertEqual(resp.status_code, 200)
        s = resp.json()["summary"]
        self.assertEqual(s["whatsapp_failed"], 2)
        self.assertEqual(s["email_sent"], 2)
        # Both leads have a whatsapp_failed activity.
        self.assertEqual(
            ActivityLog.objects.filter(action=ActivityLog.Action.WHATSAPP_FAILED).count(),
            2,
        )
