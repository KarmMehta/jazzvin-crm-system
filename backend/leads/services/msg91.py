"""
MSG91 WhatsApp service.

Sends a template-based WhatsApp message via MSG91's integrated WhatsApp API.
Template + integrated number come from settings (env-driven).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

MSG91_WHATSAPP_URL = "https://api.msg91.com/api/v5/whatsapp/whatsapp-outbound-message/bulk/"


class MSG91Error(Exception):
    """Raised for any MSG91 failure."""


class MSG91NotConfigured(MSG91Error):
    """Raised when MSG91 credentials / template config are missing."""


@dataclass
class WhatsAppResult:
    ok: bool
    provider_message_id: str = ""
    response: dict[str, Any] | None = None


def _normalize_phone(phone: str) -> str:
    """Strip whitespace and common separators, keep leading + if present."""
    if not phone:
        return ""
    cleaned = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    return cleaned


def send_whatsapp_template(
    *,
    phone: str,
    template_variables: list[str] | None = None,
) -> WhatsAppResult:
    """
    Send a WhatsApp template message to `phone` using the configured template.
    `template_variables` are substituted into {{1}}, {{2}}, ... in the template body.
    """
    if not settings.MSG91_AUTH_KEY:
        raise MSG91NotConfigured("MSG91_AUTH_KEY is not configured.")
    if not settings.MSG91_WHATSAPP_INTEGRATED_NUMBER:
        raise MSG91NotConfigured("MSG91_WHATSAPP_INTEGRATED_NUMBER is not configured.")
    if not settings.MSG91_WHATSAPP_TEMPLATE_NAME:
        raise MSG91NotConfigured("MSG91_WHATSAPP_TEMPLATE_NAME is not configured.")

    to_number = _normalize_phone(phone)
    if not to_number:
        raise MSG91Error("Lead has no phone number for WhatsApp outreach.")

    # MSG91 expects body_1, body_2, ... keyed by positional index (1-based).
    components = {
        f"body_{idx}": {"type": "text", "value": value}
        for idx, value in enumerate(template_variables or [], start=1)
    }

    template = {
        "name": settings.MSG91_WHATSAPP_TEMPLATE_NAME,
        "language": {
            "code": settings.MSG91_WHATSAPP_TEMPLATE_LANG,
            "policy": "deterministic",
        },
        "to_and_components": [
            {
                "to": [to_number],
                "components": components,
            }
        ],
    }
    # Namespace is required only for some accounts; omit entirely when empty
    # so MSG91 does not reject the payload on `null`.
    if settings.MSG91_WHATSAPP_NAMESPACE:
        template["namespace"] = settings.MSG91_WHATSAPP_NAMESPACE

    payload = {
        "integrated_number": settings.MSG91_WHATSAPP_INTEGRATED_NUMBER,
        "content_type": "template",
        "payload": {
            "messaging_product": "whatsapp",
            "type": "template",
            "template": template,
        },
    }

    headers = {
        "authkey": settings.MSG91_AUTH_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    try:
        resp = requests.post(
            MSG91_WHATSAPP_URL,
            json=payload,
            headers=headers,
            timeout=settings.MSG91_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        raise MSG91Error(f"MSG91 request timed out: {exc}") from exc
    except requests.RequestException as exc:
        raise MSG91Error(f"MSG91 request failed: {exc}") from exc

    try:
        data = resp.json()
    except ValueError:
        data = {"raw": resp.text[:500]}

    if resp.status_code >= 400:
        raise MSG91Error(f"MSG91 HTTP {resp.status_code}: {data}")

    # MSG91 returns a message id or status; be defensive about the shape.
    message_id = ""
    if isinstance(data, dict):
        message_id = str(
            data.get("message_id")
            or data.get("request_id")
            or data.get("id")
            or ""
        )

    ok = isinstance(data, dict) and (
        data.get("type") in {"success", "ok"} or data.get("status") in {"success", "ok"} or bool(message_id)
    )
    return WhatsAppResult(ok=bool(ok), provider_message_id=message_id, response=data if isinstance(data, dict) else None)
