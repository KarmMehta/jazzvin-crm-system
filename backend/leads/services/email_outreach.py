"""Email outreach service — thin wrapper over Django's SMTP backend."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage

logger = logging.getLogger(__name__)


class EmailOutreachError(Exception):
    pass


@dataclass
class EmailResult:
    ok: bool
    detail: str = ""


def _render(template: str, *, lead) -> str:
    """Substitute simple {placeholders} from a Lead instance."""
    context = {
        "first_name": lead.first_name or "there",
        "last_name": lead.last_name or "",
        "full_name": lead.full_name or "there",
        "company_name": lead.company_name or "your company",
        "job_title": lead.job_title or "",
    }
    try:
        return template.format(**context)
    except (KeyError, IndexError):
        # If a template references an unknown variable, fall back to the raw template.
        return template


def send_outreach_email(*, lead, subject: str | None = None, body: str | None = None) -> EmailResult:
    if not lead.email:
        raise EmailOutreachError("Lead has no email address.")
    if not settings.EMAIL_HOST_USER or not settings.EMAIL_HOST_PASSWORD:
        raise EmailOutreachError("SMTP credentials are not configured (EMAIL_HOST_USER / EMAIL_HOST_PASSWORD).")

    subject_tpl = subject or settings.OUTREACH_EMAIL_SUBJECT
    body_tpl = body or settings.OUTREACH_EMAIL_BODY
    rendered_subject = _render(subject_tpl, lead=lead)
    rendered_body = _render(body_tpl, lead=lead)

    try:
        msg = EmailMessage(
            subject=rendered_subject,
            body=rendered_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[lead.email],
        )
        sent = msg.send(fail_silently=False)
    except Exception as exc:  # SMTP/network/auth — collapse to a domain error
        raise EmailOutreachError(f"SMTP send failed: {exc}") from exc

    return EmailResult(ok=bool(sent), detail=f"Sent to {lead.email}")
