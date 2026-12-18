"""Job Application Studio — extract job adverts, draft CV-grounded letters, attach curated CV PDF, and send via SMTP."""

from __future__ import annotations

from typing import Any

from fasthtml.common import A, Div, Form, H3, H4, Input, Label, P, Span, Strong, Textarea
from faststrap import Badge, Button, Card, Checkbox, Col, EmptyState, Fx, Icon, Input as FastInput, Row, SEO, Select, StatusBadge

from app.config import settings
from app.infrastructure.ai_settings_repository import get_ai_providers
from app.infrastructure.application_repository import applications_storage_state, get_application, list_applications
from app.infrastructure.lead_repository import get_lead
from app.presentation.page_helpers import loading_action_button, status_alert, whatsapp_share_url
from app.presentation.shell import page_frame
from app.security import csrf_token_context


def _app_status_badge(status: str) -> StatusBadge:
    tones = {"draft": "neutral", "sent": "primary", "replied": "success", "interview": "success", "archived": "warning"}
    return StatusBadge(status.title(), status=tones.get(status, "neutral"), show_dot=True, pill=True)


def application_review_form_fragment(
    *,
    app_id: str = "",
    lead_id: str = "",
    role_title: str = "",
    company: str = "",
    recipient_email: str = "",
    source_url: str = "",
    job_description: str = "",
    email_subject: str = "",
    email_body: str = "",
    cover_letter: str = "",
    matched_skills: list[str] | None = None,
    gaps_to_note: list[str] | None = None,
    feedback: Any = None,
) -> Div:
    """Render the editable Review & Send form for a drafted or saved application."""
    wa_text = f"Hello, I am applying for the {role_title or 'open'} role" + (f" at {company}" if company else "") + f".\n\n{email_body}"
    wa_url = whatsapp_share_url(wa_text)

    match_badges = [Badge(s, variant="success", pill=True) for s in (matched_skills or [])[:8]]
    gap_notes = [P(f"• {g}", cls="small text-warning-emphasis mb-1") for g in (gaps_to_note or [])[:5]]

    return Div(
        feedback if feedback else "",
        Div(
            Div(Strong("Matched CV Skills"), Div(*match_badges, cls="d-flex flex-wrap gap-1 mt-1"), cls="mb-2") if match_badges else "",
            Div(Strong("Honest Gaps / Notes to Check"), *gap_notes, cls="mb-3") if gap_notes else "",
        ) if (match_badges or gap_notes) else "",
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Input(type="hidden", name="app_id", value=app_id),
            Input(type="hidden", name="lead_id", value=lead_id),
            Input(type="hidden", name="source_url", value=source_url),
            Input(type="hidden", name="job_description", value=job_description),
            Row(
                Col(FastInput("role_title", label="Role Title", value=role_title, required=True, placeholder="e.g. Senior Python / FastAPI Developer"), span=12, md=6),
                Col(FastInput("company", label="Company", value=company, placeholder="e.g. Acme Corp"), span=12, md=6),
                Col(FastInput("recipient_email", input_type="email", label="Recipient Email (To)", value=recipient_email, placeholder="jobs@company.com"), span=12, md=6),
                Col(FastInput("email_subject", label="Email Subject", value=email_subject, placeholder="Application: Python / FastAPI Developer — Olorundare Micheal"), span=12, md=6),
                cls="g-3",
            ),
            Div(
                Label("Application Email Body (Human-Toned)", cls="admin-form-label mt-3"),
                Textarea(email_body, name="email_body", rows=7, cls="form-control admin-form-control"),
                cls="admin-form-group",
            ),
            Div(
                Label("Cover Letter (Optional PDF Attachment / Extended Letter)", cls="admin-form-label mt-3"),
                Textarea(cover_letter, name="cover_letter", rows=8, cls="form-control admin-form-control"),
                cls="admin-form-group",
            ),
            Div(
                Checkbox("attach_cv", label="Attach Curated CV (PDF)", value="1", checked=True, inline=True),
                Checkbox("attach_cover_letter", label="Attach Cover Letter (PDF)", value="1", checked=False, inline=True),
                A(Icon("file-earmark-pdf", cls="me-1"), "Preview CV PDF", href="/cv/pdf", target="_blank", cls="btn btn-sm admin-muted-btn ms-auto"),
                cls="d-flex flex-wrap align-items-center gap-3 mt-3 p-2 rounded border border-secondary border-opacity-25",
            ),
            Div(
                loading_action_button("Send Application via Email", endpoint="/applications/send", target="#application-send-feedback", button_cls="btn btn-primary"),
                Button(
                    Icon("save", cls="me-1"),
                    "Save Draft",
                    type="button",
                    hx_post="/applications/save",
                    hx_include="closest form",
                    hx_target="#application-send-feedback",
                    hx_swap="innerHTML",
                    cls="btn admin-muted-btn",
                ),
                A(Icon("whatsapp", cls="me-1"), "Open in WhatsApp", href=wa_url, target="_blank", rel="noreferrer", cls="btn btn-outline-success"),
                cls="d-flex flex-wrap gap-2 mt-3",
            ),
            Div(id="application-send-feedback", cls="mt-3"),
            action="/applications/send",
            method="post",
            hx_post="/applications/send",
            hx_target="#application-send-feedback",
            hx_swap="innerHTML",
        ),
    )


def applications_studio_page(*, app_id: str = "", lead_id: str = "", message: str = "", tone: str = "info") -> tuple:
    storage_state = applications_storage_state()
    saved_apps = list_applications() if storage_state == "ready" else ()
    current_app = get_application(app_id) if (app_id and storage_state == "ready") else None
    source_lead = get_lead(lead_id) if (lead_id and not current_app) else None

    providers = [p for p in get_ai_providers() if p.api_key]
    provider_options = [("", "Default AI Provider")] + [
        (p.config_id, f"{p.label} ({p.model})") for p in providers
    ]

    prefill_role = ""
    prefill_company = ""
    prefill_email = ""
    prefill_url = ""
    prefill_jd = ""
    prefill_subject = ""
    prefill_body = ""
    prefill_cover = ""
    current_lead_id = lead_id

    if current_app:
        current_lead_id = str(current_app.get("lead_id") or "")
        prefill_role = str(current_app.get("role_title") or "")
        prefill_company = str(current_app.get("company") or "")
        prefill_email = str(current_app.get("recipient_email") or "")
        prefill_url = str(current_app.get("source_url") or "")
        prefill_jd = str(current_app.get("job_description") or "")
        prefill_subject = str(current_app.get("email_subject") or "")
        prefill_body = str(current_app.get("email_body") or "")
        prefill_cover = str(current_app.get("cover_letter") or "")
    elif source_lead:
        prefill_company = str(source_lead.get("business_name") or "")
        prefill_role = str(source_lead.get("category") or "")
        prefill_email = str(source_lead.get("email") or "")
        prefill_url = str(source_lead.get("source_url") or "")
        sigs = "\n".join(f"- {s.get('evidence', '')}" for s in (source_lead.get("signals") or []) if isinstance(s, dict))
        prefill_jd = f"Company: {prefill_company}\nRole/Category: {prefill_role}\nLocation: {source_lead.get('location') or ''}\nURL: {prefill_url}\nNotes: {source_lead.get('notes') or ''}\nSignals:\n{sigs}".strip()

    smtp_status = (
        StatusBadge(f"SMTP Ready ({settings.smtp_user})", status="success", show_dot=True, pill=True)
        if settings.smtp_enabled
        else StatusBadge("SMTP Not Configured (add SMTP_PASSWORD in .env)", status="warning", show_dot=True, pill=True)
    )

    extract_card = Card(
        Div(
            H3("1. Paste Job Advert / Description", cls="admin-subsection-title mb-1"),
            P("Paste any job posting or pull from a Lead. AI extracts details and drafts natural, CV-grounded letters without inventing experience.", cls="admin-module-copy small mb-3"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Input(type="hidden", name="app_id", value=app_id),
                Input(type="hidden", name="lead_id", value=current_lead_id),
                Input(type="hidden", name="source_url", value=prefill_url),
                Select("provider_id", *[(val, lbl) for val, lbl in provider_options], label="AI Model / Provider"),
                Row(
                    Col(FastInput("company", label="Company (optional)", value=prefill_company, placeholder="Auto-extracted if blank"), span=12, md=6),
                    Col(FastInput("role_title", label="Role Title (optional)", value=prefill_role, placeholder="Auto-extracted if blank"), span=12, md=6),
                    cls="g-2 mt-1",
                ),
                FastInput("recipient_email", input_type="email", label="Recipient Email (optional)", value=prefill_email, placeholder="Auto-extracted if in advert"),
                Div(
                    Label("Job Description / Advert Text", cls="admin-form-label mt-2"),
                    Textarea(prefill_jd, name="job_description", rows=10, required=True, cls="form-control admin-form-control", placeholder="Paste the full job description, requirements, and contact email here..."),
                    cls="admin-form-group",
                ),
                Div(
                    loading_action_button("Extract & Draft Application", endpoint="/applications/draft", target="#application-review-panel"),
                    cls="mt-3",
                ),
                action="/applications/draft",
                method="post",
                hx_post="/applications/draft",
                hx_target="#application-review-panel",
                hx_swap="innerHTML",
            ),
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    review_card = Card(
        Div(
            Div(
                H3("2. Review, Attach Curated CV & Send", cls="admin-subsection-title mb-0"),
                smtp_status,
                cls="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3",
            ),
            Div(
                application_review_form_fragment(
                    app_id=app_id,
                    lead_id=current_lead_id,
                    role_title=prefill_role,
                    company=prefill_company,
                    recipient_email=prefill_email,
                    source_url=prefill_url,
                    job_description=prefill_jd,
                    email_subject=prefill_subject,
                    email_body=prefill_body,
                    cover_letter=prefill_cover,
                ),
                id="application-review-panel",
            ),
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    history_rows = [
        Div(
            Div(
                _app_status_badge(str(a.get("status") or "draft")),
                Strong(str(a.get("role_title") or "Role"), cls="ms-2"),
                Span(f"· {a.get('company')}" if a.get("company") else "", cls="small text-body-secondary ms-1"),
                cls="d-flex align-items-center flex-wrap gap-1",
            ),
            A("Open →", href=f"/applications?app_id={a.get('id')}", cls="btn btn-sm admin-muted-btn"),
            cls="d-flex justify-content-between align-items-center py-2 border-bottom border-secondary border-opacity-25",
        )
        for a in saved_apps
    ]
    tracker_card = Card(
        H3(f"Recent Applications ({len(history_rows)})", cls="admin-subsection-title mb-2"),
        Div(*history_rows) if history_rows else (
            EmptyState(icon="database-exclamation", title="Apply 019_job_applications.sql", description="Run app/infrastructure/sql/019_job_applications.sql in Supabase to save application history.")
            if storage_state == "migration_required"
            else P("No saved applications yet.", cls="admin-module-copy small mb-0")
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card"],
    )

    return (
        *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | Job Application Studio", url=f"{settings.base_url}/applications"),
        *page_frame(
            status_alert("Application Studio", message, tone) if message else "",
            Row(
                Col(extract_card, tracker_card, span=12, lg=5),
                Col(review_card, span=12, lg=7),
                cls="g-4 align-items-start",
            ),
            current="/applications",
            title="Job Application Studio",
        ),
    )
