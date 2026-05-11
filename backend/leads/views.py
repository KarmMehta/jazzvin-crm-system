"""HTTP API for the Lead Automation CRM."""
from __future__ import annotations

import csv
import io
import logging

from django.db import transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .enrichment import enrich_lead
from .models import ActivityLog, EnrichmentStatus, Lead, OutreachStatus, PipelineStage
from .serializers import (
    ActivityLogSerializer,
    CSVUploadSerializer,
    EmailOverrideSerializer,
    LeadDetailSerializer,
    LeadSerializer,
    PipelineStageUpdateSerializer,
)
from .services.email_outreach import EmailOutreachError, send_outreach_email
from .services.msg91 import MSG91Error, MSG91NotConfigured, send_whatsapp_template

logger = logging.getLogger(__name__)


# --- Outreach helpers -------------------------------------------------------
# Encapsulate "send WhatsApp / email for one lead and persist status +
# activity" so the per-channel endpoints, the per-lead /outreach/ endpoint, and
# the bulk /outreach-pending/ endpoint can share a single, retryable code path.

def _advance_to_contacted(lead: Lead) -> None:
    if lead.pipeline_stage == PipelineStage.NEW:
        lead.pipeline_stage = PipelineStage.CONTACTED


def _send_whatsapp_for_lead(lead: Lead) -> dict:
    """
    Send WhatsApp template, persist status + ActivityLog, return a result dict
    {"ok": bool, "skipped": bool, "detail": str}. Never raises.
    """
    if not lead.phone:
        return {"ok": False, "skipped": True, "detail": "No phone number."}

    try:
        result = send_whatsapp_template(
            phone=lead.phone,
            template_variables=[lead.first_name or lead.full_name or "there"],
        )
    except (MSG91NotConfigured, MSG91Error) as exc:
        lead.whatsapp_status = OutreachStatus.FAILED
        lead.last_error = str(exc)
        lead.save(update_fields=["whatsapp_status", "last_error", "updated_at"])
        ActivityLog.objects.create(
            lead=lead, action=ActivityLog.Action.WHATSAPP_FAILED, message=str(exc)
        )
        return {"ok": False, "skipped": False, "detail": str(exc)}

    if result.ok:
        lead.whatsapp_status = OutreachStatus.SENT
        lead.last_error = ""
        _advance_to_contacted(lead)
        lead.save()
        ActivityLog.objects.create(
            lead=lead,
            action=ActivityLog.Action.WHATSAPP_SENT,
            message=f"WhatsApp sent to {lead.phone}",
            metadata={"provider_message_id": result.provider_message_id},
        )
        return {"ok": True, "skipped": False, "detail": "Sent."}

    lead.whatsapp_status = OutreachStatus.FAILED
    lead.last_error = "MSG91 returned a non-success response."
    lead.save(update_fields=["whatsapp_status", "last_error", "updated_at"])
    ActivityLog.objects.create(
        lead=lead,
        action=ActivityLog.Action.WHATSAPP_FAILED,
        message=lead.last_error,
        metadata={"response": result.response},
    )
    return {"ok": False, "skipped": False, "detail": lead.last_error}


def _send_email_for_lead(
    lead: Lead, *, subject: str | None = None, body: str | None = None,
) -> dict:
    """
    Send outreach email, persist status + ActivityLog, return a result dict.
    Never raises.
    """
    if not lead.email:
        return {"ok": False, "skipped": True, "detail": "No email address."}

    try:
        result = send_outreach_email(lead=lead, subject=subject, body=body)
    except EmailOutreachError as exc:
        lead.email_status = OutreachStatus.FAILED
        lead.last_error = str(exc)
        lead.save(update_fields=["email_status", "last_error", "updated_at"])
        ActivityLog.objects.create(
            lead=lead, action=ActivityLog.Action.EMAIL_FAILED, message=str(exc)
        )
        return {"ok": False, "skipped": False, "detail": str(exc)}

    if result.ok:
        lead.email_status = OutreachStatus.SENT
        lead.last_error = ""
        _advance_to_contacted(lead)
        lead.save()
        ActivityLog.objects.create(
            lead=lead, action=ActivityLog.Action.EMAIL_SENT, message=result.detail,
        )
        return {"ok": True, "skipped": False, "detail": result.detail}

    lead.email_status = OutreachStatus.FAILED
    lead.last_error = "Email provider reported 0 messages sent."
    lead.save(update_fields=["email_status", "last_error", "updated_at"])
    ActivityLog.objects.create(
        lead=lead, action=ActivityLog.Action.EMAIL_FAILED, message=lead.last_error,
    )
    return {"ok": False, "skipped": False, "detail": lead.last_error}


class LeadViewSet(viewsets.ModelViewSet):
    """
    CRUD for leads plus custom actions: enrich, enrich-pending, send-whatsapp,
    send-email, outreach, outreach-pending, set_stage, activities.
    """

    queryset = Lead.objects.all()
    serializer_class = LeadSerializer
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return LeadDetailSerializer
        return LeadSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        stage = self.request.query_params.get("pipeline_stage")
        enrichment = self.request.query_params.get("enrichment_status")
        search = self.request.query_params.get("search")
        if stage:
            qs = qs.filter(pipeline_stage=stage)
        if enrichment:
            qs = qs.filter(enrichment_status=enrichment)
        if search:
            qs = qs.filter(
                Q(full_name__icontains=search)
                | Q(company_name__icontains=search)
                | Q(email__icontains=search)
                | Q(linkedin_url__icontains=search)
            )
        return qs

    # --- Pipeline stage ---
    @action(detail=True, methods=["patch"], url_path="stage")
    def set_stage(self, request, pk=None):
        lead = self.get_object()
        serializer = PipelineStageUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_stage = serializer.validated_data["pipeline_stage"]
        previous = lead.pipeline_stage
        if new_stage != previous:
            lead.pipeline_stage = new_stage
            lead.save(update_fields=["pipeline_stage", "updated_at"])
            ActivityLog.objects.create(
                lead=lead,
                action=ActivityLog.Action.STAGE_CHANGED,
                message=f"{previous} -> {new_stage}",
                metadata={"from": previous, "to": new_stage},
            )
        return Response(LeadSerializer(lead).data)

    # --- Enrichment ---
    @action(detail=True, methods=["post"], url_path="enrich")
    def enrich(self, request, pk=None):
        lead = self.get_object()
        enrich_lead(lead)
        return Response(LeadDetailSerializer(lead).data)

    @action(detail=False, methods=["post"], url_path="enrich-pending")
    def enrich_pending(self, request):
        pending = Lead.objects.filter(
            enrichment_status__in=[EnrichmentStatus.PENDING, EnrichmentStatus.FAILED]
        )
        results = {"processed": 0, "enriched": 0, "failed": 0, "not_found": 0}
        for lead in pending.iterator():
            enrich_lead(lead)
            results["processed"] += 1
            if lead.enrichment_status == EnrichmentStatus.ENRICHED:
                results["enriched"] += 1
            elif lead.enrichment_status == EnrichmentStatus.NOT_FOUND:
                results["not_found"] += 1
            else:
                results["failed"] += 1
        return Response(results)

    # --- WhatsApp ---
    @action(detail=True, methods=["post"], url_path="send-whatsapp")
    def send_whatsapp(self, request, pk=None):
        lead = self.get_object()
        if not lead.phone:
            return Response(
                {"detail": "Lead has no phone number."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        result = _send_whatsapp_for_lead(lead)
        # Surface failures with appropriate HTTP codes for the UI / n8n.
        if not result["ok"]:
            http = (
                status.HTTP_503_SERVICE_UNAVAILABLE
                if "MSG91_AUTH_KEY" in result["detail"]
                or "INTEGRATED_NUMBER" in result["detail"]
                or "TEMPLATE_NAME" in result["detail"]
                else status.HTTP_502_BAD_GATEWAY
            )
            return Response({"detail": result["detail"]}, status=http)
        return Response(LeadDetailSerializer(lead).data)

    # --- Email ---
    @action(detail=True, methods=["post"], url_path="send-email")
    def send_email(self, request, pk=None):
        lead = self.get_object()
        override = EmailOverrideSerializer(data=request.data or {})
        override.is_valid(raise_exception=True)
        subject = override.validated_data.get("subject") or None
        body = override.validated_data.get("body") or None

        if not lead.email:
            return Response(
                {"detail": "Lead has no email address."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        result = _send_email_for_lead(lead, subject=subject, body=body)
        if not result["ok"]:
            return Response({"detail": result["detail"]}, status=status.HTTP_502_BAD_GATEWAY)
        return Response(LeadDetailSerializer(lead).data)

    # --- Combined outreach (per lead) ---
    @action(detail=True, methods=["post"], url_path="outreach")
    def outreach(self, request, pk=None):
        """
        Send WhatsApp AND Email to one lead in a single call. Either channel
        is skipped if the lead lacks the corresponding contact info. Failures
        on one channel do not abort the other.
        """
        lead = self.get_object()
        whatsapp = _send_whatsapp_for_lead(lead)
        email = _send_email_for_lead(lead)
        lead.refresh_from_db()
        return Response({
            "lead": LeadDetailSerializer(lead).data,
            "whatsapp": whatsapp,
            "email": email,
        })

    # --- Bulk outreach ---
    @action(detail=False, methods=["post"], url_path="outreach-pending")
    def outreach_pending(self, request):
        """
        Send WhatsApp + Email to every ENRICHED lead whose outreach is still
        pending OR previously failed (i.e. retryable). Returns aggregate
        counters and a per-lead breakdown.
        """
        retryable = [OutreachStatus.PENDING, OutreachStatus.FAILED]
        qs = Lead.objects.filter(
            enrichment_status=EnrichmentStatus.ENRICHED,
        ).filter(
            Q(whatsapp_status__in=retryable) | Q(email_status__in=retryable),
        )

        summary = {
            "processed": 0,
            "whatsapp_sent": 0,
            "whatsapp_failed": 0,
            "whatsapp_skipped": 0,
            "email_sent": 0,
            "email_failed": 0,
            "email_skipped": 0,
        }
        per_lead = []

        for lead in qs.iterator():
            summary["processed"] += 1
            wa = (
                _send_whatsapp_for_lead(lead)
                if lead.whatsapp_status in retryable
                else {"ok": True, "skipped": True, "detail": "Already sent."}
            )
            em = (
                _send_email_for_lead(lead)
                if lead.email_status in retryable
                else {"ok": True, "skipped": True, "detail": "Already sent."}
            )

            if wa["skipped"]:
                summary["whatsapp_skipped"] += 1
            elif wa["ok"]:
                summary["whatsapp_sent"] += 1
            else:
                summary["whatsapp_failed"] += 1

            if em["skipped"]:
                summary["email_skipped"] += 1
            elif em["ok"]:
                summary["email_sent"] += 1
            else:
                summary["email_failed"] += 1

            per_lead.append({
                "id": lead.id,
                "full_name": lead.full_name,
                "whatsapp": wa,
                "email": em,
            })

        return Response({"summary": summary, "results": per_lead})

    # --- Activity log ---
    @action(detail=True, methods=["get"], url_path="activities")
    def activities(self, request, pk=None):
        lead = self.get_object()
        qs = lead.activities.all()
        page = self.paginate_queryset(qs)
        serializer = ActivityLogSerializer(page or qs, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ActivityLog.objects.select_related("lead").all()
    serializer_class = ActivityLogSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        lead_id = self.request.query_params.get("lead")
        if lead_id:
            qs = qs.filter(lead_id=lead_id)
        return qs


class CSVUploadView(APIView):
    """
    Accept a CSV with a single 'Linkedin URL' column (header case-insensitive,
    spaces/underscores ignored) and create Lead rows. Duplicates are skipped.
    """

    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        serializer = CSVUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        uploaded = serializer.validated_data["file"]

        try:
            raw = uploaded.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return Response(
                {"detail": "CSV must be UTF-8 encoded."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reader = csv.DictReader(io.StringIO(raw))
        if not reader.fieldnames:
            return Response(
                {"detail": "CSV appears to be empty or has no header row."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Resolve the LinkedIn URL column by normalizing header names.
        def normalize(name: str) -> str:
            return "".join(ch for ch in (name or "").lower() if ch.isalnum())

        url_column = None
        for original in reader.fieldnames:
            if normalize(original) in {"linkedinurl", "linkedin", "url"}:
                url_column = original
                break
        if not url_column:
            return Response(
                {
                    "detail": (
                        "CSV must contain a 'Linkedin URL' column. "
                        f"Found columns: {reader.fieldnames}"
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        created_count = 0
        skipped_count = 0
        invalid_count = 0
        created_ids: list[int] = []

        with transaction.atomic():
            for row in reader:
                url = (row.get(url_column) or "").strip()
                if not url:
                    continue
                if not (url.startswith("http://") or url.startswith("https://")):
                    invalid_count += 1
                    continue
                lead, was_created = Lead.objects.get_or_create(linkedin_url=url)
                if was_created:
                    created_count += 1
                    created_ids.append(lead.id)
                    ActivityLog.objects.create(
                        lead=lead,
                        action=ActivityLog.Action.CREATED,
                        message="Imported from CSV.",
                    )
                else:
                    skipped_count += 1

        return Response(
            {
                "created": created_count,
                "skipped_duplicates": skipped_count,
                "invalid_rows": invalid_count,
                "created_lead_ids": created_ids,
            },
            status=status.HTTP_201_CREATED,
        )
