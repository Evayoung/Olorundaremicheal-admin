"""Private client discovery links and their one-time responses."""

from __future__ import annotations

import json
import hashlib
import hmac
import re
import secrets
from datetime import date, datetime, time, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

from app.config import settings
from app.infrastructure.audit_repository import record_audit_event
from app.infrastructure.supabase_client import service_role_is_configured

_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")
_TRACKS = {"general", "fintech", "other"}
_QUESTION_TYPES = {"short_text", "long_text", "yes_no", "single_choice", "checkboxes"}
_MAX_QUESTIONS = 35
_MAX_QUESTION_LENGTH = 240
_MAX_SECTION_LENGTH = 120

_FRAMING_TEMPLATES = {
    "general": {
        "purpose": "Understanding your business operations and expectations to determine the features, scope, and cost of the proposed application.",
        "intro_note": (
            "Hello,\n\n"
            "Thank you for sharing your idea for the proposed project. Before preparing a development proposal and quotation, "
            "I would like to understand a few things about how your business operates and what you expect the platform to do.\n\n"
            "Please answer the following questions in your own words. You do not need any technical knowledge to complete them."
        ),
        "closing_note": (
            "Thank you for your time. Your responses will help us understand your business, establish the actual project "
            "requirements, and prepare a suitable development proposal and quotation."
        ),
    },
    "fintech": {
        "purpose": "Understanding your business operations, financial flows, and expectations to determine the features, scope, and cost of the proposed application.",
        "intro_note": (
            "Hello,\n\n"
            "Thank you for sharing your idea for the proposed application. Before preparing a development proposal and quotation, "
            "I would like to understand how your operations, customer onboarding, and money flows are expected to work.\n\n"
            "Please answer the following questions in your own words. You do not need any technical knowledge to complete them."
        ),
        "closing_note": (
            "Thank you for your time. Your responses will help us understand your business, establish the actual project "
            "requirements, and prepare a suitable development proposal and quotation."
        ),
    },
    "other": {
        "purpose": "Understanding your goals and expectations to determine the features, scope, and cost of the proposed project.",
        "intro_note": (
            "Hello,\n\n"
            "Thank you for reaching out. Please answer the questions below in your own words so we can prepare an accurate "
            "proposal and quotation tailored to your needs."
        ),
        "closing_note": (
            "Thank you for your time. Your responses will help us establish the project requirements and prepare your proposal and quotation."
        ),
    },
}

_QUESTION_TEMPLATES = {
    "general": [
        {"id": "business_overview", "section": "1. About your business", "label": "What is the name of your business, and what exactly does it do?", "type": "long_text", "required": True, "help": "Describe your business or organization in your own words."},
        {"id": "business_stage", "section": "1. About your business", "label": "Is this a business you are already operating, or are you planning to launch it with this application?", "type": "short_text", "required": False},
        {"id": "project_summary", "section": "1. About your business", "label": "What would you like this application to help you do, and how does the workflow operate from start to finish?", "type": "long_text", "required": True},
        {"id": "users", "section": "2. Users and core workflow", "label": "Who will use the platform, and what should each type of user be able to do?", "type": "long_text", "required": False},
        {"id": "current_process", "section": "2. Users and core workflow", "label": "How do you handle these tasks today (notebooks, spreadsheets, WhatsApp, or existing tools)?", "type": "long_text", "required": False},
        {"id": "platform_access", "section": "3. Platform, timeline and budget", "label": "How would you prefer people to access the application?", "type": "single_choice", "required": False, "options": ["Website (phones and computers)", "Mobile app (Android / iOS)", "Both website and mobile app", "Not decided yet"]},
        {"id": "budget", "section": "3. Platform, timeline and budget", "label": "Do you have an expected launch date or an estimated budget for the project?", "type": "short_text", "required": False},
        {"id": "constraints", "section": "Finally", "label": "Is there anything else you would like the application to do, or an example of a similar app you like?", "type": "long_text", "required": False},
    ],
    "fintech": [
        {"id": "business_overview", "section": "1. About your business", "label": "What is the name of your business, and what exactly does it do?", "type": "long_text", "required": True},
        {"id": "business_stage", "section": "1. About your business", "label": "Is this a business you are already operating, or are you planning to start it with this application?", "type": "short_text", "required": False},
        {"id": "financial_activity", "section": "1. About your business", "label": "What financial activity will the platform support (e.g. contributions, savings, lending, payments, or transfers)?", "type": "long_text", "required": True},
        {"id": "workflow_end_to_end", "section": "1. About your business", "label": "Could you briefly explain how the business works, or expects to work, from when someone joins until they receive or settle funds?", "type": "long_text", "required": False},
        {"id": "customer_registration", "section": "2. Customer registration and activity", "label": "Will you register customers yourself, or should people be able to register themselves through the application?", "type": "short_text", "required": False},
        {"id": "customer_fields", "section": "2. Customer registration and activity", "label": "What information would you like to collect from each person during registration (e.g. name, phone, address, photo)?", "type": "long_text", "required": False},
        {"id": "frequency_amounts", "section": "2. Customer registration and activity", "label": "How frequently do you expect people to transact or contribute, and are amounts fixed or flexible?", "type": "long_text", "required": False},
        {"id": "payment_methods", "section": "3. Payments, withdrawals and transfers", "label": "How do you currently receive payments, or how would you prefer to receive them (bank transfer, card, cash, etc.)?", "type": "long_text", "required": False},
        {"id": "customer_portal", "section": "3. Payments, withdrawals and transfers", "label": "Should every registered customer have a personal account to log in, check balances, and view transaction history?", "type": "yes_no", "required": False},
        {"id": "payouts_transfers", "section": "3. Payments, withdrawals and transfers", "label": "How should payouts, withdrawals, or transfers to other banks work, and are there conditions or approval steps?", "type": "long_text", "required": False},
        {"id": "admin_dashboard", "section": "4. Administration and general expectations", "label": "Would you like a separate administrative dashboard to manage customers, approve requests, and view financial reports?", "type": "yes_no", "required": False},
        {"id": "platform_access", "section": "4. Administration and general expectations", "label": "How would you prefer people to access the application?", "type": "single_choice", "required": False, "options": ["Website (phones and computers)", "Android application", "Both website and Android app", "Not decided yet"]},
        {"id": "additional_details", "section": "5. A few additional details", "label": "Please share: expected initial customer count, existing business bank account status, current tools (notebooks/spreadsheets/WhatsApp), branding, and target launch/budget.", "type": "long_text", "required": False},
        {"id": "final_notes", "section": "Finally", "label": "If there is anything else you would like the application to do, or an example app you have in mind, please describe it here.", "type": "long_text", "required": False},
    ],
    "other": [
        {"id": "project_summary", "section": "1. Project Overview", "label": "What would you like this project to help you achieve?", "type": "long_text", "required": True, "help": "Describe your goals in your own words."},
    ],
}


def default_discovery_framing(track: str) -> dict[str, str]:
    return dict(_FRAMING_TEMPLATES.get(track) or _FRAMING_TEMPLATES["general"])


def default_discovery_questions(track: str) -> list[dict]:
    return [dict(question) for question in (_QUESTION_TEMPLATES.get(track) or _QUESTION_TEMPLATES["general"])]


def validate_discovery_questions(questions) -> tuple[list[dict] | None, str]:
    if not isinstance(questions, list) or not 1 <= len(questions) <= _MAX_QUESTIONS:
        return None, f"Add between 1 and {_MAX_QUESTIONS} questions to the brief."
    clean = []
    for index, question in enumerate(questions, start=1):
        if not isinstance(question, dict):
            return None, f"Question {index} is invalid."
        label, kind = str(question.get("label") or "").strip(), str(question.get("type") or "")
        section = str(question.get("section") or "").strip()[:_MAX_SECTION_LENGTH]
        if not label or len(label) > _MAX_QUESTION_LENGTH:
            return None, f"Question {index} needs a label of 1 to 240 characters."
        if kind not in _QUESTION_TYPES:
            return None, f"Question {index} has an unsupported answer type."
        options = question.get("options") or []
        if kind in {"single_choice", "checkboxes"}:
            if not isinstance(options, list):
                return None, f"Add answer options to question {index}."
            options = [str(option).strip()[:140] for option in options if str(option).strip()]
            if not 2 <= len(options) <= 12 or len(set(options)) != len(options):
                return None, f"Question {index} needs 2 to 12 unique options."
        else:
            options = []
        question_id = str(question.get("id") or secrets.token_urlsafe(9))[:32]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", question_id):
            return None, f"Question {index} has an invalid identifier."
        clean.append({
            "id": question_id,
            "section": section,
            "label": label,
            "type": kind,
            "required": bool(question.get("required")),
            "help": str(question.get("help") or "").strip()[:1200],
            "options": options,
        })
    ids = [question["id"] for question in clean]
    if len(set(ids)) != len(ids):
        return None, "Each question needs a unique identifier."
    if not any(question["required"] for question in clean):
        return None, "Choose at least one required question."
    return clean, ""


def _request(method: str, *, params=None, payload=None, prefer="return=representation"):
    query = f"?{urlencode(params)}" if params else ""
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/client_discovery_requests{query}"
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
    with urlopen(req, timeout=20) as response:
        raw = response.read()
        return json.loads(raw.decode("utf-8")) if raw else None


def _consume_submission_rate_limit(token: str) -> bool:
    """Apply a distributed 8-submit / 15-minute limit to each unguessable link."""
    secret = settings.secret_key or settings.supabase_service_role_key
    token_hash = hmac.new(secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
    now = datetime.now(timezone.utc)
    window_start = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
    request = Request(
        f"{settings.supabase_url.rstrip('/')}/rest/v1/rpc/consume_client_discovery_rate_limit",
        data=json.dumps({
            "p_token_hash": token_hash,
            "p_window_start": window_start.isoformat(),
            "p_limit": 8,
        }).encode("utf-8"),
        method="POST",
        headers={
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8").strip().lower() == "true"


def _discovery_url(token: str, base_url: str = "") -> str:
    base = (base_url or settings.base_url).rstrip("/")
    return f"{base}/discovery/{token}"


def _parse_expiry(value: str) -> str | None:
    try:
        parsed = date.fromisoformat(value.strip())
    except (TypeError, ValueError):
        return None
    today = datetime.now(timezone.utc).date()
    if parsed < today or parsed > today + timedelta(days=365):
        return None
    return datetime.combine(parsed, time.max, tzinfo=timezone.utc).isoformat()


def create_discovery_link(*, client_name: str, client_email: str, company: str, project_title: str, track: str, expires_on: str, purpose: str = "", intro_note: str = "", closing_note: str = "", parent_discovery_id: str = "", questions=None, actor_email: str = "", base_url: str = "", source_lead_id: str = "") -> tuple[bool, str, dict | None]:
    if not service_role_is_configured():
        return False, "Supabase service role configuration is required to create a discovery link.", None
    clean_name = client_name.strip()[:120]
    clean_email = client_email.strip().lower()[:254]
    clean_company = company.strip()[:160]
    clean_title = project_title.strip()[:180]
    clean_purpose = purpose.strip()[:600]
    clean_intro = intro_note.strip()[:2500]
    clean_closing = closing_note.strip()[:1500]
    clean_parent = parent_discovery_id.strip()[:64]
    expiry = _parse_expiry(expires_on)
    if not clean_name:
        return False, "Add the client's name before creating a link.", None
    if not _EMAIL_RE.fullmatch(clean_email):
        return False, "Enter a valid client email address.", None
    if not clean_title:
        return False, "Add a short project title before creating a link.", None
    if track not in _TRACKS:
        return False, "Choose a valid discovery track.", None
    if not expiry:
        return False, "Choose an expiry date between today and one year from now.", None
    valid_questions, question_error = validate_discovery_questions(questions if questions is not None else default_discovery_questions(track))
    if not valid_questions:
        return False, question_error, None

    round_number = 1
    if clean_parent:
        parent = get_discovery_request(clean_parent)
        if parent:
            round_number = max(1, int(parent.get("round_number") or 1)) + 1
            # Anchor thread to root when available so all follow-ups share one thread root
            root_id = str(parent.get("parent_discovery_id") or "").strip()
            if root_id:
                clean_parent = root_id
        else:
            clean_parent = ""

    try:
        payload = {
            "public_token": secrets.token_urlsafe(36),
            "client_name": clean_name,
            "client_email": clean_email,
            "company": clean_company,
            "project_title": clean_title,
            "track": track,
            "purpose": clean_purpose,
            "intro_note": clean_intro,
            "closing_note": clean_closing,
            "questions": valid_questions,
            "status": "active",
            "expires_at": expiry,
        }
        if source_lead_id:
            try:
                UUID(source_lead_id)
            except (ValueError, TypeError, AttributeError):
                return False, "Invalid source lead identifier.", None
            payload["source_lead_id"] = source_lead_id
        if clean_parent:
            payload["parent_discovery_id"] = clean_parent
            payload["round_number"] = round_number
        try:
            rows = _request("POST", payload=payload)
        except HTTPError as exc:
            if exc.code == 400:
                for col in ("purpose", "intro_note", "closing_note", "parent_discovery_id", "round_number", "source_lead_id"):
                    payload.pop(col, None)
                rows = _request("POST", payload=payload)
            else:
                raise
        if not rows:
            return False, "The discovery link was not saved. Please try again.", None
        item = rows[0]
        record_audit_event(action="client_discovery_link_created", target_type="client_discovery_request", target_id=str(item.get("id") or ""), actor_email=actor_email)
        item["public_url"] = _discovery_url(str(item.get("public_token") or ""), base_url)
        return True, "Private discovery link created.", item
    except HTTPError as exc:
        return False, f"Supabase rejected the discovery link. {exc.read().decode('utf-8', errors='ignore') or exc.reason}", None
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not create the discovery link. {exc}", None


def list_discovery_requests() -> tuple[dict, ...]:
    if not service_role_is_configured():
        return ()
    base_cols = "id,public_token,client_name,client_email,company,project_title,track,status,expires_at,submitted_at,reviewed_at,created_at,source_lead_id"
    legacy_base_cols = base_cols.removesuffix(",source_lead_id")
    try:
        try:
            rows = _request(
                "GET",
                params={
                    "select": f"{base_cols},parent_discovery_id,round_number",
                    "order": "created_at.desc",
                    "limit": "100",
                },
            )
        except HTTPError as exc:
            if exc.code == 400:
                rows = _request("GET", params={"select": legacy_base_cols, "order": "created_at.desc", "limit": "100"})
            else:
                raise
        return tuple(rows or ())
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        return ()


def discovery_storage_state() -> str:
    """Distinguish an unapplied migration from an unavailable data service."""
    if not service_role_is_configured():
        return "unconfigured"
    try:
        _request("GET", params={"select": "id,questions,source_lead_id", "limit": "0"})
        return "ready"
    except HTTPError as exc:
        if exc.code in {400, 404}:
            return "migration_required"
        return "unavailable"
    except (URLError, TimeoutError, ValueError, KeyError, TypeError):
        return "unavailable"


def find_discovery_by_source_lead(source_lead_id: str) -> dict | None:
    """Find the earliest discovery row created from a lead, when backlinks are migrated."""
    if not source_lead_id or not service_role_is_configured():
        return None
    try:
        UUID(source_lead_id)
    except (ValueError, TypeError, AttributeError):
        return None
    try:
        rows = _request(
            "GET",
            params={
                "select": "id,source_lead_id,created_at",
                "source_lead_id": f"eq.{source_lead_id}",
                "order": "created_at.asc",
                "limit": "1",
            },
        )
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        # Before migration 021 this optional column is absent; normal creation can continue.
        return None


def get_discovery_request(record_id: str) -> dict | None:
    if not record_id or not service_role_is_configured():
        return None
    base_cols = "id,public_token,client_name,client_email,company,project_title,track,questions,status,answers,expires_at,submitted_at,reviewed_at,created_at,source_lead_id"
    legacy_base_cols = base_cols.removesuffix(",source_lead_id")
    try:
        try:
            rows = _request(
                "GET",
                params={
                    "select": f"{base_cols},purpose,intro_note,closing_note,parent_discovery_id,round_number",
                    "id": f"eq.{record_id}",
                    "limit": "1",
                },
            )
        except HTTPError as exc:
            if exc.code == 400:
                rows = _request("GET", params={"select": f"{legacy_base_cols},purpose,intro_note,closing_note", "id": f"eq.{record_id}", "limit": "1"})
            else:
                raise
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        return None


def get_discovery_by_token(token: str) -> dict | None:
    if not token or len(token) > 160 or not service_role_is_configured():
        return None
    base_cols = "id,public_token,client_name,client_email,company,project_title,track,questions,status,answers,expires_at,submitted_at"
    try:
        try:
            rows = _request(
                "GET",
                params={
                    "select": f"{base_cols},purpose,intro_note,closing_note,parent_discovery_id,round_number",
                    "public_token": f"eq.{token}",
                    "limit": "1",
                },
            )
        except HTTPError as exc:
            if exc.code == 400:
                rows = _request("GET", params={"select": f"{base_cols},purpose,intro_note,closing_note", "public_token": f"eq.{token}", "limit": "1"})
            else:
                raise
        return rows[0] if rows else None
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        return None


def list_discovery_thread(record_id: str) -> list[dict]:
    """Return all rounds in a discovery thread (root + follow-ups) ordered chronologically."""
    current = get_discovery_request(record_id)
    if not current or not service_role_is_configured():
        return []
    root_id = str(current.get("parent_discovery_id") or "").strip() or str(current.get("id") or "")
    if not root_id:
        return [current]
    cols = "id,project_title,status,round_number,parent_discovery_id,created_at,submitted_at"
    try:
        rows = _request(
            "GET",
            params={
                "select": cols,
                "or": f"(id.eq.{root_id},parent_discovery_id.eq.{root_id})",
                "order": "round_number.asc,created_at.asc",
            },
        )
        return list(rows or [current])
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        return [current]


def submit_discovery_response(*, token: str, client_name: str, client_email: str, company: str, answers: dict[str, object], honeypot: str = "") -> tuple[bool, str]:
    # Quietly accept bot submissions without consuming a real client's link.
    if honeypot.strip():
        return True, "Thanks. Your project brief has been received."
    if not service_role_is_configured():
        return False, "This brief could not be submitted right now. Please try again later."
    try:
        if not _consume_submission_rate_limit(token):
            return False, "There have been several attempts using this link. Please wait 15 minutes or ask for a fresh link."
    except (HTTPError, URLError, TimeoutError, ValueError, TypeError, KeyError):
        return False, "This brief could not be submitted right now. Please try again later."
    item = get_discovery_by_token(token)
    if not item:
        return False, "This discovery link is invalid or unavailable."
    if item.get("status") != "active":
        return False, "This discovery link has already been submitted or closed."
    try:
        expires = datetime.fromisoformat(str(item.get("expires_at") or "").replace("Z", "+00:00"))
        if expires <= datetime.now(timezone.utc):
            return False, "This discovery link has expired. Please ask for a fresh link."
    except ValueError:
        return False, "This discovery link is unavailable. Please contact the project owner."

    clean_name = client_name.strip()[:120]
    clean_email = client_email.strip().lower()[:254]
    clean_company = company.strip()[:160]
    if not clean_name:
        return False, "Enter your name to submit the brief."
    if not _EMAIL_RE.fullmatch(clean_email):
        return False, "Enter a valid email address to submit the brief."

    questions, _question_error = validate_discovery_questions(item.get("questions") or default_discovery_questions(str(item.get("track") or "general")))
    if not questions:
        return False, "This brief's questions are unavailable. Please contact the project owner."
    clean_answers: dict[str, object] = {}
    for question in questions:
        key, kind = question["id"], question["type"]
        value = answers.get(key, "")
        if kind == "checkboxes":
            if not isinstance(value, list):
                value = [] if not value else [value]
            value = [str(option).strip() for option in value if str(option).strip()]
            if any(option not in question["options"] for option in value):
                return False, f"Choose valid options for {question['label']}."
        elif kind == "yes_no":
            value = str(value or "").strip().lower()
            if value not in {"yes", "no", ""}:
                return False, f"Choose yes or no for {question['label']}."
        elif kind == "single_choice":
            value = str(value or "").strip()
            if value and value not in question["options"]:
                return False, f"Choose a listed option for {question['label']}."
        else:
            value = str(value or "").strip()
            limit = 1200 if kind == "short_text" else 5000
            if len(value) > limit:
                return False, f"Please shorten the answer for {question['label']}."
        if question["required"] and not value:
            return False, f"Please answer: {question['label']}"
        clean_answers[key] = value

    try:
        rows = _request(
            "PATCH",
            params={
                "id": f"eq.{item['id']}",
                "status": "eq.active",
                "expires_at": f"gt.{datetime.now(timezone.utc).isoformat()}",
            },
            payload={
                "client_name": clean_name,
                "client_email": clean_email,
                "company": clean_company,
                "answers": clean_answers,
                "status": "submitted",
                "submitted_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        if not rows:
            return False, "This link was already submitted or expired. Please contact the project owner if you need to update your brief."
        record_audit_event(action="client_discovery_response_submitted", target_type="client_discovery_request", target_id=str(item.get("id") or ""))
        return True, "Thanks. Your project brief has been received."
    except HTTPError as exc:
        return False, f"The brief could not be saved. {exc.read().decode('utf-8', errors='ignore') or exc.reason}"
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not save the project brief. Please try again. {exc}"


def close_discovery_link(record_id: str, *, actor_email: str = "") -> tuple[bool, str]:
    if not record_id or not service_role_is_configured():
        return False, "Supabase service role configuration is required to close a link."
    try:
        rows = _request(
            "PATCH",
            params={"id": f"eq.{record_id}", "status": "eq.active"},
            payload={"status": "closed"},
        )
        if not rows:
            return False, "Only an active discovery link can be closed."
        record_audit_event(action="client_discovery_link_closed", target_type="client_discovery_request", target_id=record_id, actor_email=actor_email)
        return True, "Discovery link closed."
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not close the discovery link. {exc}"


def mark_discovery_reviewed(record_id: str, *, actor_email: str = "") -> tuple[bool, str]:
    if not record_id or not service_role_is_configured():
        return False, "Supabase service role configuration is required to update a brief."
    try:
        rows = _request(
            "PATCH",
            params={"id": f"eq.{record_id}", "status": "eq.submitted"},
            payload={"reviewed_at": datetime.now(timezone.utc).isoformat()},
        )
        if not rows:
            return False, "Only a submitted brief can be marked reviewed."
        record_audit_event(action="client_discovery_response_reviewed", target_type="client_discovery_request", target_id=record_id, actor_email=actor_email)
        return True, "Brief marked as reviewed."
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not update the brief. {exc}"


def update_discovery_link(
    record_id: str,
    *,
    client_name: str,
    client_email: str,
    company: str,
    project_title: str,
    track: str,
    expires_on: str,
    purpose: str = "",
    intro_note: str = "",
    closing_note: str = "",
    questions,
    actor_email: str = "",
) -> tuple[bool, str]:
    """Edit an unsubmitted active link without changing submitted snapshots."""
    if not record_id or not service_role_is_configured():
        return False, "Supabase service role configuration is required to edit a discovery link."
    clean_name = client_name.strip()[:120]
    clean_email = client_email.strip().lower()[:254]
    clean_company = company.strip()[:160]
    clean_title = project_title.strip()[:180]
    clean_purpose = purpose.strip()[:600]
    clean_intro = intro_note.strip()[:2500]
    clean_closing = closing_note.strip()[:1500]
    expiry = _parse_expiry(expires_on)
    if not clean_name:
        return False, "Add the client's name before saving."
    if not _EMAIL_RE.fullmatch(clean_email):
        return False, "Enter a valid client email address."
    if not clean_title:
        return False, "Add a short project title before saving."
    if track not in _TRACKS:
        return False, "Choose a valid discovery track."
    if not expiry:
        return False, "Choose an expiry date between today and one year from now."
    valid_questions, question_error = validate_discovery_questions(questions)
    if not valid_questions:
        return False, question_error
    try:
        payload = {
            "client_name": clean_name,
            "client_email": clean_email,
            "company": clean_company,
            "project_title": clean_title,
            "track": track,
            "purpose": clean_purpose,
            "intro_note": clean_intro,
            "closing_note": clean_closing,
            "expires_at": expiry,
            "questions": valid_questions,
        }
        patch_params = {
            "id": f"eq.{record_id}",
            "status": "eq.active",
            "submitted_at": "is.null",
            "expires_at": f"gt.{datetime.now(timezone.utc).isoformat()}",
        }
        try:
            rows = _request("PATCH", params=patch_params, payload=payload)
        except HTTPError as exc:
            if exc.code == 400:
                for col in ("purpose", "intro_note", "closing_note"):
                    payload.pop(col, None)
                rows = _request("PATCH", params=patch_params, payload=payload)
            else:
                raise
        if not rows:
            return False, "This link was submitted, closed, or expired before the changes could be saved."
        record_audit_event(action="client_discovery_link_updated", target_type="client_discovery_request", target_id=record_id, actor_email=actor_email)
        return True, "Discovery link updated."
    except HTTPError as exc:
        return False, f"Supabase rejected the discovery link update. {exc.read().decode('utf-8', errors='ignore') or exc.reason}"
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not update the discovery link. {exc}"


def delete_discovery_link(record_id: str, *, actor_email: str = "") -> tuple[bool, str]:
    """Permanently remove one discovery link after the admin confirms."""
    if not record_id or not service_role_is_configured():
        return False, "Supabase service role configuration is required to delete a discovery link."
    try:
        rows = _request("DELETE", params={"id": f"eq.{record_id}"})
        if not rows:
            return False, "This discovery link was not found or was already deleted."
        record_audit_event(action="client_discovery_link_deleted", target_type="client_discovery_request", target_id=record_id, actor_email=actor_email)
        return True, "Discovery link deleted."
    except HTTPError as exc:
        return False, f"Supabase rejected the deletion. {exc.read().decode('utf-8', errors='ignore') or exc.reason}"
    except (URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
        return False, f"Could not delete the discovery link. {exc}"


def public_discovery_state(item: dict) -> str:
    """Resolve public link state without mutating the stored record."""
    if item.get("status") != "active":
        return str(item.get("status") or "closed")
    try:
        expiry = datetime.fromisoformat(str(item.get("expires_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return "closed"
    return "expired" if expiry <= datetime.now(timezone.utc) else "active"
