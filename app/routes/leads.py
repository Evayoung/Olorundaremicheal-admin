"""Signal Hunter Lead Generator routes."""

from __future__ import annotations

from uuid import UUID
from typing import Any

from fasthtml.common import Button, Div, Form, Input, P, Textarea
from starlette.responses import RedirectResponse, Response

from app.infrastructure.ai_draft_repository import generate_lead_outreach
from app.infrastructure.lead_hunt_service import run_signal_hunt
from app.infrastructure.lead_repository import (
    create_manual_lead,
    delete_lead,
    get_lead,
    log_lead_outreach,
    refresh_lead_signals,
    update_lead_status,
    upsert_hunted_leads,
)
from app.presentation.page_helpers import loading_action_button, status_alert, toast_fragment
from app.presentation.pages.leads import lead_detail_page, leads_workspace_page
from app.security import csrf_token_context


def _valid_lead_id(value: str) -> bool:
    try:
        UUID(value)
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def setup_lead_routes(app: Any) -> None:
    @app.get("/leads")
    def leads_workspace(status: str = "all", source: str = "all", search: str = "", message: str = "", tone: str = "info") -> Any:
        return leads_workspace_page(status=status, source=source, search=search, message=message, tone=tone)

    @app.get("/leads/{lead_id}")
    def lead_detail(lead_id: str, message: str = "", tone: str = "info") -> Any:
        return lead_detail_page(lead_id, message=message, tone=tone)

    @app.post("/leads/hunt")
    def leads_hunt(session, source_type: str = "remotive", query: str = "python", location: str = "") -> Any:
        ok, msg, found = run_signal_hunt(source_type, query=query, location=location, limit=12)
        if not ok:
            return status_alert("Hunt could not complete", msg, "warning")
        saved_ok, save_msg, inserted = upsert_hunted_leads(found, actor_email=session.get("admin_login_email", ""))
        if not saved_ok:
            return status_alert("Hunt fetched, save failed", save_msg, "warning")
        return (
            Response("", status_code=200, headers={"HX-Refresh": "true"}),
            toast_fragment("Signal hunt complete", f"{msg} ({inserted} new saved)"),
        )

    @app.post("/leads/create")
    def leads_create(
        session,
        business_name: str = "",
        contact_name: str = "",
        email: str = "",
        phone: str = "",
        website: str = "",
        location: str = "",
        category: str = "",
        notes: str = "",
    ) -> Any:
        ok, msg, item = create_manual_lead(
            business_name=business_name,
            contact_name=contact_name,
            email=email,
            phone=phone,
            website=website,
            location=location,
            category=category,
            notes=notes,
            actor_email=session.get("admin_login_email", ""),
        )
        if ok and item:
            return Response("", status_code=200, headers={"HX-Redirect": f"/leads/{item['id']}"})
        return status_alert("Lead not saved", msg, "warning")

    @app.post("/leads/{lead_id}/analyze")
    def lead_analyze(lead_id: str) -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Scan failed", "Invalid lead identifier.", "warning")
        ok, msg = refresh_lead_signals(lead_id)
        if ok:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Website scanned", msg),
            )
        return status_alert("Scan failed", msg, "warning")

    @app.post("/leads/{lead_id}/status")
    def lead_status_update(lead_id: str, status: str = "new", notes: str = "") -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Update failed", "Invalid lead identifier.", "warning")
        ok, msg = update_lead_status(lead_id, status, notes=notes)
        if ok:
            return (
                status_alert("Lead updated", msg, "success"),
                toast_fragment("Lead updated", msg),
            )
        return status_alert("Update failed", msg, "warning")

    @app.post("/leads/{lead_id}/outreach")
    def lead_outreach_generate(session, lead_id: str, channel: str = "whatsapp") -> Any:
        if not _valid_lead_id(lead_id) or channel not in {"whatsapp", "email"}:
            return status_alert("Outreach not generated", "Choose a valid lead and channel.", "warning")
        lead = get_lead(lead_id)
        if not lead:
            return status_alert("Lead not found", "Could not load lead.", "warning")
        res = generate_lead_outreach(lead=lead, channel=channel, actor_email=session.get("admin_login_email", ""))
        if not res.success:
            return status_alert("Outreach not generated", res.message, res.tone)
        return Div(
            status_alert("Outreach draft ready", "Review, edit if needed, copy, or log as sent.", "success"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Input(type="hidden", name="channel", value=channel),
                Textarea(res.draft, name="message", rows=6, cls="form-control admin-form-control mt-2", id="lead-outreach-draft"),
                Div(
                    Button(
                        "Copy Message",
                        type="button",
                        cls="btn btn-sm admin-muted-btn",
                        onclick="navigator.clipboard.writeText(document.getElementById('lead-outreach-draft').value).then(() => this.textContent = 'Copied!').catch(() => alert('Copy failed; select and copy the message manually.'))",
                    ),
                    loading_action_button("Log as Sent", endpoint=f"/leads/{lead_id}/outreach/log", target="#lead-outreach-result", button_cls="btn btn-sm btn-primary"),
                    cls="d-flex flex-wrap gap-2 mt-2",
                ),
                action=f"/leads/{lead_id}/outreach/log",
                method="post",
                hx_post=f"/leads/{lead_id}/outreach/log",
                hx_target="#lead-outreach-result",
                hx_swap="innerHTML",
            ),
        )

    @app.post("/leads/{lead_id}/outreach/log")
    def lead_outreach_log(lead_id: str, channel: str = "whatsapp", message: str = "") -> Any:
        if not _valid_lead_id(lead_id) or channel not in {"whatsapp", "email"} or not message.strip():
            return status_alert("Could not log outreach", "A valid lead, channel, and message are required.", "warning")
        ok, msg = log_lead_outreach(lead_id, channel=channel, message=message)
        if ok:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Outreach logged", msg),
            )
        return status_alert("Could not log outreach", msg, "warning")

    @app.post("/leads/{lead_id}/delete")
    def lead_delete(lead_id: str) -> Any:
        if not _valid_lead_id(lead_id):
            return RedirectResponse("/leads?message=Invalid%20lead%20identifier&tone=warning", status_code=303)
        ok, msg = delete_lead(lead_id)
        if ok:
            return RedirectResponse("/leads", status_code=303)
        return RedirectResponse(f"/leads/{lead_id}?message={msg}&tone=warning", status_code=303)
