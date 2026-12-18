"""Supabase repository for Job Application Studio records."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import settings
from app.infrastructure.audit_repository import record_audit_event
from app.infrastructure.supabase_client import service_role_is_configured


_VALID_STATUSES = {"draft", "sent", "replied", "interview", "archived"}


def _request(method: str, *, params: dict[str, str] | None = None, payload: Any = None, prefer: str = "return=representation"):
    query = f"?{urlencode(params)}" if params else ""
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/job_applications{query}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=body,
        method=method,
        headers={
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Prefer": prefer,
        },
    )
    with urlopen(req, timeout=20) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else None


def applications_storage_state() -> str:
    if not service_role_is_configured():
        return "unconfigured"
    try:
        _request("GET", params={"select": "id", "limit": "0"})
        return "ready"
    except HTTPError as exc:
        if exc.code in {400, 404}:
            return "migration_required"
        return "unavailable"
    except (URLError, TimeoutError, ValueError):
        return "unavailable"


def list_applications(*, limit: int = 40) -> tuple[dict, ...]:
    if not service_role_is_configured():
        return ()
    try:
        rows = _request(
            "GET",
            params={
                "select": "id,lead_id,role_title,company,recipient_email,source_url,email_subject,status,sent_at,created_at",
                "order": "created_at.desc",
                "limit": str(limit),
            },
        )
        return tuple(rows or ())
    except (HTTPError, URLError, TimeoutError, ValueError):
        return ()


def get_application(app_id: str) -> dict | None:
    if not app_id or not service_role_is_configured():
        return None
    try:
        rows = _request("GET", params={"select": "*", "id": f"eq.{app_id}", "limit": "1"})
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None


def save_application(
    *,
    app_id: str = "",
    lead_id: str = "",
    role_title: str,
    company: str = "",
    recipient_email: str = "",
    source_url: str = "",
    job_description: str = "",
    email_subject: str = "",
    email_body: str = "",
    cover_letter: str = "",
    status: str = "draft",
    actor_email: str = "",
) -> tuple[bool, str, dict | None]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required.", None
    clean_role = role_title.strip()[:180]
    if not clean_role:
        return False, "Role title is required before saving.", None
    if status not in _VALID_STATUSES:
        status = "draft"
    payload: dict[str, Any] = {
        "role_title": clean_role,
        "company": company.strip()[:160],
        "recipient_email": recipient_email.strip().lower()[:254],
        "source_url": source_url.strip()[:400],
        "job_description": job_description.strip()[:10000],
        "email_subject": email_subject.strip()[:240],
        "email_body": email_body.strip()[:8000],
        "cover_letter": cover_letter.strip()[:10000],
        "status": status,
    }
    if lead_id.strip():
        payload["lead_id"] = lead_id.strip()
    if status == "sent":
        payload["sent_at"] = datetime.now(timezone.utc).isoformat()
    try:
        if app_id.strip():
            rows = _request("PATCH", params={"id": f"eq.{app_id.strip()}"}, payload=payload)
        else:
            rows = _request("POST", payload=payload)
        item = rows[0] if rows else None
        if item:
            record_audit_event(action="job_application_saved", target_type="job_application", target_id=str(item.get("id") or ""), actor_email=actor_email)
        return True, "Job application saved.", item
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save job application: {exc}", None
