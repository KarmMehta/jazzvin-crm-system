"""Domain models for the Lead Automation CRM."""
from __future__ import annotations

from django.db import models


class PipelineStage(models.TextChoices):
    NEW = "new", "New"
    CONTACTED = "contacted", "Contacted"
    REPLIED = "replied", "Replied"
    INTERESTED = "interested", "Interested"
    CONVERTED = "converted", "Converted"


class EnrichmentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    IN_PROGRESS = "in_progress", "In Progress"
    ENRICHED = "enriched", "Enriched"
    FAILED = "failed", "Failed"
    NOT_FOUND = "not_found", "Not Found"


class OutreachStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class Lead(models.Model):
    """A single lead imported from a LinkedIn URL."""

    linkedin_url = models.URLField(max_length=500, unique=True)

    # Enrichment-populated fields (nullable until enriched)
    full_name = models.CharField(max_length=255, blank=True, default="")
    first_name = models.CharField(max_length=120, blank=True, default="")
    last_name = models.CharField(max_length=120, blank=True, default="")
    job_title = models.CharField(max_length=255, blank=True, default="")
    company_name = models.CharField(max_length=255, blank=True, default="")
    email = models.EmailField(max_length=255, blank=True, default="")
    phone = models.CharField(max_length=32, blank=True, default="")
    location = models.CharField(max_length=255, blank=True, default="")

    # Raw enrichment payload for auditability / future fields
    enrichment_raw = models.JSONField(blank=True, null=True)

    enrichment_status = models.CharField(
        max_length=20,
        choices=EnrichmentStatus.choices,
        default=EnrichmentStatus.PENDING,
    )
    pipeline_stage = models.CharField(
        max_length=20,
        choices=PipelineStage.choices,
        default=PipelineStage.NEW,
    )
    whatsapp_status = models.CharField(
        max_length=20,
        choices=OutreachStatus.choices,
        default=OutreachStatus.PENDING,
    )
    email_status = models.CharField(
        max_length=20,
        choices=OutreachStatus.choices,
        default=OutreachStatus.PENDING,
    )

    last_error = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["pipeline_stage"]),
            models.Index(fields=["enrichment_status"]),
        ]

    def __str__(self) -> str:
        return self.full_name or self.linkedin_url


class ActivityLog(models.Model):
    """Audit log for actions against a lead (enrichment, outreach, stage change)."""

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        ENRICHMENT_STARTED = "enrichment_started", "Enrichment Started"
        ENRICHMENT_SUCCESS = "enrichment_success", "Enrichment Success"
        ENRICHMENT_FAILED = "enrichment_failed", "Enrichment Failed"
        WHATSAPP_SENT = "whatsapp_sent", "WhatsApp Sent"
        WHATSAPP_FAILED = "whatsapp_failed", "WhatsApp Failed"
        EMAIL_SENT = "email_sent", "Email Sent"
        EMAIL_FAILED = "email_failed", "Email Failed"
        STAGE_CHANGED = "stage_changed", "Stage Changed"
        NOTE = "note", "Note"

    lead = models.ForeignKey(
        Lead,
        related_name="activities",
        on_delete=models.CASCADE,
    )
    action = models.CharField(max_length=32, choices=Action.choices)
    message = models.TextField(blank=True, default="")
    metadata = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["lead", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.action} on lead {self.lead_id}"
