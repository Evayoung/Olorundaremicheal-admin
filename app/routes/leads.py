"""Signal Hunter Lead Generator routes."""

from __future__ import annotations

from urllib.parse import quote
from uuid import UUID
from typing import Any

from fasthtml.common import A, Button, Div, Form, Input, P, Textarea
from starlette.responses import RedirectResponse, Response

from app.infrastructure.ai_draft_repository import generate_lead_outreach
from app.infrastructure.lead_hunt_service import run_signal_hunt
from app.infrastructure.lead_repository import (
    create_manual_lead,
    complete_lead_next_action,
    delete_lead,
    get_lead,
    log_lead_outreach,
    outreach_followup_limit_reached,
    list_lead_sources,
    record_lead_outcome,
    record_lead_reply,
    refresh_lead_signals,
    run_saved_lead_source,
    save_lead_source,
    toggle_lead_source,
    update_lead_qualification,
    update_lead_status,
    upsert_hunted_leads,
)
from app.presentation.page_helpers import loading_action_button, status_alert, toast_fragment, whatsapp_share_url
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
    def leads_workspace(status: str = "all", source: str = "all", search: str = "", review_offer: str = "all", review_audience: str = "all", review_source: str = "all", message: str = "", tone: str = "info") -> Any:
        return leads_workspace_page(status=status, source=source, search=search, message=message, tone=tone, saved_sources=list_lead_sources(), review_offer=review_offer, review_audience=review_audience, review_source=review_source)

    @app.get("/leads/{lead_id}")
    def lead_detail(lead_id: str, message: str = "", tone: str = "info") -> Any:
        return lead_detail_page(lead_id, message=message, tone=tone)

    @app.post("/leads/hunt")
    def leads_hunt(session, source_type: str = "remotive", query: str = "python", location: str = "") -> Any:
        if source_type == "google_places":
            return status_alert(
                "Google Places research is paused",
                "Signal Hunter currently saves lead details. Google Places data cannot be stored through this workflow. Verify a prospect from its own website or a referral, then add the researched details manually.",
                "warning",
            )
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

    @app.post("/leads/sources/save")
    def leads_source_save(source_id: str = "", name: str = "", source_type: str = "remotive", query: str = "", location: str = "", target_service: str = "") -> Any:
        ok, msg = save_lead_source(source_id=source_id, name=name, source_type=source_type, query=query, location=location, target_service=target_service)
        if ok:
            return (Response("", status_code=200, headers={"HX-Refresh": "true"}), toast_fragment("Saved Hunt saved", msg))
        return status_alert("Saved Hunt not saved", msg, "warning")

    @app.post("/leads/sources/{source_id}/toggle")
    def leads_source_toggle(source_id: str, active: bool = False) -> Any:
        ok, msg = toggle_lead_source(source_id, active=active)
        if ok:
            return (Response("", status_code=200, headers={"HX-Refresh": "true"}), toast_fragment("Saved Hunt updated", msg))
        return status_alert("Saved Hunt not updated", msg, "warning")

    @app.post("/leads/sources/{source_id}/run")
    def leads_source_run(session, source_id: str) -> Any:
        ok, msg, count = run_saved_lead_source(source_id, actor_email=session.get("admin_login_email", ""))
        if ok:
            return (Response("", status_code=200, headers={"HX-Refresh": "true"}), toast_fragment("Saved Hunt complete", f"{msg} ({count} new saved)"))
        return status_alert("Saved Hunt could not run", msg, "warning")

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
        observed_at: str = "",
        evidence_url: str = "",
        fit_note: str = "",
        offer_key: str = "",
        contact_route: str = "unknown",
        contact_route_detail: str = "",
        next_action: str = "",
        next_action_at: str = "",
        analyze_site: bool = False,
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
            observed_at=observed_at,
            evidence_url=evidence_url,
            fit_note=fit_note,
            offer_key=offer_key,
            contact_route=contact_route,
            contact_route_detail=contact_route_detail,
            next_action=next_action,
            next_action_at=next_action_at,
            analyze_site=analyze_site,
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
    def lead_status_update(
        lead_id: str,
        status: str = "new",
        notes: str = "",
        observed_at: str = "",
        evidence_url: str = "",
        fit_note: str = "",
        offer_key: str = "",
        contact_route: str = "unknown",
        contact_route_detail: str = "",
        next_action: str = "",
        next_action_at: str = "",
        do_not_contact: bool = False,
        suppression_reason: str = "",
    ) -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Update failed", "Invalid lead identifier.", "warning")
        ok, msg = update_lead_status(
            lead_id,
            status,
            notes=notes,
            observed_at=observed_at,
            evidence_url=evidence_url,
            fit_note=fit_note,
            offer_key=offer_key,
            contact_route=contact_route,
            contact_route_detail=contact_route_detail,
            next_action=next_action,
            next_action_at=next_action_at,
            do_not_contact=do_not_contact,
            suppression_reason=suppression_reason,
        )
        if ok:
            return (
                status_alert("Lead updated", msg, "success"),
                toast_fragment("Lead updated", msg),
            )
        return status_alert("Update failed", msg, "warning")

    @app.post("/leads/{lead_id}/qualify")
    def lead_qualification_update(
        lead_id: str,
        need: str = "unknown",
        decision_access: str = "unknown",
        budget_range: str = "unknown",
        timing: str = "unknown",
        next_step: str = "",
    ) -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Qualification not saved", "Invalid lead identifier.", "warning")
        ok, msg = update_lead_qualification(
            lead_id,
            need=need,
            decision_access=decision_access,
            budget_range=budget_range,
            timing=timing,
            next_step=next_step,
        )
        if ok:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Conversation notes saved", msg),
            )
        return status_alert("Qualification not saved", msg, "warning")

    @app.post("/leads/{lead_id}/reply")
    def lead_reply_record(
        lead_id: str,
        outcome: str = "interested",
        next_action: str = "",
        next_action_at: str = "",
    ) -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Reply not recorded", "Invalid lead identifier.", "warning")
        ok, msg = record_lead_reply(
            lead_id,
            outcome=outcome,
            next_action=next_action,
            next_action_at=next_action_at,
        )
        if ok:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Reply recorded", msg),
            )
        return status_alert("Reply not recorded", msg, "warning")

    @app.post("/leads/{lead_id}/outcome")
    def lead_outcome(lead_id: str, outcome: str = "proposal_sent", reason: str = "") -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Outcome not recorded", "Invalid lead identifier.", "warning")
        ok, msg = record_lead_outcome(lead_id, outcome=outcome, reason=reason)
        if ok:
            return (Response("", status_code=200, headers={"HX-Refresh": "true"}), toast_fragment("Outcome recorded", msg))
        return status_alert("Outcome not recorded", msg, "warning")

    @app.post("/leads/{lead_id}/next-action/complete")
    def lead_next_action_complete(lead_id: str) -> Any:
        if not _valid_lead_id(lead_id):
            return status_alert("Action not completed", "Invalid lead identifier.", "warning")
        ok, msg = complete_lead_next_action(lead_id)
        if ok:
            return (Response("", status_code=200, headers={"HX-Refresh": "true"}), toast_fragment("Next action updated", msg))
        return status_alert("Action not completed", msg, "warning")

    @app.post("/leads/{lead_id}/outreach")
    def lead_outreach_generate(session, lead_id: str, channel: str = "whatsapp") -> Any:
        if not _valid_lead_id(lead_id) or channel not in {"whatsapp", "email"}:
            return status_alert("Outreach not generated", "Choose a valid lead and channel.", "warning")
        lead = get_lead(lead_id)
        if not lead:
            return status_alert("Lead not found", "Could not load lead.", "warning")
        if lead.get("do_not_contact"):
            return status_alert("Outreach blocked", "This lead is marked do not contact. Review the suppression before drafting a message.", "warning")
        if outreach_followup_limit_reached(lead):
            return status_alert("Follow-up limit reached", "Two messages are already logged since the last reply. Stop contacting unless the prospect replies.", "warning")
        res = generate_lead_outreach(lead=lead, channel=channel, actor_email=session.get("admin_login_email", ""))
        if not res.success:
            return status_alert("Outreach not generated", res.message, res.tone)
        wa_url = whatsapp_share_url(res.draft, str(lead.get("phone") or ""))
        return Div(
            status_alert("Outreach draft ready", "Review, edit if needed, copy, send via WhatsApp, or log as sent.", "success"),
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
                    A("Open in WhatsApp", href=wa_url, target="_blank", rel="noreferrer", cls="btn btn-sm btn-outline-success"),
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
        return RedirectResponse(f"/leads/{lead_id}?message={quote(msg, safe='')}&tone=warning", status_code=303)
