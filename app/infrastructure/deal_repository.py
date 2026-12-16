"""Repository boundary for the client pipeline workspace."""

from __future__ import annotations

import json
import re
import secrets
from datetime import date, datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

from app.config import settings
from app.domain.deal_content import serialize_document_sections
from app.domain.models import AdminDeal, ClientDocumentResponse, DealDocument, DealSaveResult, DealWorkspaceSummary
from app.infrastructure.audit_repository import record_audit_event
from app.infrastructure.supabase_client import service_role_is_configured, supabase_is_configured
import app.infrastructure.email_service as email_svc


LOCAL_DEALS = (
    AdminDeal(
        deal_id="deal-farmtech",
        client_name="FarmTech Africa",
        client_email="ops@farmtech.africa",
        client_phone="+2348000001111",
        company="FarmTech Africa",
        project_title="Farm Operations Dashboard",
        service_type="custom-saas",
        stage="proposal",
        summary="A multi-role dashboard for cooperative operations, reporting, and mobile field updates.",
        background_text="FarmTech Africa needs a reliable internal system for field activity, reporting, approvals, and cooperative visibility as operations scale across teams and locations.",
        scope_notes="Discovery, UX structure, Supabase-backed admin surfaces, and phased delivery for MVP to launch.",
        option_notes_text=(
            "Option A | Fast launch build | A focused MVP with the essential roles, reporting, and field updates in one streamlined release.\n"
            "Option B | Growth-ready platform | The MVP plus a stronger reporting foundation, admin controls, and room for future workflow automation."
        ),
        tech_stack=("FastHTML", "Faststrap", "Supabase", "HTMX"),
        timeline_text="Discovery and architecture in week 1, build in weeks 2-4, launch hardening in week 5.",
        payment_terms="50% deposit before kickoff, 30% at the internal review milestone, 20% on delivery.",
        line_items_text=(
            "Product discovery | Requirements, information architecture, and delivery map | 1 | 120000\n"
            "Admin dashboard build | Workflow, documents, and content management module | 1 | 380000\n"
            "Client-facing portal | Public experience, forms, and polished responsive UI | 1 | 350000"
        ),
        exclusions_text="ERP integrations, advanced analytics warehousing, native mobile apps, and multilingual rollout are outside this first engagement and can be scoped separately.",
        closing_note="This proposal is designed to give FarmTech Africa a strong operational foundation first, with a delivery path that stays practical and easy to extend after launch.",
        sections_json="",
        amount_ngn=850000,
        deposit_percent=50,
        source="local",
        documents=(
            DealDocument(
                document_id="doc-farmtech-proposal",
                kind="proposal",
                status="sent",
                title="Farm Operations Dashboard Proposal",
                document_number="PRO-20260427-FARM",
                public_token="farmtech-proposal-demo",
                payment_account_id="",
                total_amount=850000,
                valid_until="2026-05-10",
                due_date="",
                updated_at="2026-04-27",
            ),
        ),
        latest_document=DealDocument(
            document_id="doc-farmtech-proposal",
            kind="proposal",
            status="sent",
                title="Farm Operations Dashboard Proposal",
                document_number="PRO-20260427-FARM",
                public_token="farmtech-proposal-demo",
                payment_account_id="",
                total_amount=850000,
            valid_until="2026-05-10",
            due_date="",
            updated_at="2026-04-27",
        ),
    ),
    AdminDeal(
        deal_id="deal-olivette",
        client_name="Olivette Studio",
        client_email="hello@olivette.studio",
        client_phone="+2348000002222",
        company="Olivette Studio",
        project_title="Launch Site Refresh",
        service_type="quick-build",
        stage="invoiced",
        summary="A fast-turn landing page refresh with booking funnel improvements and content cleanup.",
        background_text="Olivette Studio needed a cleaner launch surface with stronger calls to action, better mobile spacing, and fewer friction points in the booking path.",
        scope_notes="Fixed-scope refresh focused on launch readiness, no CMS rebuild required.",
        option_notes_text="Quick Quote | Fixed-scope redesign and conversion cleanup | 5 working days",
        tech_stack=("FastHTML", "Faststrap", "Analytics"),
        timeline_text="Delivery in 5 working days after content handoff and deposit confirmation.",
        payment_terms="70% deposit to start, 30% due within 3 days of go-live signoff.",
        line_items_text=(
            "Landing page redesign | Hero, trust blocks, and CTA refresh | 1 | 95000\n"
            "Conversion flow cleanup | Booking path and analytics polish | 1 | 55000"
        ),
        exclusions_text="Long-form CMS migration, ecommerce, and deeper backend integrations were not part of this fixed-scope refresh.",
        closing_note="This quote keeps the work intentionally lean so the launch can move quickly while preserving a clear path for future enhancements.",
        sections_json="",
        amount_ngn=150000,
        deposit_percent=70,
        source="local",
        documents=(
            DealDocument(
                document_id="doc-olivette-quote",
                kind="quote",
                status="accepted",
                title="Launch Site Refresh Quote",
                document_number="QUO-20260418-OLIV",
                public_token="olivette-quote-demo",
                payment_account_id="",
                total_amount=150000,
                valid_until="2026-05-01",
                due_date="",
                updated_at="2026-04-18",
            ),
            DealDocument(
                document_id="doc-olivette-invoice",
                kind="invoice",
                status="sent",
                title="Launch Site Refresh Deposit Invoice",
                document_number="INV-20260420-OLIV",
                public_token="olivette-invoice-demo",
                payment_account_id="acct-local-main",
                total_amount=105000,
                valid_until="",
                due_date="2026-04-30",
                updated_at="2026-04-20",
            ),
        ),
        latest_document=DealDocument(
            document_id="doc-olivette-invoice",
            kind="invoice",
            status="sent",
                title="Launch Site Refresh Deposit Invoice",
                document_number="INV-20260420-OLIV",
                public_token="olivette-invoice-demo",
                payment_account_id="acct-local-main",
                total_amount=105000,
            valid_until="",
            due_date="2026-04-30",
            updated_at="2026-04-20",
        ),
    ),
)


# ── Document view tracking (in-memory for now) ──────────────────────────────

_document_views: dict[str, str] = {}


def record_document_view(document_id: str) -> None:
    """Record when a client document is viewed via its public link."""
    _document_views[document_id] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def get_document_view_time(document_id: str) -> str:
    """Return the last viewed timestamp for a document, or empty string."""
    return _document_views.get(document_id, "")


# ── Repository helpers ──────────────────────────────────────────────────────


def _rest_headers(*, prefer: str | None = None) -> dict[str, str]:
    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    return headers


def _rest_request(
    method: str,
    path: str,
    *,
    params: dict[str, str] | None = None,
    payload: object | None = None,
    prefer: str | None = None,
) -> object:
    query = f"?{urlencode(params)}" if params else ""
    url = f"{settings.supabase_url.rstrip('/')}/rest/v1/{path}{query}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, method=method, headers=_rest_headers(prefer=prefer))
    with urlopen(request, timeout=20) as response:
        raw = response.read()
        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))


def find_deal_id_by_source_lead(source_lead_id: str) -> str:
    """Recover an existing deal if its lead backlink update previously failed."""
    if not source_lead_id or not service_role_is_configured():
        return ""
    try:
        UUID(source_lead_id)
    except (ValueError, TypeError, AttributeError):
        return ""
    try:
        rows = _rest_request(
            "GET",
            "client_deals",
            params={
                "select": "id",
                "source_lead_id": f"eq.{source_lead_id}",
                "order": "created_at.asc",
                "limit": "1",
            },
        )
        return str(rows[0].get("id") or "") if rows else ""
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        # This column is optional until migration 021 is applied.
        return ""


def _line_items_to_text(items: list[dict[str, object]]) -> str:
    lines: list[str] = []
    for item in items:
        label = str(item.get("label") or "").strip()
        description = str(item.get("description") or "").strip()
        quantity = str(item.get("quantity") or "1").strip()
        unit_price = str(item.get("unit_price") or "0").strip()
        if label:
            lines.append(" | ".join((label, description, quantity, unit_price)))
    return "\n".join(lines)


def _document_from_supabase(row: dict[str, object]) -> DealDocument:
    line_items_raw = row.get("line_items") or []
    if isinstance(line_items_raw, list):
        line_items_text = _line_items_to_text(line_items_raw)
    else:
        line_items_text = str(line_items_raw)
    return DealDocument(
        document_id=str(row.get("id") or ""),
        kind=str(row.get("kind") or "proposal"),
        status=str(row.get("status") or "draft"),
        title=str(row.get("title") or "Untitled document"),
        document_number=str(row.get("document_number") or ""),
        public_token=str(row.get("public_token") or ""),
        payment_account_id=str(row.get("payment_account_id") or ""),
        total_amount=int(row.get("total_amount") or 0),
        valid_until=str(row.get("valid_until") or ""),
        due_date=str(row.get("due_date") or ""),
        updated_at=str(row.get("updated_at") or "")[:10],
        summary=str(row.get("summary") or ""),
        payment_terms=str(row.get("payment_terms") or ""),
        sections_json=str(row.get("sections_json") or ""),
        line_items_text=line_items_text,
    )


def _deal_from_supabase(row: dict[str, object]) -> AdminDeal:
    tech_rows = row.get("tech_stack") or []
    tech_stack = tuple(str(item).strip() for item in tech_rows if str(item).strip())
    documents = tuple(
        sorted(
            (_document_from_supabase(item) for item in (row.get("client_documents") or [])),
            key=lambda item: (item.updated_at, item.document_number),
            reverse=True,
        )
    )
    latest = documents[0] if documents else None
    return AdminDeal(
        deal_id=str(row.get("id") or ""),
        client_name=str(row.get("client_name") or ""),
        client_email=str(row.get("client_email") or ""),
        client_phone=str(row.get("client_phone") or ""),
        company=str(row.get("company") or ""),
        project_title=str(row.get("project_title") or ""),
        service_type=str(row.get("service_type") or "custom-build"),
        stage=str(row.get("stage") or "lead"),
        summary=str(row.get("summary") or ""),
        background_text=str(row.get("background_text") or ""),
        scope_notes=str(row.get("scope_notes") or ""),
        option_notes_text=str(row.get("option_notes_text") or ""),
        tech_stack=tech_stack,
        timeline_text=str(row.get("timeline_text") or ""),
        payment_terms=str(row.get("payment_terms") or ""),
        line_items_text=documents[0].line_items_text if documents else "",
        exclusions_text=str(row.get("exclusions_text") or ""),
        closing_note=str(row.get("closing_note") or ""),
        sections_json=str(row.get("sections_json") or ""),
        amount_ngn=int(row.get("amount_ngn") or 0),
        deposit_percent=int(row.get("deposit_percent") or 50),
        source="supabase",
        documents=documents,
        latest_document=latest,
        source_entry_id=str(row.get("source_entry_id") or ""),
        source_kind=str(row.get("source_kind") or "manual"),
        source_lead_id=str(row.get("source_lead_id") or ""),
    )


def _load_supabase_deals(*, include_source_lead: bool = True) -> tuple[AdminDeal, ...]:
    columns = (
        "id,client_name,client_email,client_phone,company,project_title,service_type,stage,summary,"
        "background_text,scope_notes,option_notes_text,tech_stack,timeline_text,payment_terms,exclusions_text,closing_note,"
        "sections_json,source_kind,source_entry_id,amount_ngn,deposit_percent,updated_at,"
        "client_documents(id,kind,status,title,document_number,public_token,total_amount,valid_until,due_date,updated_at,line_items,payment_account_id,summary,payment_terms,sections_json)"
    )
    if include_source_lead:
        columns = columns.replace("source_entry_id,amount_ngn", "source_entry_id,source_lead_id,amount_ngn")
    try:
        rows = _rest_request("GET", "client_deals", params={"select": columns, "order": "updated_at.desc"})
    except HTTPError as exc:
        if include_source_lead and exc.code == 400:
            return _load_supabase_deals(include_source_lead=False)
        raise
    if not isinstance(rows, list):
        return ()
    return tuple(_deal_from_supabase(row) for row in rows)


def _load_local_deals() -> tuple[AdminDeal, ...]:
    return LOCAL_DEALS


def _load_deals() -> tuple[AdminDeal, ...]:
    if supabase_is_configured() and service_role_is_configured():
        try:
            items = _load_supabase_deals()
            if items:
                return items
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
            pass
    return _load_local_deals()


def list_deals(
    *,
    stage: str = "all",
    document_kind: str = "all",
    document_status: str = "all",
    search: str = "",
) -> tuple[AdminDeal, ...]:
    items = _load_deals()
    if stage != "all":
        items = tuple(item for item in items if item.stage == stage)
    if document_kind != "all" or document_status != "all":
        items = tuple(
            item
            for item in items
            if any(
                (document_kind == "all" or document.kind == document_kind)
                and (document_status == "all" or document.status == document_status)
                for document in item.documents
            )
        )
    if search.strip():
        query = search.strip().lower()
        items = tuple(
            item
            for item in items
            if query in item.client_name.lower()
            or query in item.company.lower()
            or query in item.client_email.lower()
            or query in item.project_title.lower()
            or query in item.summary.lower()
            or any(
                query in document.title.lower()
                or query in document.document_number.lower()
                or query in document.status.lower()
                for document in item.documents
            )
        )
    return items


def get_deal(deal_id: str) -> AdminDeal | None:
    for item in _load_deals():
        if item.deal_id == deal_id:
            return item
    return None


def get_deal_by_document_id(document_id: str) -> AdminDeal | None:
    """Reverse-lookup a deal from a document_id — used for email dispatch."""
    for deal in _load_deals():
        for doc in deal.documents:
            if doc.document_id == document_id:
                return deal
    # Fallback: try Supabase if configured
    if service_role_is_configured():
        try:
            rows = _rest_request(
                "GET",
                "client_documents",
                params={"select": "deal_id", "id": f"eq.{document_id}", "limit": "1"},
            )
            if isinstance(rows, list) and rows:
                return get_deal(str(rows[0].get("deal_id") or ""))
        except Exception:  # noqa: BLE001
            pass
    return None


def get_document_by_token(token: str) -> tuple[AdminDeal | None, DealDocument | None]:
    for deal in _load_deals():
        for document in deal.documents:
            if document.public_token == token:
                return deal, document
    return None, None


def list_document_responses(document_id: str) -> tuple[ClientDocumentResponse, ...]:
    if not document_id.strip():
        return ()
    if not service_role_is_configured():
        return ()
    try:
        rows = _rest_request(
            "GET",
            "client_document_responses",
            params={
                "select": "id,action,comment,responder_name,created_at",
                "document_id": f"eq.{document_id}",
                "order": "created_at.desc",
            },
        )
    except (HTTPError, URLError, TimeoutError, ValueError):
        return ()
    if not isinstance(rows, list):
        return ()
    return tuple(
        ClientDocumentResponse(
            response_id=str(row.get("id") or ""),
            action=str(row.get("action") or ""),
            comment=str(row.get("comment") or ""),
            responder_name=str(row.get("responder_name") or ""),
            created_at=str(row.get("created_at") or "")[:16].replace("T", " "),
        )
        for row in rows
    )


def get_deal_workspace_summary() -> DealWorkspaceSummary:
    items = _load_deals()
    documents = [document for item in items for document in item.documents]
    source = items[0].source.title() if items else "Local"
    return DealWorkspaceSummary(
        total=len(items),
        proposals=sum(1 for document in documents if document.kind == "proposal"),
        quotes=sum(1 for document in documents if document.kind == "quote"),
        invoices=sum(1 for document in documents if document.kind == "invoice"),
        source=source,
    )


def _parse_tech_stack(raw: str) -> list[str]:
    return [part.strip() for part in raw.replace("\n", ",").split(",") if part.strip()]


def _validate_sections_json(raw: str) -> str:
    """Normalize sections JSON before persistence."""
    return serialize_document_sections(raw)


def _parse_line_items(raw: str) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split("|")]
        label = parts[0] if len(parts) > 0 else ""
        description = parts[1] if len(parts) > 1 else ""
        quantity_text = parts[2] if len(parts) > 2 else "1"
        price_text = parts[3] if len(parts) > 3 else "0"
        try:
            quantity = max(1, int(quantity_text or "1"))
        except ValueError:
            quantity = 1
        try:
            unit_price = max(0, int(float(price_text or "0")))
        except ValueError:
            unit_price = 0
        if label:
            items.append(
                {
                    "label": label,
                    "description": description,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "line_total": quantity * unit_price,
                }
            )
    return items


def _generate_document_number(kind: str, deal_id: str) -> str:
    prefix = {"proposal": "PRO", "quote": "QUO", "invoice": "INV"}.get(kind, "DOC")
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d}-{deal_id.replace('-', '').upper()[:4]}"


def _generate_public_token(kind: str, deal_id: str) -> str:
    return f"{kind[:3]}-{deal_id.replace('-', '')[:6]}-{secrets.token_urlsafe(8)}".lower()


def _document_is_expired(document: DealDocument) -> bool:
    if not document.valid_until:
        return False
    try:
        return datetime.strptime(document.valid_until, "%Y-%m-%d").date() < date.today()
    except ValueError:
        return False


def save_document_response(
    *,
    token: str,
    action: str,
    responder_name: str,
    responder_email: str,
    comment: str,
    selected_package: str = "",
) -> tuple[bool, str, str]:
    deal, document = get_document_by_token(token)
    if not deal or not document:
        return False, "danger", "This document link is not valid anymore."
    if action not in {"accepted", "rejected", "commented", "payment_submitted"}:
        return False, "warning", "Choose a valid response action."
    if action == "accepted" and document.kind in {"proposal", "quote"} and _document_is_expired(document):
        return False, "warning", "This document has expired, so acceptance is no longer available. Please request a refreshed copy."
    if action in {"accepted", "rejected"} and document.kind in {"proposal", "quote"} and document.status not in {"sent", "draft"}:
        return False, "warning", f"This document is already {document.status} and no longer open for decision."
    if action == "payment_submitted" and document.kind != "invoice":
        return False, "warning", "Payment confirmation is only available for invoices."
    if action == "payment_submitted" and document.status == "paid":
        return False, "info", "This invoice is already marked as paid."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so client responses cannot be recorded from this environment."
    if action in {"accepted", "rejected", "payment_submitted"}:
        prior = list_document_responses(document.document_id)
        if any(response.action == action for response in prior):
            return False, "info", "This response has already been recorded. You do not need to submit it again."
    if action in {"accepted", "rejected", "commented", "payment_submitted"}:
        if not responder_name.strip() or len(responder_name.strip()) > 120:
            return False, "warning", "Enter your name using no more than 120 characters."
        if len(responder_email.strip()) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", responder_email.strip()):
            return False, "warning", "Enter a valid email address using no more than 254 characters."
        if len(comment.strip()) > 4000:
            return False, "warning", "Keep your comment under 4,000 characters."

    # Prepend selected package to comment so it's clearly visible in response history
    comment_body = comment.strip()
    if selected_package and selected_package.strip():
        pkg_prefix = f"✅ Selected: {selected_package.strip()}"
        comment_body = f"{pkg_prefix}\n\n{comment_body}" if comment_body else pkg_prefix

    payload = {
        "document_id": document.document_id,
        "action": action,
        "responder_name": responder_name.strip(),
        "responder_email": responder_email.strip(),
        "comment": comment_body,
    }
    try:
        _rest_request("POST", "client_document_responses", payload=payload, prefer="return=representation")
        if action in {"accepted", "rejected"} and document.kind in {"proposal", "quote"}:
            _rest_request(
                "PATCH",
                "client_documents",
                params={"id": f"eq.{document.document_id}"},
                payload={"status": action},
                prefer="return=minimal",
            )
        if action == "payment_submitted" and document.kind == "invoice":
            _rest_request(
                "PATCH",
                "client_deals",
                params={"id": f"eq.{deal.deal_id}"},
                payload={"stage": "invoiced"},
                prefer="return=minimal",
            )
        record_audit_event(
            action=f"public_document_{action}",
            target_type="client_document",
            target_id=document.document_id,
            actor_email=responder_email,
            detail=f"{document.kind}: {deal.project_title}"[:1000],
        )
        messages = {
            "accepted": "The document has been marked as accepted. You can follow up from the admin dashboard.",
            "rejected": "The rejection note has been recorded.",
            "commented": "The comment has been saved.",
            "payment_submitted": "The payment confirmation has been sent. It will still need to be confirmed from the admin dashboard.",
        }
        try:
            # — Notify admin
            email_svc.notify_document_response(
                client_name=responder_name.strip(),
                client_email=responder_email.strip(),
                action=action,
                document_kind=document.kind,
                project_title=deal.project_title,
                comment=comment.strip(),
                deal_id=deal.deal_id,
            )
            # — Confirm to client
            email_svc.send_response_confirmation_to_client(
                client_name=responder_name.strip(),
                client_email=responder_email.strip(),
                action=action,
                document_kind=document.kind,
                project_title=deal.project_title,
            )
        except Exception as exc:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Failed to dispatch document response emails: %s", exc)

        return True, "success", messages[action]
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the document response. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to save the document response. {exc}"


def update_document_status(
    *,
    deal_id: str,
    document_id: str,
    document_kind: str,
    status: str,
) -> tuple[bool, str, str]:
    if not deal_id.strip() or not document_id.strip():
        return False, "warning", "A valid deal document is required before updating workflow state."
    if document_kind not in {"proposal", "quote", "invoice"}:
        return False, "warning", "Choose a valid document type before updating workflow state."
    if status not in {"draft", "sent", "accepted", "paid", "expired"}:
        return False, "warning", "Choose a valid document status before updating workflow state."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so document workflow updates cannot be saved from this environment."

    deal_stage = None
    if status == "sent":
        deal_stage = {
            "proposal": "proposal",
            "quote": "quoted",
            "invoice": "invoiced",
        }.get(document_kind)
    elif status == "paid" and document_kind == "invoice":
        deal_stage = "paid"

    try:
        _rest_request(
            "PATCH",
            "client_documents",
            params={"id": f"eq.{document_id}"},
            payload={"status": status},
            prefer="return=minimal",
        )
        if deal_stage:
            _rest_request(
                "PATCH",
                "client_deals",
                params={"id": f"eq.{deal_id}"},
                payload={"stage": deal_stage},
                prefer="return=minimal",
            )
        messages = {
            "sent": "The document is now marked as sent and the deal stage has been advanced.",
            "paid": "The invoice is now marked as paid and the deal has been moved to the paid stage.",
            "accepted": "The document is now marked as accepted.",
            "expired": "The document is now marked as expired.",
            "draft": "The document is now back in draft.",
        }
        # — When admin marks sent, email the client their document link
        if status == "sent":
            try:
                deal = get_deal_by_document_id(document_id)
                document_obj = next((d for d in deal.documents if d.document_id == document_id), None) if deal else None
                if deal and document_obj and document_obj.public_token:
                    from app.config import settings as _s
                    doc_url = f"{_s.base_url.rstrip('/')}/documents/{document_obj.public_token}"
                    email_svc.send_document_link_to_client(
                        client_name=deal.client_name,
                        client_email=deal.client_email,
                        document_kind=document_kind,
                        project_title=deal.project_title,
                        document_url=doc_url,
                        valid_until=document_obj.valid_until or "",
                    )
            except Exception as exc:  # noqa: BLE001 — email is best-effort
                import logging
                logging.getLogger(__name__).warning("Failed to dispatch email link to client: %s", exc)
        record_audit_event(action=f"document_marked_{status}", target_type="client_document", target_id=document_id, detail=document_kind)
        return True, "success", messages.get(status, "The document workflow state has been updated.")
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the document workflow update. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to update the document workflow. {exc}"


def reset_document_with_responses(*, deal_id: str, document_id: str, document_kind: str) -> tuple[bool, str, str]:
    """Reset a document to 'sent' status and delete all client responses.

    This allows the client to respond again as if the document was just sent.
    """
    if not deal_id.strip() or not document_id.strip():
        return False, "warning", "A valid deal document is required before resetting."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so document reset cannot be performed."

    try:
        # Delete all client responses for this document
        _rest_request(
            "DELETE",
            "client_document_responses",
            params={"document_id": f"eq.{document_id}"},
            prefer="return=minimal",
        )
        # Reset document status to sent
        success, tone, message = update_document_status(
            deal_id=deal_id,
            document_id=document_id,
            document_kind=document_kind,
            status="sent",
        )
        if success:
            record_audit_event(
                action="document_reset_to_sent",
                target_type="client_document",
                target_id=document_id,
                detail=f"Deleted responses and reset to sent. Kind: {document_kind}",
            )
            return True, "success", "The document has been reset to 'sent' status and all client responses have been cleared. The client can now respond again."
        return success, tone, message
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the reset operation. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to reset the document. {exc}"


def revoke_document_link(*, deal_id: str, document_id: str) -> tuple[bool, str, str]:
    if not deal_id.strip() or not document_id.strip():
        return False, "warning", "Choose a valid document before revoking its link."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so document links cannot be revoked."
    try:
        _rest_request(
            "PATCH",
            "client_documents",
            params={"id": f"eq.{document_id}"},
            payload={"public_token": "", "status": "expired", "revoked_at": datetime.now(timezone.utc).isoformat()},
            prefer="return=minimal",
        )
        record_audit_event(action="document_link_revoked", target_type="client_document", target_id=document_id, detail=deal_id)
        return True, "success", "The client link has been revoked. The old URL will no longer resolve."
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the revoke request. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to revoke the document link. {exc}"


def regenerate_document_link(*, deal_id: str, document_id: str, document_kind: str) -> tuple[bool, str, str]:
    if not deal_id.strip() or not document_id.strip():
        return False, "warning", "Choose a valid document before regenerating its link."
    if document_kind not in {"proposal", "quote", "invoice"}:
        return False, "warning", "Choose a valid document type before regenerating its link."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so document links cannot be regenerated."
    token = _generate_public_token(document_kind, deal_id)
    try:
        # Read the current version_number so we can increment it correctly
        current_rows = _rest_request(
            "GET",
            "client_documents",
            params={"select": "version_number", "id": f"eq.{document_id}", "limit": "1"},
        )
        current_version = 1
        if isinstance(current_rows, list) and current_rows:
            current_version = int(current_rows[0].get("version_number") or 1)
        new_version = current_version + 1

        _rest_request(
            "PATCH",
            "client_documents",
            params={"id": f"eq.{document_id}"},
            payload={"public_token": token, "status": "draft", "version_number": new_version, "revoked_at": None},
            prefer="return=minimal",
        )
        record_audit_event(action="document_link_regenerated", target_type="client_document", target_id=document_id, detail=token)
        return True, "success", f"A fresh client link has been generated (v{new_version}). Mark sent when you are ready to email or share it."
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the link regeneration. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to regenerate the document link. {exc}"


def resend_document_link(*, document_id: str, document_kind: str) -> tuple[bool, str, str]:
    if not document_id.strip():
        return False, "warning", "Choose a valid document before resending its link."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so document links cannot be resent."
    deal = get_deal_by_document_id(document_id)
    document = next((item for item in deal.documents if item.document_id == document_id), None) if deal else None
    if not deal or not document:
        return False, "warning", "The document could not be found."
    if not document.public_token:
        return False, "warning", "Generate a client link before resending this document."
    if not deal.client_email:
        return False, "warning", "Add a client email before resending this document."
    if not settings.email_enabled:
        doc_url = f"{settings.base_url.rstrip('/')}/documents/{document.public_token}"
        return True, "info", f"Email not configured. Copy this link and share it manually: {doc_url}"
    try:
        email_svc.send_document_link_to_client(
            client_name=deal.client_name,
            client_email=deal.client_email,
            document_kind=document_kind,
            project_title=deal.project_title,
            document_url=f"{settings.base_url.rstrip('/')}/documents/{document.public_token}",
            valid_until=document.valid_until or "",
        )
        _rest_request(
            "PATCH",
            "client_documents",
            params={"id": f"eq.{document_id}"},
            payload={"last_sent_at": datetime.now(timezone.utc).isoformat(), "status": "sent"},
            prefer="return=minimal",
        )
        record_audit_event(action="document_link_resent", target_type="client_document", target_id=document_id, detail=deal.client_email)
        return True, "success", "The client document link has been resent."
    except Exception as exc:  # noqa: BLE001
        return False, "danger", f"Could not resend the document link. {exc}"


def save_deal_document(
    *,
    deal_id: str,
    client_name: str,
    client_email: str,
    client_phone: str,
    company: str,
    project_title: str,
    service_type: str,
    stage: str,
    document_kind: str,
    document_status: str,
    document_title: str,
    summary: str,
    background_text: str,
    scope_notes: str,
    option_notes_text: str,
    tech_stack: str,
    timeline_text: str,
    payment_terms: str,
    line_items: str,
    exclusions_text: str,
    closing_note: str,
    sections_json: str,
    payment_account_id: str,
    amount_ngn: str,
    deposit_percent: str,
    valid_until: str,
    due_date: str,
    invoice_payment_terms: str = "",
    source_submission_id: str = "",
    source_submission_kind: str = "",
    source_lead_id: str = "",
) -> DealSaveResult:
    if not client_name.strip() or not client_email.strip() or not project_title.strip() or not document_title.strip():
        return DealSaveResult(
            success=False,
            tone="warning",
            message="Client name, client email, project title, and document title are required before saving.",
            source="Validation",
        )

    if stage not in {"lead", "proposal", "quoted", "invoiced", "paid", "delivered"}:
        return DealSaveResult(False, "warning", "Choose a valid pipeline stage.", "Validation")
    if document_kind not in {"proposal", "quote", "invoice"}:
        return DealSaveResult(False, "warning", "Choose a valid document type.", "Validation")
    if document_status not in {"draft", "sent", "accepted", "paid", "expired"}:
        return DealSaveResult(False, "warning", "Choose a valid document status.", "Validation")
    if document_kind == "invoice" and len(invoice_payment_terms.strip()) > 600:
        return DealSaveResult(False, "warning", "Keep invoice terms and installment notes within 600 characters so the invoice stays concise.", "Validation")

    try:
        amount_value = max(0, int(amount_ngn or "0"))
        deposit_value = max(0, min(100, int(deposit_percent or "50")))
    except ValueError:
        return DealSaveResult(False, "warning", "Amount and deposit percentage must be whole numbers.", "Validation")

    if not service_role_is_configured():
        return DealSaveResult(
            success=False,
            tone="info",
            message="Supabase write path is not configured yet. Add SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to enable saving.",
            source="Local seed data",
            deal_id=deal_id or None,
        )

    parsed_line_items = _parse_line_items(line_items)
    normalized_sections = _validate_sections_json(sections_json)
    subtotal = sum(int(item["line_total"]) for item in parsed_line_items) or amount_value
    total_amount = subtotal
    deal_payload = {
        "client_name": client_name.strip(),
        "client_email": client_email.strip(),
        "client_phone": client_phone.strip(),
        "company": company.strip(),
        "project_title": project_title.strip(),
        "service_type": service_type.strip() or "custom-build",
        "stage": stage,
        "summary": summary.strip(),
        "background_text": background_text.strip(),
        "scope_notes": scope_notes.strip(),
        "option_notes_text": option_notes_text.strip(),
        "tech_stack": _parse_tech_stack(tech_stack),
        "timeline_text": timeline_text.strip(),
        "payment_terms": payment_terms.strip(),
        "exclusions_text": exclusions_text.strip(),
        "closing_note": closing_note.strip(),
        "sections_json": normalized_sections,
        "amount_ngn": amount_value,
        "deposit_percent": deposit_value,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if source_submission_id.strip():
        if source_submission_kind not in {"contact", "booking"}:
            return DealSaveResult(False, "warning", "Choose a valid source inquiry type.", "Validation")
        deal_payload["source_kind"] = source_submission_kind
        deal_payload["source_entry_id"] = source_submission_id.strip()
    if source_lead_id.strip():
        try:
            UUID(source_lead_id.strip())
        except (ValueError, TypeError, AttributeError):
            return DealSaveResult(False, "warning", "Invalid source lead identifier.", "Validation")
        deal_payload["source_lead_id"] = source_lead_id.strip()

    try:
        saved_deal_id = deal_id.strip()
        def write_deal_row():
            if saved_deal_id:
                return _rest_request(
                    "PATCH", "client_deals", params={"id": f"eq.{saved_deal_id}"},
                    payload=deal_payload, prefer="return=representation",
                )
            return _rest_request("POST", "client_deals", payload=deal_payload, prefer="return=representation")

        try:
            rows = write_deal_row()
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="ignore")
            missing_backlink_column = "source_lead_id" in details and ("column" in details.lower() or "schema cache" in details.lower())
            if "source_lead_id" not in deal_payload or exc.code != 400 or not missing_backlink_column:
                raise
            # Keep deal creation available while the additive backlink migration is pending.
            deal_payload.pop("source_lead_id", None)
            rows = write_deal_row()
        row = rows[0] if isinstance(rows, list) and rows else None
        if not row or "id" not in row:
            return DealSaveResult(False, "danger", "Supabase did not return the saved deal record.", "Supabase")
        saved_deal_id = str(row["id"])

        existing_rows = _rest_request(
            "GET",
            "client_documents",
            params={
                "select": "id,document_number,public_token",
                "deal_id": f"eq.{saved_deal_id}",
                "kind": f"eq.{document_kind}",
                "limit": "1",
            },
        )
        existing = existing_rows[0] if isinstance(existing_rows, list) and existing_rows else None
        document_number = str(existing.get("document_number") or _generate_document_number(document_kind, saved_deal_id)) if existing else _generate_document_number(document_kind, saved_deal_id)
        public_token = str(existing.get("public_token") or _generate_public_token(document_kind, saved_deal_id)) if existing else _generate_public_token(document_kind, saved_deal_id)
        document_payload = {
            "deal_id": saved_deal_id,
            "kind": document_kind,
            "status": document_status,
            "document_number": document_number,
            "public_token": public_token,
            "title": document_title.strip(),
            "summary": summary.strip(),
            "sections_json": normalized_sections,
            "timeline_text": timeline_text.strip(),
            # Deal-level terms belong to proposals and quotes. Invoices carry
            # only their own optional payment note/installment schedule.
            "payment_terms": (invoice_payment_terms if document_kind == "invoice" else payment_terms).strip(),
            "line_items": parsed_line_items,
            "subtotal": subtotal,
            "tax_amount": 0,
            "total_amount": total_amount,
            "valid_until": valid_until.strip() or None,
            "due_date": due_date.strip() or None,
            "payment_account_id": payment_account_id.strip() or None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        if existing and existing.get("id"):
            _rest_request(
                "PATCH",
                "client_documents",
                params={"id": f"eq.{existing['id']}"},
                payload=document_payload,
                prefer="return=representation",
            )
        else:
            _rest_request(
                "POST",
                "client_documents",
                params={"on_conflict": "deal_id,kind"},
                payload=document_payload,
                prefer="resolution=merge-duplicates,return=representation",
            )

        action = "updated" if deal_id.strip() else "created"
        return DealSaveResult(
            success=True,
            tone="success",
            message=f"{document_kind.title()} draft {action}. The deal is now tracked in the {stage.replace('-', ' ')} stage.",
            source="Supabase",
            deal_id=saved_deal_id,
        )
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return DealSaveResult(False, "danger", f"Supabase rejected the deal save request. {details or exc.reason}", "Supabase", deal_id=deal_id or None)
    except (URLError, TimeoutError, ValueError) as exc:
        return DealSaveResult(False, "danger", f"Could not reach Supabase to save the client pipeline record. {exc}", "Supabase", deal_id=deal_id or None)


def delete_deal(deal_id: str) -> tuple[bool, str, str]:
    """Permanently delete a deal and its documents from Supabase."""
    if not deal_id.strip():
        return False, "warning", "Choose a valid deal before deleting."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so deals cannot be deleted."
    try:
        _rest_request("DELETE", "client_deals", params={"id": f"eq.{deal_id}"})
        record_audit_event(action="deal_deleted", target_type="client_deal", target_id=deal_id)
        return True, "success", "The deal has been permanently deleted."
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the delete request. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to delete the deal. {exc}"


def delete_deal_document(*, deal_id: str, document_id: str) -> tuple[bool, str, str]:
    """Permanently delete one client document without deleting its project workspace."""
    if not deal_id.strip() or not document_id.strip():
        return False, "warning", "Choose a valid document before deleting."
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet, so documents cannot be deleted."
    try:
        rows = _rest_request(
            "DELETE",
            "client_documents",
            params={"id": f"eq.{document_id}", "deal_id": f"eq.{deal_id}", "select": "id"},
            prefer="return=representation",
        )
        if isinstance(rows, list) and not rows:
            return False, "warning", "The document was not found or may already have been deleted."
        record_audit_event(action="client_document_deleted", target_type="client_document", target_id=document_id, detail=deal_id)
        return True, "success", "The document has been permanently deleted."
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the document delete request. {details or exc.reason}"
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to delete the document. {exc}"


def get_deal_with_documents(deal_id: str) -> AdminDeal | None:
    """Fetch a deal with full document content for the detail page.

    Unlike get_deal() which reads from the cached _load_deals(), this function
    makes a fresh Supabase call to get the latest document content including
    sections_json and line_items — ensuring the admin sees exactly what clients see.
    """
    if not deal_id.strip():
        return None
    if not (supabase_is_configured() and service_role_is_configured()):
        return get_deal(deal_id)
    try:
        detail_select = (
            "id,client_name,client_email,client_phone,company,project_title,service_type,stage,summary,"
            "background_text,scope_notes,option_notes_text,tech_stack,timeline_text,payment_terms,exclusions_text,closing_note,"
            "sections_json,source_lead_id,amount_ngn,deposit_percent,updated_at,"
            "client_documents(id,kind,status,title,document_number,public_token,total_amount,valid_until,due_date,updated_at,line_items,payment_account_id,summary,payment_terms,sections_json)"
        )
        try:
            rows = _rest_request("GET", "client_deals", params={"select": detail_select, "id": f"eq.{deal_id}", "limit": "1"})
        except HTTPError as exc:
            if exc.code != 400:
                raise
            rows = _rest_request("GET", "client_deals", params={"select": detail_select.replace("source_lead_id,", ""), "id": f"eq.{deal_id}", "limit": "1"})
        if isinstance(rows, list) and rows:
            return _deal_from_supabase(rows[0])
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, TypeError):
        pass
    return get_deal(deal_id)


def get_document_with_responses(document_id: str) -> tuple[DealDocument | None, tuple[ClientDocumentResponse, ...]]:
    """Fetch a single document with all its responses for the detail page timeline."""
    responses = list_document_responses(document_id)
    # Find the document in the deal cache
    for deal in _load_deals():
        for doc in deal.documents:
            if doc.document_id == document_id:
                return doc, responses
    return None, responses


def generate_next_document(
    *,
    deal_id: str,
    from_kind: str,
    to_kind: str,
    package_name: str = "",
    package_amount: str = "0",
) -> tuple[bool, str, str, str]:
    """Generate the next document in the workflow from the accepted previous one.

    When package_name is provided, only include line items belonging to that
    package and use the package-specific amount instead of the deal total.

    Returns (success, tone, message, new_document_id).
    """
    if not deal_id.strip():
        return False, "warning", "A valid deal is required.", ""
    if from_kind not in {"proposal", "quote", "invoice"} or to_kind not in {"quote", "invoice"}:
        return False, "warning", "Invalid document generation workflow.", ""
    if not service_role_is_configured():
        return False, "info", "Supabase write path is not configured yet.", ""

    deal = get_deal_with_documents(deal_id)
    if not deal:
        return False, "warning", "Deal not found.", ""

    source_doc = None
    for doc in deal.documents:
        if doc.kind == from_kind:
            source_doc = doc
            break
    if not source_doc:
        return False, "warning", f"No {from_kind} found in this deal.", ""
    if source_doc.status not in {"accepted", "paid"}:
        return False, "warning", f"The {from_kind} must be accepted before generating a {to_kind}.", ""

    # Package-aware filtering
    import re
    raw_items = _parse_line_items(source_doc.line_items_text) if source_doc.line_items_text else []

    if package_name and package_name.strip():
        # Filter items belonging to this package
        filtered_items = []
        for item in raw_items:
            label = str(item.get("label") or "")
            match = re.match(rf"^{re.escape(package_name)}\s*[-:\s]", label, re.IGNORECASE)
            if match:
                # Strip the package prefix from the label
                clean_label = label[match.end():].strip()
                filtered_items.append({
                    "label": clean_label,
                    "description": item.get("description", ""),
                    "quantity": item.get("quantity", 1),
                    "unit_price": item.get("unit_price", 0),
                })
        line_items_for_payload = filtered_items
        # Use package-specific amount
        try:
            amount = int(float(package_amount or "0"))
        except ValueError:
            amount = deal.amount_ngn
    else:
        line_items_for_payload = [
            {"label": item.get("label", ""), "description": item.get("description", ""),
             "quantity": item.get("quantity", 1), "unit_price": item.get("unit_price", 0)}
            for item in raw_items
        ]
        amount = source_doc.total_amount or deal.amount_ngn

    # Build new document from source data
    deposit = deal.deposit_percent
    if to_kind == "invoice":
        total = int(amount * deposit / 100)
        title = f"Invoice — Commitment Fee ({deposit}%)"
    else:
        total = amount
        pkg_suffix = f" ({package_name})" if package_name and package_name.strip() else ""
        title = f"Quotation — {deal.project_title}{pkg_suffix}"

    token = _generate_public_token(to_kind, deal_id)
    doc_number = _generate_document_number(to_kind, deal_id)

    payload = {
        "deal_id": deal_id,
        "kind": to_kind,
        "status": "draft",
        "document_number": doc_number,
        "public_token": token,
        "title": title,
        "summary": source_doc.summary,
        "sections_json": "",  # Quotes/invoices don't carry narrative sections
        "timeline_text": deal.timeline_text,
        "payment_terms": "" if to_kind == "invoice" else deal.payment_terms,
        "line_items": line_items_for_payload,
        "subtotal": total,
        "tax_amount": 0,
        "total_amount": total,
        "valid_until": source_doc.valid_until or None,
        "due_date": source_doc.due_date or None,
        "payment_account_id": source_doc.payment_account_id or None,
    }

    try:
        result = _rest_request(
            "POST",
            "client_documents",
            payload=payload,
            prefer="return=representation",
        )
        new_id = ""
        if isinstance(result, list) and result:
            new_id = str(result[0].get("id") or "")
        record_audit_event(
            action=f"document_generated_{to_kind}",
            target_type="client_deal",
            target_id=deal_id,
            detail=f"From {from_kind} ({source_doc.document_id})",
        )
        return True, "success", f"{to_kind.title()} draft created. Review and publish when ready.", new_id
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        return False, "danger", f"Supabase rejected the document generation. {details or exc.reason}", ""
    except (URLError, TimeoutError, ValueError) as exc:
        return False, "danger", f"Could not reach Supabase to generate the document. {exc}", ""


def save_quick_document(
    *,
    client_name: str,
    client_email: str,
    client_phone: str,
    company: str,
    project_title: str,
    document_kind: str,
    document_status: str,
    document_title: str,
    summary: str,
    line_items: str,
    payment_terms: str,
    payment_account_id: str,
    amount_ngn: str,
    deposit_percent: str,
    valid_until: str,
    due_date: str,
    invoice_payment_terms: str = "",
    source_submission_id: str = "",
    source_submission_kind: str = "",
    source_lead_id: str = "",
) -> DealSaveResult:
    """Create a proposal, quote, or invoice without requiring a full pipeline workflow."""

    if source_submission_id.strip() and source_submission_kind not in {"contact", "booking"}:
        return DealSaveResult(False, "warning", "Choose a valid source inquiry type.", "Validation")

    stage = {
        "proposal": "proposal",
        "quote": "quoted",
        "invoice": "invoiced",
    }.get(document_kind, "lead")
    clean_summary = summary.strip() or f"{document_kind.title()} for {project_title.strip()}."
    clean_line_items = line_items.strip()
    if not clean_line_items and amount_ngn.strip():
        clean_line_items = f"{project_title.strip() or document_title.strip()} | {clean_summary} | 1 | {amount_ngn.strip()}"

    result = save_deal_document(
        deal_id="",
        client_name=client_name,
        client_email=client_email,
        client_phone=client_phone,
        company=company,
        project_title=project_title,
        service_type="quick-document",
        stage=stage,
        document_kind=document_kind,
        document_status=document_status,
        document_title=document_title,
        summary=clean_summary,
        background_text=clean_summary,
        scope_notes=clean_summary,
        option_notes_text="",
        tech_stack="",
        timeline_text="",
        payment_terms="" if document_kind == "invoice" else payment_terms,
        line_items=clean_line_items,
        exclusions_text="",
        closing_note="Thank you for reviewing this document. Please use the client link to respond or confirm next steps.",
        sections_json="",
        payment_account_id=payment_account_id,
        amount_ngn=amount_ngn,
        deposit_percent=deposit_percent,
        valid_until=valid_until,
        due_date=due_date,
        invoice_payment_terms=invoice_payment_terms,
        source_submission_id=source_submission_id,
        source_submission_kind=source_submission_kind,
        source_lead_id=source_lead_id,
    )
    return result
