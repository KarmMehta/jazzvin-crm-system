"""
Clodura enrichment service.

Docs (official):
    Base URL:   https://clodura.dev
    Endpoint:   POST /api/v1/search/people
    Auth:       x-api-key: <CLODURA_API_KEY>
    Body:       JSON. `page` and `perPage` are REQUIRED. For URL-based
                enrichment we send {"linkedinUrl": url, "page": 1, "perPage": 1}.

Real response shape observed from the live API:
    {
      "pagination": {"page": 1, "perPage": 1, "totalEntries": 1, ...},
      "people": [
        {
          "personId": "...",
          "firstName": "Satya",
          "lastName": "Nadella",
          "fullName": "Satya Nadella",
          "position": "Chairman and CEO",
          "personLocation": {"city": "Redmond", "state": "WA", "country": "US"},
          "linkedinUrl": "...",
          "email": {"emailId": "x@y.com", "emailStatus": "valid", ...},
          "phoneNumbers": [{"raw_number": "+91...", "type": "mobile", ...}, ...],
          "organization": {"id": "...", "name": "Microsoft", "website": "...", ...}
        }
      ]
    }

The response shape is not perfectly stable across accounts, so
`normalize_clodura_person` defensively unwraps common envelope keys and maps
aliased field names onto our internal Lead schema.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Keys under which Clodura (or its proxies) have been observed to wrap the
# actual person record. Order doesn't matter — we scan until we find one that
# contains a plausible person dict.
_ENVELOPE_KEYS = ("data", "result", "results", "person", "profile", "people", "records")


class CloduraError(Exception):
    """Raised for any Clodura-side failure (network, auth, rate limit, parse)."""


class CloduraNotConfigured(CloduraError):
    """Raised when Clodura credentials are missing."""


class CloduraNotFound(CloduraError):
    """Raised when the profile was not found in Clodura."""


@dataclass
class EnrichedPerson:
    full_name: str = ""
    first_name: str = ""
    last_name: str = ""
    job_title: str = ""
    company_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    raw: Any = None

    def to_lead_fields(self) -> dict[str, Any]:
        return {
            "full_name": self.full_name,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "job_title": self.job_title,
            "company_name": self.company_name,
            "email": self.email,
            "phone": self.phone,
            "location": self.location,
            "enrichment_raw": self.raw if isinstance(self.raw, (dict, list)) else None,
        }


def _first(d: dict[str, Any], *keys: str, default: str = "") -> str:
    """
    Return the first non-empty *scalar* value among the given keys
    (case-insensitive). Dicts and lists are skipped so nested payloads can be
    handled by dedicated unwrapping code in the caller.
    """
    if not isinstance(d, dict):
        return default
    lowered = {k.lower(): v for k, v in d.items()}
    for key in keys:
        val = lowered.get(key.lower())
        if val in (None, "", [], {}):
            continue
        if isinstance(val, (dict, list)):
            continue
        return str(val).strip()
    return default


def _looks_like_person(d: Any) -> bool:
    """A dict is person-like if it has at least one identity-ish field."""
    if not isinstance(d, dict):
        return False
    lowered = {k.lower() for k in d.keys()}
    identity_keys = {
        "full_name", "fullname", "name",
        "first_name", "firstname",
        "last_name", "lastname",
        "email", "emails", "work_email",
        "phone", "phones", "mobile", "phonenumbers",
        "job_title", "title", "designation", "position",
        "company", "company_name", "organization",
        "linkedin_url", "linkedinurl",
        "personid", "personlocation",
    }
    return bool(lowered & identity_keys)


def _unwrap_to_person(payload: Any, *, depth: int = 0) -> dict[str, Any] | None:
    """
    Walk known envelope keys until we find a person-like dict. Handles shapes
    like:
        {"people": [{...person...}]}
        {"data": {...person...}}
        {"data": [{...person...}]}
        {"data": {"people": [{...person...}]}}
        {"results": [{...person...}]}
    Returns None if no person-like dict is found.
    """
    if depth > 4:
        return None
    if _looks_like_person(payload):
        return payload  # type: ignore[return-value]
    if isinstance(payload, list):
        for item in payload:
            found = _unwrap_to_person(item, depth=depth + 1)
            if found is not None:
                return found
        return None
    if isinstance(payload, dict):
        for key in _ENVELOPE_KEYS:
            if key in payload:
                found = _unwrap_to_person(payload[key], depth=depth + 1)
                if found is not None:
                    return found
        # Last-ditch: descend into any nested dict/list value.
        for value in payload.values():
            if isinstance(value, (dict, list)):
                found = _unwrap_to_person(value, depth=depth + 1)
                if found is not None:
                    return found
    return None


def _extract_email(person: dict[str, Any]) -> str:
    """
    Email may be:
      - scalar string in `email`/`work_email`
      - nested dict in `email` like {"emailId": "x@y.com", "emailStatus": "valid"}
      - list under `emails`/`emailList` (of strings or dicts)
    """
    scalar = _first(person, "email", "work_email", "workEmail", "personal_email", "primary_email")
    if scalar:
        return scalar
    nested = person.get("email")
    if isinstance(nested, dict):
        candidate = _first(nested, "emailId", "email", "address", "value")
        if candidate:
            return candidate
    emails = person.get("emails") or person.get("emailList")
    if isinstance(emails, list) and emails:
        first = emails[0]
        if isinstance(first, str):
            return first.strip()
        if isinstance(first, dict):
            return _first(first, "emailId", "email", "address", "value")
    return ""


def _extract_phone(person: dict[str, Any]) -> str:
    """
    Phone may be:
      - scalar in `phone`/`mobile`/`phone_number`
      - list under `phoneNumbers`/`phones`/`phoneList` (of strings or dicts);
        Clodura returns dicts with `raw_number`.
    """
    scalar = _first(person, "phone", "mobile", "phone_number", "phoneNumber", "direct_phone", "directPhone")
    if scalar:
        return scalar
    phones = (
        person.get("phoneNumbers")
        or person.get("phone_numbers")
        or person.get("phones")
        or person.get("phoneList")
    )
    if isinstance(phones, list) and phones:
        first = phones[0]
        if isinstance(first, str):
            return first.strip()
        if isinstance(first, dict):
            return _first(first, "raw_number", "rawNumber", "phone", "number", "value")
    return ""


def _extract_company(person: dict[str, Any]) -> str:
    scalar = _first(
        person, "company_name", "companyName", "organizationName", "current_company",
    )
    if scalar:
        return scalar
    nested = person.get("organization") or person.get("company") or person.get("current_company")
    if isinstance(nested, dict):
        return _first(nested, "name", "company_name", "companyName")
    if isinstance(nested, str):
        return nested.strip()
    return ""


def _extract_location(person: dict[str, Any]) -> str:
    scalar = _first(person, "location", "city", "country")
    if scalar:
        return scalar
    nested = (
        person.get("personLocation")
        or person.get("location")
        or person.get("geo")
    )
    if isinstance(nested, dict):
        parts = [
            _first(nested, "city"),
            _first(nested, "state", "personState"),
            _first(nested, "country", "personCountry"),
        ]
        return ", ".join(p for p in parts if p)
    # Flat top-level personCity/State/Country
    flat_parts = [
        _first(person, "personCity"),
        _first(person, "personState"),
        _first(person, "personCountry"),
    ]
    flat = ", ".join(p for p in flat_parts if p)
    return flat


def normalize_clodura_person(payload: Any) -> EnrichedPerson:
    """
    Adapt a Clodura person record to our internal shape. Returns an
    EnrichedPerson with empty fields if the payload has no usable identity
    data — callers should check before persisting.
    """
    person = _unwrap_to_person(payload) or (payload if isinstance(payload, dict) else {})

    full_name = _first(person, "full_name", "fullName", "name")
    first_name = _first(person, "first_name", "firstName", "given_name")
    last_name = _first(person, "last_name", "lastName", "family_name", "surname")
    if not full_name and (first_name or last_name):
        full_name = f"{first_name} {last_name}".strip()
    if full_name and not first_name and not last_name:
        parts = full_name.split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

    job_title = _first(
        person, "job_title", "jobTitle", "title", "personTitle", "designation", "position",
    )

    return EnrichedPerson(
        full_name=full_name,
        first_name=first_name,
        last_name=last_name,
        job_title=job_title,
        company_name=_extract_company(person),
        email=_extract_email(person),
        phone=_extract_phone(person),
        location=_extract_location(person),
        raw=payload,
    )


def enrich_by_linkedin_url(linkedin_url: str) -> EnrichedPerson:
    """
    Call Clodura's POST /api/v1/search/people with
    {"linkedinUrl": ..., "page": 1, "perPage": 1} and return an EnrichedPerson.
    Raises CloduraError subclasses on failure.
    """
    if not settings.CLODURA_API_KEY:
        raise CloduraNotConfigured("CLODURA_API_KEY is not configured.")

    path = settings.CLODURA_SEARCH_PEOPLE_PATH
    if not path.startswith("/"):
        path = "/" + path
    url = f"{settings.CLODURA_BASE_URL}{path}"

    headers = {
        "x-api-key": settings.CLODURA_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = {
        "linkedinUrl": linkedin_url,
        "page": 1,
        "perPage": 1,
    }

    logger.info("Clodura request url=%s linkedinUrl=%s", url, linkedin_url)
    try:
        resp = requests.post(
            url,
            json=body,
            headers=headers,
            timeout=settings.CLODURA_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        logger.error("Clodura timeout for %s: %s", linkedin_url, exc)
        raise CloduraError(f"Clodura request timed out: {exc}") from exc
    except requests.RequestException as exc:
        logger.error("Clodura network error for %s: %s", linkedin_url, exc)
        raise CloduraError(f"Clodura request failed: {exc}") from exc

    body_preview = resp.text[:1000] if resp.text else ""
    logger.info(
        "Clodura response status=%s linkedinUrl=%s body=%s",
        resp.status_code, linkedin_url, body_preview,
    )

    if resp.status_code in (401, 403):
        raise CloduraError(
            f"Clodura auth failed (HTTP {resp.status_code}). "
            f"Check CLODURA_API_KEY. body={body_preview}"
        )
    if resp.status_code == 429:
        raise CloduraError(f"Clodura rate limit hit (HTTP 429). body={body_preview}")
    if resp.status_code == 404:
        raise CloduraNotFound(f"Profile not found in Clodura (HTTP 404). body={body_preview}")
    if resp.status_code == 422:
        raise CloduraError(
            f"Clodura rejected request body (HTTP 422). body={body_preview}"
        )
    if resp.status_code >= 400:
        raise CloduraError(
            f"Clodura error HTTP {resp.status_code}: {body_preview}"
        )

    try:
        payload = resp.json()
    except ValueError as exc:
        raise CloduraError(
            f"Clodura returned non-JSON: {exc}. body={body_preview}"
        ) from exc

    if payload in (None, "", [], {}):
        raise CloduraNotFound("Clodura returned an empty payload.")

    # `people` is the documented top-level array. If it's empty, no match.
    if isinstance(payload, dict):
        people = payload.get("people")
        if isinstance(people, list) and len(people) == 0:
            raise CloduraNotFound("Clodura returned zero people for this LinkedIn URL.")

    person = normalize_clodura_person(payload)
    if not (person.full_name or person.email or person.phone or person.company_name):
        raise CloduraNotFound("Clodura returned no usable person data.")
    return person
