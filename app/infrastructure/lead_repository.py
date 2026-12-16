"""Supabase repository for Signal Hunter lead sources and leads."""

from __future__ import annotations

from datetime import date, datetime, time, timezone
import json
from typing import Any
from uuid import UUID
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import settings
from app.infrastructure.audit_repository import record_audit_event
from app.infrastructure.lead_hunt_service import _external_key, analyze_website_signals, run_signal_hunt
from app.infrastructure.supabase_client import service_role_is_configured


_VALID_STATUSES = {"new", "researched", "contacted", "replied", "converted", "archived"}
_VALID_CONTACT_ROUTES = {"unknown", "email", "whatsapp", "phone", "referral", "public_form", "platform", "other"}
_VALID_OFFER_KEYS = {"", "education_workflow", "operations_portal"}
_WEBSITE_SIGNAL_TYPES = {
    "NO_WEBSITE", "UNSAFE_OR_INVALID_WEBSITE", "NO_HTTPS", "NOT_MOBILE_FRIENDLY",
    "NO_CONVERSION_CTA", "THIN_SITE", "BROKEN_WEBSITE", "HIGH_REVIEWS_LOW_RATING",
    "ESTABLISHED_DEMAND",
}


def _optional_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return datetime.combine(date.fromisoformat(value[:10]), time.min, tzinfo=timezone.utc).isoformat()
    except (ValueError, TypeError):
        raise ValueError("Enter a valid date.") from None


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
        _request(
            "leads", "GET",
            params={
                "select": (
                    "id,observed_at,evidence_url,fit_note,offer_key,contact_route,contact_route_detail,"
                    "next_action,next_action_at,do_not_contact,suppression_reason,suppressed_at,qualified_at,"
                    "qualification,activity_log,suppression_locked,linked_discovery_id,linked_deal_id"
                ),
                "limit": "0",
            },
        )
        return "ready"
    except HTTPError as exc:
        if exc.code in {400, 404}:
            return "migration_required"
        return "unavailable"
    except (URLError, TimeoutError, ValueError, OSError):
        return "unavailable"


def list_leads(*, status: str = "all", source_type: str = "all", search: str = "") -> tuple[dict, ...]:
    if not service_role_is_configured():
        return ()
    params: dict[str, str] = {
        "select": "id,source_id,source_type,business_name,contact_name,email,phone,website,source_url,location,category,signal_score,signals,status,outreach_log,activity_log,notes,observed_at,evidence_url,fit_note,offer_key,contact_route,contact_route_detail,next_action,next_action_at,do_not_contact,suppression_reason,suppressed_at,suppression_locked,qualified_at,qualification,created_at,updated_at",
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


def list_due_leads(*, limit: int = 60) -> tuple[dict, ...]:
    """Fetch a bounded queue of dated next actions, including completed items for review."""
    if not service_role_is_configured():
        return ()
    try:
        rows = _request(
            "leads", "GET",
            params={
                "select": "id,business_name,next_action,next_action_at,status,do_not_contact,activity_log",
                "next_action_at": "not.is.null",
                "order": "next_action_at.asc",
                "limit": str(max(1, min(int(limit), 100))),
            },
        ) or []
        return tuple(rows)
    except (HTTPError, URLError, TimeoutError, ValueError, TypeError):
        return ()


def list_lead_sources() -> tuple[dict, ...]:
    if not service_role_is_configured():
        return ()
    try:
        rows = _request(
            "lead_sources", "GET",
            params={"select": "id,name,source_type,query,location,target_service,active,last_run_at", "order": "created_at.desc", "limit": "100"},
        ) or []
        return tuple(rows)
    except (HTTPError, URLError, TimeoutError, ValueError):
        return ()


def save_lead_source(
    *, source_id: str = "", name: str, source_type: str, query: str, location: str, target_service: str, active: bool = True,
) -> tuple[bool, str]:
    allowed = {"remotive", "remoteok", "hn_freelance", "github", "manual"}
    if source_type not in allowed:
        return False, "Choose an available research source."
    clean_name = name.strip()[:100]
    clean_query = query.strip()[:200]
    if not clean_name or not clean_query:
        return False, "Preset name and keywords are required."
    payload = {
        "name": clean_name, "source_type": source_type, "query": clean_query,
        "location": location.strip()[:120], "target_service": target_service.strip()[:120], "active": bool(active),
    }
    try:
        if source_id:
            UUID(source_id)
            _request("lead_sources", "PATCH", params={"id": f"eq.{source_id}"}, payload=payload)
            return True, "Saved Hunt updated."
        _request("lead_sources", "POST", payload=payload)
        return True, "Saved Hunt created."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save Saved Hunt: {exc}"


def get_lead_source(source_id: str) -> dict | None:
    try:
        UUID(source_id)
        rows = _request("lead_sources", "GET", params={"select": "*", "id": f"eq.{source_id}", "limit": "1"}) or []
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None


def toggle_lead_source(source_id: str, *, active: bool) -> tuple[bool, str]:
    try:
        UUID(source_id)
        _request("lead_sources", "PATCH", params={"id": f"eq.{source_id}"}, payload={"active": bool(active)})
        return True, "Saved Hunt enabled." if active else "Saved Hunt paused."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not update Saved Hunt: {exc}"


def record_lead_outcome(lead_id: str, *, outcome: str, reason: str = "") -> tuple[bool, str]:
    event_types = {"proposal_sent", "project_signed", "project_paid", "lost"}
    if outcome not in event_types:
        return False, "Choose a valid project outcome."
    if outcome == "lost" and not reason.strip():
        return False, "Add a brief reason when marking an opportunity lost."
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    occurred_at = datetime.now(timezone.utc).isoformat()
    events = lead.get("activity_log") or []
    if not isinstance(events, list):
        events = []
    if outcome in {"project_signed", "project_paid", "lost"} and any(
        isinstance(event, dict) and event.get("type") == outcome for event in events
    ):
        return True, "That outcome is already recorded."
    event = {"type": outcome, "outcome": "recorded", "reason": reason.strip()[:240], "occurred_at": occurred_at}
    payload: dict[str, Any] = {"activity_log": [event, *events][:100]}
    if outcome in {"project_signed", "project_paid"}:
        payload["status"] = "converted"
    if outcome == "lost":
        payload["status"] = "archived"
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload=payload)
        return True, "Outcome recorded."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not record outcome: {exc}"


def complete_lead_next_action(lead_id: str) -> tuple[bool, str]:
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    current_action = str(lead.get("next_action") or "").strip()
    current_due = str(lead.get("next_action_at") or "")
    if not current_action:
        return False, "This lead has no next action to complete."
    events = lead.get("activity_log") or []
    if not isinstance(events, list):
        events = []
    if any(isinstance(event, dict) and event.get("type") == "next_action_completed" and event.get("completed_for") == current_due for event in events):
        return True, "This next action is already complete."
    event = {
        "type": "next_action_completed",
        "outcome": "completed",
        "action": current_action[:500],
        "completed_for": current_due,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload={"activity_log": [event, *events][:100]})
        return True, "Next action marked complete."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not complete next action: {exc}"


def get_lead(lead_id: str) -> dict | None:
    if not lead_id or not service_role_is_configured():
        return None
    try:
        rows = _request("leads", "GET", params={"select": "*", "id": f"eq.{lead_id}", "limit": "1"})
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError):
        return None


def upsert_hunted_leads(leads: list[dict[str, Any]], *, actor_email: str = "", source_id: str = "") -> tuple[bool, str, int]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required.", 0
    if any(str(item.get("source_type") or "") == "google_places" for item in leads):
        return False, "Google Places data is not saved. Verify the prospect through its own website or a referral, then add it manually.", 0
    if source_id:
        try:
            UUID(source_id)
        except (ValueError, TypeError, AttributeError):
            return False, "Invalid Saved Hunt identifier.", 0
    if source_id:
        try:
            _request("lead_sources", "PATCH", params={"id": f"eq.{source_id}"}, payload={"last_run_at": datetime.now(timezone.utc).isoformat()})
        except (HTTPError, URLError, TimeoutError, ValueError):
            pass
    if not leads:
        return True, "No new leads matched.", 0
    allowed_sources = {"remotive", "remoteok", "hn_freelance", "github", "google_places"}
    clean_leads = []
    seen_keys: set[str] = set()
    for item in leads:
        source_type = str(item.get("source_type") or "")
        key = str(item.get("external_key") or "").strip()
        if source_type not in allowed_sources or not key or key in seen_keys:
            continue
        seen_keys.add(key)
        row = dict(item)
        if source_id:
            row["source_id"] = source_id
        row["business_name"] = str(row.get("business_name") or "Lead")[:160]
        row["contact_name"] = str(row.get("contact_name") or "")[:120]
        row["email"] = str(row.get("email") or "")[:254]
        row["phone"] = str(row.get("phone") or "")[:60]
        row["website"] = str(row.get("website") or "")[:300]
        row["source_url"] = str(row.get("source_url") or "")[:1000]
        row["location"] = str(row.get("location") or "")[:160]
        row["category"] = str(row.get("category") or "")[:120]
        row["notes"] = str(row.get("notes") or "")[:2000]
        row["signal_score"] = max(0, min(100, int(row.get("signal_score") or 0)))
        row["signals"] = [signal for signal in (row.get("signals") or []) if isinstance(signal, dict)][:30]
        row["status"] = "new"
        clean_leads.append(row)
    if not clean_leads:
        return True, "No valid new leads matched.", 0
    try:
        rows = _request(
            "leads",
            "POST",
            params={"on_conflict": "external_key"},
            payload=clean_leads,
            prefer="resolution=ignore-duplicates,return=representation",
        ) or []
        record_audit_event(action="leads_hunted", target_type="lead", actor_email=actor_email, detail=f"Inserted {len(rows)} leads")
        return True, f"Saved {len(rows)} new leads (duplicates skipped).", len(rows)
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save hunted leads: {exc}", 0


def run_saved_lead_source(source_id: str, *, actor_email: str = "") -> tuple[bool, str, int]:
    source = get_lead_source(source_id)
    if not source or not source.get("active"):
        return False, "Saved Hunt was not found or is paused.", 0
    source_type = str(source.get("source_type") or "")
    if source_type == "google_places":
        return False, "Google Places remains paused because its listing data is not retained here.", 0
    if source_type == "manual":
        return False, "Manual research presets are for organizing prospects; add verified prospects with Add Lead Manually.", 0
    try:
        ok, message, found = run_signal_hunt(source_type, query=str(source.get("query") or ""), location=str(source.get("location") or ""), limit=12)
        if not ok:
            try:
                _request("lead_sources", "PATCH", params={"id": f"eq.{source_id}"}, payload={"last_run_at": datetime.now(timezone.utc).isoformat()})
            except (HTTPError, URLError, TimeoutError, ValueError):
                pass
            return False, message, 0
        saved, save_message, count = upsert_hunted_leads(found, actor_email=actor_email, source_id=source_id)
        return saved, f"{message} {save_message}", count
    finally:
        try:
            _request("lead_sources", "PATCH", params={"id": f"eq.{source_id}"}, payload={"last_run_at": datetime.now(timezone.utc).isoformat()})
        except (HTTPError, URLError, TimeoutError, ValueError):
            pass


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
    observed_at: str = "",
    evidence_url: str = "",
    fit_note: str = "",
    offer_key: str = "",
    contact_route: str = "unknown",
    contact_route_detail: str = "",
    next_action: str = "",
    next_action_at: str = "",
    analyze_site: bool = False,
    actor_email: str = "",
) -> tuple[bool, str, dict | None]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required.", None
    clean_name = business_name.strip()[:160]
    if not clean_name:
        return False, "Business or client name is required.", None
    if contact_route not in _VALID_CONTACT_ROUTES:
        return False, "Choose a valid contact route.", None
    if offer_key not in _VALID_OFFER_KEYS:
        return False, "Choose a valid service fit.", None
    try:
        observed = _optional_date(observed_at)
        next_action_due = _optional_date(next_action_at)
    except ValueError as exc:
        return False, str(exc), None
    score, signals = analyze_website_signals(website) if analyze_site and website.strip() else (0, [])
    payload = {
        "source_type": "manual",
        "external_key": _external_key("manual", f"{clean_name}:{website}:{email}:{phone}"),
        "business_name": clean_name,
        "contact_name": contact_name.strip()[:120],
        "email": email.strip().lower()[:254],
        "phone": phone.strip()[:60],
        "website": website.strip()[:300],
        "source_url": evidence_url.strip()[:1000],
        "location": location.strip()[:160],
        "category": category.strip()[:120],
        "signal_score": score,
        "signals": signals,
        "status": "researched" if signals else "new",
        "notes": notes.strip()[:2000],
        "observed_at": observed,
        "evidence_url": evidence_url.strip()[:1000],
        "fit_note": fit_note.strip()[:1200],
        "offer_key": offer_key,
        "contact_route": contact_route,
        "contact_route_detail": contact_route_detail.strip()[:300],
        "next_action": next_action.strip()[:500],
        "next_action_at": next_action_due,
        "do_not_contact": False,
        "suppression_reason": "",
        "activity_log": ([{"type": "research_checked", "outcome": "checked", "occurred_at": observed}] if observed else []),
    }
    try:
        rows = _request(
            "leads", "POST", params={"on_conflict": "external_key"}, payload=payload,
            prefer="resolution=ignore-duplicates,return=representation",
        )
        item = rows[0] if rows else None
        if item is None:
            existing = _request(
                "leads", "GET", params={"select": "*", "external_key": f"eq.{payload['external_key']}", "limit": "1"},
            ) or []
            item = existing[0] if existing else None
            if item:
                return True, "This lead already exists; its status, notes, and history were preserved.", item
        if item:
            record_audit_event(action="lead_created", target_type="lead", target_id=str(item.get("id") or ""), actor_email=actor_email)
        return True, "Lead saved and scored.", item
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save lead: {exc}", None


def refresh_lead_signals(lead_id: str) -> tuple[bool, str]:
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    website = str(lead.get("website") or "").strip()
    if not website:
        return False, "This lead has no website URL. Existing hiring, referral, and research evidence was left unchanged."
    score, scanned_signals = analyze_website_signals(website)
    existing_signals = lead.get("signals") if isinstance(lead.get("signals"), list) else []
    preserved_signals = [
        signal for signal in existing_signals
        if isinstance(signal, dict) and signal.get("type") not in _WEBSITE_SIGNAL_TYPES
    ]
    signals = (preserved_signals + scanned_signals)[:30]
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


def update_lead_status(
    lead_id: str,
    status: str,
    *,
    notes: str | None = None,
    observed_at: str | None = None,
    evidence_url: str | None = None,
    fit_note: str | None = None,
    offer_key: str | None = None,
    contact_route: str | None = None,
    contact_route_detail: str | None = None,
    next_action: str | None = None,
    next_action_at: str | None = None,
    do_not_contact: bool | None = None,
    suppression_reason: str | None = None,
) -> tuple[bool, str]:
    if status not in _VALID_STATUSES:
        return False, "Choose a valid lead status."
    payload: dict[str, Any] = {"status": status}
    current_lead = None
    if do_not_contact is False or observed_at is not None:
        current_lead = get_lead(lead_id)
    if do_not_contact is False and current_lead is None:
        return False, "Could not verify the contact suppression state. Try again."
    if notes is not None:
        payload["notes"] = notes.strip()[:2000]
    if observed_at is not None:
        try:
            payload["observed_at"] = _optional_date(observed_at)
        except ValueError as exc:
            return False, str(exc)
        if payload["observed_at"] and not any(
            isinstance(event, dict)
            and event.get("type") == "research_checked"
            and str(event.get("occurred_at") or "")[:10] == str(payload["observed_at"])[:10]
            for event in ((current_lead or {}).get("activity_log") or [])
        ):
            events = list((current_lead or {}).get("activity_log") or [])
            events.insert(0, {"type": "research_checked", "outcome": "checked", "occurred_at": payload["observed_at"]})
            payload["activity_log"] = events[:100]
    if evidence_url is not None:
        payload["evidence_url"] = evidence_url.strip()[:1000]
    if fit_note is not None:
        payload["fit_note"] = fit_note.strip()[:1200]
    if offer_key is not None:
        if offer_key not in _VALID_OFFER_KEYS:
            return False, "Choose a valid service fit."
        payload["offer_key"] = offer_key
    if contact_route is not None:
        if contact_route not in _VALID_CONTACT_ROUTES:
            return False, "Choose a valid contact route."
        payload["contact_route"] = contact_route
    if contact_route_detail is not None:
        payload["contact_route_detail"] = contact_route_detail.strip()[:300]
    if next_action is not None:
        payload["next_action"] = next_action.strip()[:500]
    if next_action_at is not None:
        try:
            payload["next_action_at"] = _optional_date(next_action_at)
        except ValueError as exc:
            return False, str(exc)
    if do_not_contact is not None:
        if do_not_contact is False and (current_lead or {}).get("suppression_locked"):
            return False, "This prospect declined or opted out. Contact suppression is locked."
        payload["do_not_contact"] = do_not_contact
        payload["suppressed_at"] = datetime.now(timezone.utc).isoformat() if do_not_contact else None
        if not do_not_contact:
            payload["suppression_reason"] = ""
    if suppression_reason is not None:
        payload["suppression_reason"] = suppression_reason.strip()[:500]
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload=payload)
        return True, f"Lead marked as {status}."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not update lead: {exc}"


def update_lead_qualification(
    lead_id: str,
    *,
    need: str,
    decision_access: str,
    budget_range: str,
    timing: str,
    next_step: str,
) -> tuple[bool, str]:
    """Persist a compact, human-entered qualification snapshot after a conversation."""
    yes_no_unknown = {"unknown", "yes", "no"}
    if need not in yes_no_unknown or decision_access not in yes_no_unknown:
        return False, "Need and decision access must be yes, no, or unknown."
    if timing not in {"unknown", "now", "within_1_month", "within_3_months", "later", "not_now"}:
        return False, "Choose a valid timing value."
    qualification = {
        "need": need,
        "decision_access": decision_access,
        "budget_range": budget_range.strip()[:200] or "unknown",
        "timing": timing,
        "next_step": next_step.strip()[:500],
    }
    complete = all((need == "yes", decision_access == "yes", qualification["budget_range"] != "unknown", timing != "unknown", bool(qualification["next_step"])))
    payload = {"qualification": qualification, "qualified_at": datetime.now(timezone.utc).isoformat() if complete else None}
    current_lead = get_lead(lead_id)
    if complete and current_lead and not current_lead.get("qualified_at"):
        events = list(current_lead.get("activity_log") or [])
        events.insert(0, {"type": "qualified", "outcome": "qualified", "occurred_at": payload["qualified_at"]})
        payload["activity_log"] = events[:100]
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload=payload)
        return True, "Qualification notes saved." if complete else "Qualification notes saved; unknown details remain open."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not save qualification notes: {exc}"


def log_lead_outreach(lead_id: str, *, channel: str, message: str) -> tuple[bool, str]:
    if channel not in {"email", "whatsapp"} or not message.strip():
        return False, "A valid contact channel and message are required."
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    if lead.get("do_not_contact"):
        return False, "This lead is marked do not contact. Remove the suppression before logging outreach."
    activity_log = list(lead.get("activity_log") or [])
    if outreach_followup_limit_reached(lead):
        return False, "One follow-up has already been logged. Stop contacting unless the prospect replies."
    sent_at = datetime.now(timezone.utc).isoformat()
    log = list(lead.get("outreach_log") or [])
    log.insert(0, {
        "channel": channel,
        "message": message.strip()[:2000],
        "sent_at": sent_at,
    })
    activity_log.insert(0, {"type": "outreach_sent", "channel": channel, "outcome": "sent", "occurred_at": sent_at})
    new_status = "contacted" if lead.get("status") in {"new", "researched"} else lead.get("status")
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload={"outreach_log": log[:25], "activity_log": activity_log[:100], "status": new_status})
        return True, "Outreach logged and lead marked as Contacted."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not log outreach: {exc}"


def outreach_followup_limit_reached(lead: dict[str, Any]) -> bool:
    activity_log = lead.get("activity_log") or []
    if not isinstance(activity_log, list):
        return True
    last_reply_index = next((i for i, event in enumerate(activity_log) if isinstance(event, dict) and event.get("type") == "reply_received"), None)
    outbound_since_reply = activity_log[:last_reply_index] if last_reply_index is not None else activity_log
    return sum(1 for event in outbound_since_reply if isinstance(event, dict) and event.get("type") == "outreach_sent") >= 2


def record_lead_reply(
    lead_id: str,
    *,
    outcome: str,
    next_action: str = "",
    next_action_at: str = "",
) -> tuple[bool, str]:
    if outcome not in {"interested", "not_now", "declined", "do_not_contact"}:
        return False, "Choose a valid reply outcome."
    lead = get_lead(lead_id)
    if not lead:
        return False, "Lead not found."
    try:
        due = _optional_date(next_action_at)
    except ValueError as exc:
        return False, str(exc)
    responded_at = datetime.now(timezone.utc).isoformat()
    suppress = outcome in {"declined", "do_not_contact"}
    event = {"type": "reply_received", "outcome": outcome, "occurred_at": responded_at}
    activity_log = list(lead.get("activity_log") or [])
    activity_log.insert(0, event)
    payload: dict[str, Any] = {
        "activity_log": activity_log[:100],
        "status": "archived" if suppress else "replied",
    }
    if next_action.strip() and not suppress:
        payload["next_action"] = next_action.strip()[:500]
        payload["next_action_at"] = due
    if suppress:
        payload.update({
            "do_not_contact": True,
            "suppression_locked": True,
            "suppression_reason": "Prospect declined further contact." if outcome == "declined" else "Prospect requested no further contact.",
            "suppressed_at": responded_at,
        })
    try:
        _request("leads", "PATCH", params={"id": f"eq.{lead_id}"}, payload=payload)
        return True, "Reply recorded. Contact is suppressed." if suppress else "Reply recorded."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not record reply: {exc}"


def delete_lead(lead_id: str) -> tuple[bool, str]:
    if not lead_id or not service_role_is_configured():
        return False, "Supabase configuration required."
    try:
        _request("leads", "DELETE", params={"id": f"eq.{lead_id}"})
        return True, "Lead deleted."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not delete lead: {exc}"


def link_lead_conversion(lead_id: str, *, discovery_id: str = "", deal_id: str = "") -> tuple[bool, str]:
    """Record a successfully created discovery/deal against its source lead."""
    try:
        UUID(lead_id)
        if discovery_id:
            UUID(discovery_id)
        if deal_id:
            UUID(deal_id)
    except (ValueError, TypeError, AttributeError):
        return False, "Invalid lead or conversion identifier."
    if not service_role_is_configured():
        return False, "Supabase configuration required."
    payload: dict[str, str] = {}
    if discovery_id:
        payload["linked_discovery_id"] = discovery_id
    if deal_id:
        payload["linked_deal_id"] = deal_id
    if not payload:
        return False, "A discovery or deal ID is required."
    current = get_lead(lead_id)
    if not current:
        return False, "Source lead was not found; the conversion exists but could not be linked."
    link_field, target_id = next(iter(payload.items()))
    existing_id = str(current.get(link_field) or "")
    if existing_id:
        return (True, "Lead conversion already linked.") if existing_id == target_id else (False, "This lead is already linked to a different conversion.")
    event_type = "discovery_created" if discovery_id else "deal_created"
    events = current.get("activity_log") or []
    if not isinstance(events, list):
        events = []
    event = {"type": event_type, "outcome": "created", "conversion_id": target_id, "occurred_at": datetime.now(timezone.utc).isoformat()}
    payload["activity_log"] = [event, *events][:100]
    try:
        rows = _request("leads", "PATCH", params={"id": f"eq.{lead_id}", link_field: "is.null"}, payload=payload)
        if rows:
            return True, "Lead conversion linked."
        latest = get_lead(lead_id) or {}
        if str(latest.get(link_field) or "") == target_id:
            return True, "Lead conversion already linked."
        return False, "This lead was linked to another conversion while saving."
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        return False, f"Could not link lead conversion: {exc}"
