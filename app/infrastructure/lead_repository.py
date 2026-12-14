"""Supabase repository for Signal Hunter lead sources and leads."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import settings
from app.infrastructure.audit_repository import record_audit_event
from app.infrastructure.lead_hunt_service import _external_key, analyze_website_signals
from app.infrastructure.supabase_client import service_role_is_configured


_VALID_STATUSES = {"new", "researched", "contacted", "replied", "converted", "archived"}


def _request(table: str, method: str, *, params: dict[str, str] | None = None, payload: Any = None, prefer: str = "return=representation"):
    query = f"?{urlencode(params)}" if params else ""
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/{table}{query}"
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


def leads_storage_state() -> str:
    if not service_role_is_configured():
        return "unconfigured"
    try:
        _request("leads", "GET", params={"select": "id", "limit": "0"})
        return "ready"
    except HTTPError as exc:
        if exc.code in {400, 404}:
            return "migration_required"
        return "unavailable"
    except (URLError, TimeoutError, ValueError):
        return "unavailable"


def list_leads(*, status: str = "all", source_type: str = "all", search: str = "") -> tuple[dict, ...]:
    if not service_role_is_configured():
        return ()
    params: dict[str, str] = {
        "select": "id,source_type,business_name,contact_name,email,phone,website,source_url,location,category,signal_score,signals,status,outreach_log,notes,created_at,updated_at",
        "order": "signal_score.desc,created_at.desc",
        "limit": "150",
    }
    if status != "all" and status in _VALID_STATUSES:
        params["status"] = f"eq.{status}"
    if source_type != "all":
        params["source_type"] = f"eq.{source_type}"
    try:
        rows = _request("leads", "GET", params=params) or []
        q = search.strip().lower()
        if q:
            rows = [
                r for r in rows
                if q in f"{r.get('business_name', '')} {r.get('contact_name', '')} {r.get('category', '')} {r.get('location', '')} {r.get('notes', '')}".lower()
            ]
        return tuple(rows)
    except (HTTPError, URLError, TimeoutError, ValueError):
        return ()


def get_lead(lead_id: str) -> dict | None:
    if not lead_id or not service_role_is_configured():
        return None
    try:
        rows = _request("leads", "GET", params={"select": "*", "id": f"eq.{lead_id}", "limit": "1"})
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None


def upsert_hunted_leads(leads: list[dict[str, Any]], *, actor_email: str = "") -> tuple[bool, str, int]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required.", 0
    if not leads:
        return True, "No new leads matched.", 0
    try:
        rows = _request(
            "leads",
            "POST",
            params={"on_conflict": "external_key"},
            payload=leads,
            prefer="resolution=ignore-duplicates,return=representation",
        ) or []
        record_audit_event(action="leads_hunted", target_type="lead", actor_email=actor_email, detail=f"Inserted {len(rows)} leads")
        return True, f"Saved {len(rows)} new leads (duplicates skipped).", len(rows)
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save hunted leads: {exc}", 0


def create_manual_lead(
    *,
    business_name: str,
    contact_name: str = "",
    email: str = "",
    phone: str = "",
    website: str = "",
    location: str = "",
    category: str = "",
    notes: str = "",
    analyze_site: bool = True,
    actor_email: str = "",
) -> tuple[bool, str, dict | None]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required.", None
    clean_name = business_name.strip()[:160]
    if not clean_name:
        return False, "Business or client name is required.", None
    score, signals = analyze_website_signals(website) if analyze_site else (30, [])
    payload = {
        "source_type": "manual",
        "external_key": _external_key("manual", f"{clean_name}:{website}:{email}:{phone}"),
        "business_name": clean_name,
        "contact_name": contact_name.strip()[:120],
        "email": email.strip().lower()[:254],
        "phone": phone.strip()[:60],
        "website": website.strip()[:300],
        "source_url": "",
        "location": location.strip()[:160],
        "category": category.strip()[:120],
        "signal_score": score,
        "signals": signals,
        "status": "researched" if signals else "new",
        "notes": notes.strip()[:2000],
    }
    try:
        rows = _request("leads", "POST", params={"on_conflict": "external_key"}, payload=payload, prefer="resolution=merge-duplicates,return=representation")
        item = rows[0] if rows else None
        if item:
            record_audit_event(action="lead_created", target_type="lead", target_id=str(item.get("id") or ""), actor_email=actor_email)
        return True, "Lead saved and scored.", item
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save lead: {exc}", None


def refresh_lead_signals(lead_id: str) -> tuple[bool, str]:
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    score, signals = analyze_website_signals(str(lead.get("website") or ""))
    try:
        _request(
            "leads",
            "PATCH",
            params={"id": f"eq.{lead_id}"},
            payload={"signal_score": score, "signals": signals, "status": "researched" if lead.get("status") == "new" else lead.get("status")},
        )
        return True, f"Updated signal score to {score}/100 ({len(signals)} signals)."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not update lead signals: {exc}"


def update_lead_status(lead_id: str, status: str, *, notes: str | None = None) -> tuple[bool, str]:
    if status not in _VALID_STATUSES:
        return False, "Choose a valid lead status."
    payload: dict[str, Any] = {"status": status}
    if notes is not None:
        payload["notes"] = notes.strip()[:2000]
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload=payload)
        return True, f"Lead marked as {status}."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not update lead: {exc}"


def log_lead_outreach(lead_id: str, *, channel: str, message: str) -> tuple[bool, str]:
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    log = list(lead.get("outreach_log") or [])
    log.insert(0, {
        "channel": channel,
        "message": message.strip()[:2000],
        "sent_at": datetime.now(timezone.utc).isoformat(),
    })
    new_status = "contacted" if lead.get("status") in {"new", "researched"} else lead.get("status")
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload={"outreach_log": log[:25], "status": new_status})
        return True, "Outreach logged and lead marked as Contacted."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not log outreach: {exc}"


def delete_lead(lead_id: str) -> tuple[bool, str]:
    if not lead_id or not service_role_is_configured():
        return False, "Supabase configuration required."
    try:
        _request("leads", "DELETE", params={"id": f"eq.{lead_id}"})
        return True, "Lead deleted."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not delete lead: {exc}"
