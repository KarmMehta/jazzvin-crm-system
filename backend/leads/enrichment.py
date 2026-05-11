"""
Enrichment orchestration — coordinates the Clodura service with our Lead model
and ActivityLog. Kept separate from the HTTP layer so it can be reused from
views, management commands, and n8n webhooks.
"""
from __future__ import annotations

import logging

from django.db import transaction

from .models import ActivityLog, EnrichmentStatus, Lead
from .services.clodura import (
    CloduraError,
    CloduraNotConfigured,
    CloduraNotFound,
    enrich_by_linkedin_url,
)

logger = logging.getLogger(__name__)


def enrich_lead(lead: Lead) -> Lead:
    """
    Enrich a single Lead in-place. Always returns the lead and records an
    ActivityLog entry describing the outcome. Never raises — failures are
    persisted as enrichment_status=FAILED (or NOT_FOUND) on the lead.
    """
    lead.enrichment_status = EnrichmentStatus.IN_PROGRESS
    lead.last_error = ""
    lead.save(update_fields=["enrichment_status", "last_error", "updated_at"])
    ActivityLog.objects.create(
        lead=lead,
        action=ActivityLog.Action.ENRICHMENT_STARTED,
        message="Enrichment requested.",
    )

    try:
        person = enrich_by_linkedin_url(lead.linkedin_url)
    except CloduraNotConfigured as exc:
        logger.error("Clodura not configured: %s", exc)
        lead.enrichment_status = EnrichmentStatus.FAILED
        lead.last_error = str(exc)
        lead.save(update_fields=["enrichment_status", "last_error", "updated_at"])
        ActivityLog.objects.create(
            lead=lead,
            action=ActivityLog.Action.ENRICHMENT_FAILED,
            message=str(exc),
        )
        return lead
    except CloduraNotFound as exc:
        lead.enrichment_status = EnrichmentStatus.NOT_FOUND
        lead.last_error = str(exc)
        lead.save(update_fields=["enrichment_status", "last_error", "updated_at"])
        ActivityLog.objects.create(
            lead=lead,
            action=ActivityLog.Action.ENRICHMENT_FAILED,
            message=str(exc),
        )
        return lead
    except CloduraError as exc:
        logger.warning("Clodura enrichment failed for lead %s: %s", lead.id, exc)
        lead.enrichment_status = EnrichmentStatus.FAILED
        lead.last_error = str(exc)
        lead.save(update_fields=["enrichment_status", "last_error", "updated_at"])
        ActivityLog.objects.create(
            lead=lead,
            action=ActivityLog.Action.ENRICHMENT_FAILED,
            message=str(exc),
        )
        return lead

    with transaction.atomic():
        fields = person.to_lead_fields()
        for key, value in fields.items():
            # Don't overwrite existing non-empty fields with empty enrichment values
            existing = getattr(lead, key, None)
            if value in (None, "") and existing:
                continue
            setattr(lead, key, value)
        lead.enrichment_status = EnrichmentStatus.ENRICHED
        lead.last_error = ""
        lead.save()
        ActivityLog.objects.create(
            lead=lead,
            action=ActivityLog.Action.ENRICHMENT_SUCCESS,
            message=f"Enriched: {lead.full_name or '(no name)'}",
            metadata={"source": "clodura"},
        )
    return lead
