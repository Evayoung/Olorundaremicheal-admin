"""Simple admin workspace and branded public project discovery form."""

from __future__ import annotations

from datetime import date, timedelta
import json
import re

from fasthtml.common import A, Div, Form, H1, H2, H3, Label, Link, Meta, P, Script, Small, Span, Strong
from faststrap import Accordion, AccordionItem, Alert, Badge, Button, Card, Col, DataTable, EmptyState, Fx, Icon, Input, Markdown, Row, SEO, Select, TabPane, Tabs

from app.config import settings
from app.infrastructure.discovery_repository import (
    default_discovery_framing,
    default_discovery_questions,
    get_discovery_by_token,
    get_discovery_request,
    discovery_storage_state,
    list_discovery_requests,
    list_discovery_thread,
    public_discovery_state,
)
from app.infrastructure.settings_repository import get_site_profile
from app.presentation.page_helpers import whatsapp_share_url
from app.presentation.pages.public_documents import _doc_logo_mark
from app.presentation.shell import page_frame


_TRACK_LABELS = {"general": "General project", "fintech": "Fintech / money movement", "other": "Other"}


def _status(item: dict) -> tuple[str, str]:
    state = public_discovery_state(item)
    if state == "active":
        return "Awaiting response", "warning"
    if state == "submitted":
        return ("Reviewed", "success") if item.get("reviewed_at") else ("New response", "primary")
    if state == "expired":
        return "Expired", "secondary"
    return "Closed", "secondary"


def _date_text(value: str) -> str:
    return value[:10] if value else "—"


def _discovery_actions(item: dict, csrf_token: str) -> Div:
    record_id = str(item.get("id") or "")
    return Div(
        A(Icon("eye", cls="me-1"), "View", href=f"/discovery/admin/{record_id}", cls="btn admin-muted-btn btn-sm discovery-action-view"),
        Form(
            Input("_csrf", input_type="hidden", value=csrf_token, id=f"csrf-desktop-{record_id}"),
            Button(Icon("trash3"), "Delete", type="submit", variant="danger", outline=True, size="sm", cls="discovery-action-delete", aria_label="Delete discovery link"),
            action=f"/discovery/admin/{record_id}/delete",
            method="post",
            onsubmit="return confirm('Delete this discovery link permanently? Its public URL will stop working.')",
            cls="d-inline",
        ),
        cls="discovery-table-actions",
    )


def _discovery_mobile_actions(_value, item: dict, csrf_token: str) -> Div:
    record_id = str(item.get("id") or "")
    return Div(
        A(Icon("eye"), href=f"/discovery/admin/{record_id}", cls="btn btn-sm admin-muted-btn", aria_label="View discovery link", title="View"),
        Form(
            Input("_csrf", input_type="hidden", value=csrf_token, id=f"csrf-mobile-{record_id}"),
            Button(Icon("trash3"), type="submit", variant="danger", outline=True, size="sm", cls="discovery-action-delete-icon", aria_label="Delete discovery link", title="Delete"),
            action=f"/discovery/admin/{record_id}/delete",
            method="post",
            onsubmit="return confirm('Delete this discovery link permanently? Its public URL will stop working.')",
            cls="d-inline",
        ),
        cls="discovery-mobile-actions",
    )


def _discovery_table(records: tuple[dict, ...], csrf_token: str) -> Div:
    rows = []
    for item in records:
        status, variant = _status(item)
        round_num = int(item.get("round_number") or 1)
        proj_title = item.get("project_title") or "Untitled project"
        proj_cell = Div(Span(proj_title), Badge(f"Round {round_num}", variant="info", cls="ms-2")) if round_num > 1 else proj_title
        rows.append({
            "id": item.get("id", ""),
            "project": proj_cell,
            "client": " · ".join(value for value in (item.get("client_name", ""), item.get("company", "")) if value),
            "status": Badge(status, variant=variant),
            "expires": _date_text(item.get("expires_at", "")),
            "actions": _discovery_actions(item, csrf_token),
        })
    return DataTable(
        rows,
        columns=["id", "project", "client", "status", "expires", "actions"],
        header_map={"id": "ID", "project": "Project", "client": "Client", "status": "Status", "expires": "Link expires", "actions": "Options"},
        mobile_mode="stack",
        mobile_breakpoint="lg",
        mobile_title="project",
        mobile_subtitle="client",
        mobile_meta=["status", "expires", "actions"],
        mobile_hidden=["id"],
        mobile_field_renderers={"actions": lambda value, row: _discovery_mobile_actions(value, row, csrf_token)},
        mobile_card_cls="discovery-mobile-row",
        table_id="discovery-links-table",
        table_cls="align-middle",
        empty_text="No discovery links yet.",
    )


def discovery_admin_page(*, message: str = "", tone: str = "info", csrf_token: str = ""):
    storage_state = discovery_storage_state()
    records = list_discovery_requests() if storage_state == "ready" else ()
    return page_frame(
        Div(
            Div(
                Div(
                    P("Create private briefs and review client responses.", cls="admin-module-copy mb-0"),
                ),
                A(Icon("plus-lg", cls="me-2"), "Create discovery link", href="/discovery/new", cls="btn admin-module-btn discovery-create-link"),
                cls="discovery-list-heading",
            ),
            P(message, cls=f"alert alert-{tone} py-2") if message else "",
            EmptyState(icon="exclamation-circle", title="Supabase is not configured", description="Configure the service role before creating or viewing private discovery links.") if storage_state == "unconfigured" else "",
            EmptyState(icon="database-exclamation", title="Apply the discovery question migration", description="Run app/infrastructure/sql/015_discovery_question_snapshots.sql in the project Supabase SQL editor before using question customization.") if storage_state == "migration_required" else "",
            EmptyState(icon="exclamation-circle", title="Discovery storage unavailable", description="Supabase could not be reached. Check the connection, then reload this page.") if storage_state == "unavailable" else "",
            Card(
                Div(
                    Div(H2("Discovery links", cls="admin-section-title mb-1"), Small(f"{len(records)} link{'s' if len(records) != 1 else ''}", cls="text-body-secondary")),
                    cls="discovery-list-card-heading",
                ),
                EmptyState(icon="clipboard2-check", title="No discovery links yet", description="Create a private link when a client needs a deeper project brief.", action=A("Create discovery link", href="/discovery/new", cls="btn admin-module-btn")) if storage_state == "ready" and not records else "",
                _discovery_table(records, csrf_token) if records else "",
                cls="admin-surface-card discovery-list-panel",
            ) if storage_state == "ready" else "",
            cls="admin-panel-stack discovery-admin-list",
        ),
        current="/discovery",
        title="Client Discovery",
    )


def discovery_editor_page(*, record: dict | None = None, parent_id: str = "", prefill: dict | None = None, message: str = "", tone: str = "info", csrf_token: str = ""):
    today = date.today()
    default_expiry = (today + timedelta(days=30)).isoformat()
    is_edit = record is not None
    parent = get_discovery_request(parent_id) if (not is_edit and parent_id) else None
    item = record or prefill or {}
    if parent:
        next_round = max(1, int(parent.get("round_number") or 1)) + 1
        base_title = str(parent.get("project_title") or "Project Discovery").split(" — Follow-Up")[0]
        item = {
            "client_name": parent.get("client_name", ""),
            "client_email": parent.get("client_email", ""),
            "company": parent.get("company", ""),
            "project_title": f"{base_title} — Follow-Up (Round {next_round})",
            "track": parent.get("track", "general"),
            "source_lead_id": parent.get("source_lead_id", ""),
        }
    else:
        next_round = 1
    track_val = str(item.get("track") or "general")
    framing_defaults = default_discovery_framing(track_val)
    purpose_val = str(item.get("purpose") or framing_defaults["purpose"])
    intro_val = str(item.get("intro_note") or framing_defaults["intro_note"])
    closing_val = str(item.get("closing_note") or framing_defaults["closing_note"])
    questions = item.get("questions") or default_discovery_questions(track_val)
    if isinstance(item.get("expires_at"), str) and item.get("expires_at"):
        default_expiry = str(item["expires_at"])[:10]
    disabled = bool(is_edit and (item.get("status") != "active" or item.get("submitted_at") or public_discovery_state(item) != "active"))
    action = f"/discovery/admin/{item.get('id', '')}/edit" if is_edit else "/discovery/admin/create"
    title = "Edit discovery link" if is_edit else ("Create follow-up discovery link" if parent else "Create a discovery link")
    return page_frame(
        Div(
            A("← All discovery links", href="/discovery", cls="btn admin-muted-btn btn-sm mb-3"),
            P("Build a focused private brief. You can edit its framing and questions until the client submits a response.", cls="admin-module-copy"),
            Alert(f"Creating Follow-Up Round {next_round} linked to \"{parent.get('project_title') or 'Previous brief'}\".", variant="info", cls="py-2") if parent else "",
            P(message, cls=f"alert alert-{tone} py-2") if message else "",
            P("This link has a response or is closed, so its question snapshot is locked.", cls="alert alert-secondary py-2") if disabled else "",
            Card(
                Form(
                    Div(
                        Strong("✨ AI Generate Questions", cls="d-block mb-1"),
                        P("Describe the client's idea in 1–2 sentences and let AI populate the framing and sectioned questions.", cls="admin-module-copy small mb-2"),
                        Input("ai_discovery_prompt", input_type="textarea", rows="2", placeholder="e.g. A private clinic wants patient booking, tele-consultation notes, and automated reminders."),
                        Button(Icon("stars", cls="me-1"), "Generate Brief with AI", type="submit", variant="secondary", size="sm", cls="mt-2"),
                        Div(id="discovery-ai-result", cls="mt-2"),
                    ),
                    action="/discovery/admin/ai-generate",
                    method="post",
                    hx_post="/discovery/admin/ai-generate",
                    hx_target="#discovery-ai-result",
                    hx_swap="innerHTML",
                    hx_disabled_elt="find button[type='submit']",
                ),
                cls="admin-surface-card mb-3",
            ) if not is_edit else "",
            Card(
                Form(
                    Input("_csrf", input_type="hidden", value=csrf_token),
                    Input("parent_discovery_id", input_type="hidden", value=parent_id) if parent else "",
                    Input("source_lead_id", input_type="hidden", value=item.get("source_lead_id", (prefill or {}).get("source_lead_id", ""))),
                    Div(
                        Input("client_name", label="Client name", required=True, maxlength="120", autocomplete="name", value=item.get("client_name", ""), disabled=disabled),
                        Input("client_email", input_type="email", label="Client email", required=True, maxlength="254", autocomplete="email", value=item.get("client_email", ""), disabled=disabled),
                        Input("company", label="Company (optional)", maxlength="160", autocomplete="organization", value=item.get("company", ""), disabled=disabled),
                        Input("project_title", label="Project title", required=True, maxlength="180", placeholder="e.g. Client portal or operations platform", value=item.get("project_title", ""), disabled=disabled),
                        Select("track", ("general", "General project", track_val == "general"), ("fintech", "Fintech / money movement", track_val == "fintech"), ("other", "Custom / blank", track_val == "other"), label="Question set", required=True, data_question_track="true", disabled=disabled),
                        Input("expires_on", input_type="date", label="Link expires", value=default_expiry, required=True, min=today.isoformat(), max=(today + timedelta(days=365)).isoformat(), disabled=disabled),
                        cls="discovery-create-grid",
                    ),
                    Accordion(
                        AccordionItem(
                            Div(
                                Input("purpose", input_type="textarea", label="Purpose statement", rows="2", maxlength="600", value=purpose_val, data_framing_field="purpose", disabled=disabled, help_text="Shown at the top of the client page and PDF."),
                                Input("intro_note", input_type="textarea", label="Introductory greeting", rows="5", maxlength="2500", value=intro_val, data_framing_field="intro_note", disabled=disabled, help_text="Personal greeting and instructions shown before the questions."),
                                Input("closing_note", input_type="textarea", label="Closing note", rows="3", maxlength="1500", value=closing_val, data_framing_field="closing_note", disabled=disabled, help_text="Shown at the end of the questionnaire and PDF."),
                                cls="d-grid gap-3",
                            ),
                            title="Brief framing (Purpose, Greeting & Closing)",
                            expanded=False,
                        ),
                        AccordionItem(
                            Div(
                                Accordion(accordion_id="discovery-question-builder", cls="discovery-question-builder"),
                                Input("questions_json", input_type="hidden", value=json.dumps(questions, ensure_ascii=False), id="discovery-questions-json"),
                                Button("Add question", type="button", cls="btn admin-muted-btn btn-sm mt-3", id="discovery-add-question", disabled=disabled),
                                P("Never ask for passwords, card details, banking credentials, or identity numbers.", cls="text-warning-emphasis small mt-3 mb-0"),
                            ),
                            title="Questions for this client",
                            expanded=True,
                        ),
                        accordion_id="discovery-question-accordion",
                        cls="discovery-question-accordion mt-4",
                    ),
                    Script(_QUESTION_BUILDER_JS),
                    Button("Save changes", type="submit", variant="primary", cls="admin-module-btn mt-3", disabled=disabled) if is_edit else Button(Icon("link-45deg", cls="me-2"), "Create private link", type="submit", variant="primary", cls="admin-module-btn mt-3"),
                    action=action,
                    method="post",
                    hx_post=action if not is_edit else None,
                    hx_target="#discovery-create-result" if not is_edit else None,
                    hx_swap="innerHTML" if not is_edit else None,
                    hx_disabled_elt="find button[type='submit']" if not is_edit else None,
                    cls="admin-form-stack discovery-editor-form",
                    data_edit_mode="true" if is_edit else "false",
                ),
                Div(id="discovery-create-result", cls="mt-3"),
                cls="admin-surface-card discovery-create-panel",
            ),
            cls="admin-panel-stack",
        ),
        current="/discovery",
        title=title,
    )


def _discovery_editor_form(*, record: dict, csrf_token: str = ""):
    """Inline editor used by the Edit tab on an active, unsubmitted link."""
    item = record
    today = date.today()
    track_val = str(item.get("track") or "general")
    framing_defaults = default_discovery_framing(track_val)
    purpose_val = str(item.get("purpose") or framing_defaults["purpose"])
    intro_val = str(item.get("intro_note") or framing_defaults["intro_note"])
    closing_val = str(item.get("closing_note") or framing_defaults["closing_note"])
    questions = item.get("questions") or default_discovery_questions(track_val)
    expiry = str(item.get("expires_at") or "")[:10]
    return Card(
        Form(
            Input("_csrf", input_type="hidden", value=csrf_token),
            Div(
                Input("client_name", label="Client name", required=True, maxlength="120", autocomplete="name", value=item.get("client_name", "")),
                Input("client_email", input_type="email", label="Client email", required=True, maxlength="254", autocomplete="email", value=item.get("client_email", "")),
                Input("company", label="Company (optional)", maxlength="160", autocomplete="organization", value=item.get("company", "")),
                Input("project_title", label="Project title", required=True, maxlength="180", value=item.get("project_title", "")),
                Select("track", ("general", "General project", track_val == "general"), ("fintech", "Fintech / money movement", track_val == "fintech"), ("other", "Custom / blank", track_val == "other"), label="Question set", required=True, data_question_track="true"),
                Input("expires_on", input_type="date", label="Link expires", value=expiry, required=True, min=today.isoformat(), max=(today + timedelta(days=365)).isoformat()),
                cls="discovery-create-grid",
            ),
            Accordion(
                AccordionItem(
                    Div(
                        Input("purpose", input_type="textarea", label="Purpose statement", rows="2", maxlength="600", value=purpose_val, data_framing_field="purpose"),
                        Input("intro_note", input_type="textarea", label="Introductory greeting", rows="5", maxlength="2500", value=intro_val, data_framing_field="intro_note"),
                        Input("closing_note", input_type="textarea", label="Closing note", rows="3", maxlength="1500", value=closing_val, data_framing_field="closing_note"),
                        cls="d-grid gap-3",
                    ),
                    title="Brief framing (Purpose, Greeting & Closing)",
                    expanded=False,
                ),
                AccordionItem(
                    Div(
                        Div(id="discovery-question-builder", cls="discovery-question-builder"),
                        Input("questions_json", input_type="hidden", value=json.dumps(questions, ensure_ascii=False), id="discovery-questions-json"),
                        Button("Add question", type="button", cls="btn admin-muted-btn btn-sm mt-3", id="discovery-add-question"),
                        P("Never ask for passwords, card details, banking credentials, or identity numbers.", cls="text-warning-emphasis small mt-3 mb-0"),
                    ),
                    title="Questions for this client",
                    expanded=True,
                ),
                accordion_id="discovery-question-accordion",
                cls="discovery-question-accordion mt-4",
            ),
            Script(_QUESTION_BUILDER_JS),
            Button("Save changes", type="submit", variant="primary", cls="admin-module-btn mt-3"),
            action=f"/discovery/admin/{item.get('id', '')}/edit",
            method="post",
            cls="admin-form-stack discovery-editor-form",
            data_edit_mode="true",
        ),
        cls="admin-surface-card discovery-create-panel",
    )


def discovery_detail_page(record_id: str, *, message: str = "", tone: str = "info", base_url: str = "", csrf_token: str = ""):
    from app.infrastructure.discovery_repository import get_discovery_request

    item = get_discovery_request(record_id)
    if not item:
        return page_frame(EmptyState(icon="link-45deg", title="Discovery brief not found", description="This record may have been removed or is not available."), current="/discovery", title="Client Discovery")

    status, variant = _status(item)
    url = f"{(base_url or settings.base_url).rstrip('/')}/discovery/{item.get('public_token', '')}"
    answers = item.get("answers") or {}
    if not isinstance(answers, dict):
        answers = {}
    questions = item.get("questions") or default_discovery_questions(str(item.get("track") or "general"))
    answer_items = [
        AccordionItem(
            Div(P(_answer_text(answers.get(str(question.get("id", "")))), cls="discovery-answer-value mb-0")),
            title=(f"{question.get('section')} — " if question.get("section") else "") + f"{index + 1}. {str(question.get('label') or 'Question')}",
            expanded=index == 0,
        )
        for index, question in enumerate(questions)
    ]
    actions = [
        A(Icon("file-earmark-pdf", cls="me-1"), "Download PDF", href=f"/discovery/admin/{record_id}/pdf", cls="btn btn-sm admin-muted-btn"),
    ]
    if item.get("status") == "submitted":
        actions.append(A(Icon("reply", cls="me-1"), "Create Follow-up", href=f"/discovery/new?parent_id={record_id}", cls="btn btn-sm admin-module-btn"))
        actions.append(
            Form(
                Button(Icon("stars", cls="me-1"), "AI Draft Proposal", type="submit", variant="primary", size="sm"),
                action=f"/discovery/admin/{record_id}/ai-proposal",
                method="post",
                hx_post=f"/discovery/admin/{record_id}/ai-proposal",
                hx_target="#discovery-admin-feedback",
                hx_swap="innerHTML",
                hx_disabled_elt="find button[type='submit']",
                cls="d-inline",
            )
        )
    if item.get("status") == "active" and public_discovery_state(item) == "active":
        actions.append(Form(Input("record_id", input_type="hidden", value=record_id), Button("Close link", type="submit", variant="danger", outline=True, size="sm"), action="/discovery/admin/close", method="post", hx_post="/discovery/admin/close", hx_target="#discovery-admin-feedback", hx_swap="innerHTML", hx_confirm="Close this link? The client will no longer be able to submit it."))
    if item.get("status") == "submitted" and not item.get("reviewed_at"):
        actions.append(Form(Input("record_id", input_type="hidden", value=record_id), Button("Mark reviewed", type="submit", variant="secondary", size="sm", cls="admin-muted-btn"), action="/discovery/admin/review", method="post", hx_post="/discovery/admin/review", hx_target="#discovery-admin-feedback", hx_swap="innerHTML"))

    thread = list_discovery_thread(record_id)
    source_lead_id = str(item.get("source_lead_id") or "")
    source_lead = A("Open source lead", href=f"/leads/{source_lead_id}", cls="btn btn-sm admin-muted-btn") if source_lead_id else P("Created directly, without a source lead.", cls="admin-module-copy small mb-0")
    thread_card = ""
    if len(thread) > 1:
        thread_items = []
        for t_item in thread:
            t_id = str(t_item.get("id") or "")
            t_round = int(t_item.get("round_number") or 1)
            t_status, t_variant = _status(t_item)
            is_current = t_id == record_id
            thread_items.append(
                Div(
                    Div(
                        Badge(f"Round {t_round}", variant="info" if is_current else "secondary", cls="me-2"),
                        Strong(str(t_item.get("project_title") or "Discovery Brief")),
                        Badge(t_status, variant=t_variant, cls="ms-2"),
                        cls="d-flex align-items-center flex-wrap gap-1",
                    ),
                    Span("Current", cls="small fw-semibold text-info") if is_current else A("Open →", href=f"/discovery/admin/{t_id}", cls="btn btn-sm admin-muted-btn"),
                    cls="d-flex justify-content-between align-items-center py-2 border-bottom border-secondary border-opacity-25",
                )
            )
        thread_card = Card(
            H2("Discovery Thread", cls="admin-section-title mb-2"),
            Div(*thread_items),
            cls="admin-surface-card mb-3",
        )

    overview = Div(
        thread_card,
        Card(
            H2("Source", cls="admin-section-title mb-2"),
            source_lead,
            cls="admin-surface-card mb-3",
        ),
        Card(
            Div(
                P("Private link", cls="discovery-answer-label mb-1"),
                Div(
                    Input("discovery_url", value=url, readonly=True, aria_label="Private discovery link"),
                    Button(Icon("clipboard", cls="me-1"), "Copy", type="button", cls="btn admin-muted-btn", data_copy_target=url, data_copy_label="Copy discovery link"),
                    A("Open", href=url, target="_blank", rel="noreferrer", cls="btn admin-module-btn"),
                    A(Icon("whatsapp", cls="me-1"), "WhatsApp", href=whatsapp_share_url(f"Hello {item.get('client_name', '')}, please fill out your project discovery brief here: {url}"), target="_blank", rel="noreferrer", cls="btn btn-outline-success"),
                    cls="discovery-link-actions",
                ),
                P(f"{item.get('client_email', '')} | Expires {_date_text(item.get('expires_at', ''))}", cls="admin-module-copy small mt-2 mb-0"),
                cls="discovery-link-box",
            ),
            cls="admin-surface-card",
        ),
        Card(
            H2("Client response", cls="admin-section-title"),
            P("No response yet.", cls="admin-module-copy") if item.get("status") == "active" else "",
            P("This link is closed or expired.", cls="admin-module-copy") if item.get("status") == "closed" or public_discovery_state(item) == "expired" else "",
            Accordion(*answer_items, accordion_id=f"discovery-answers-{record_id}", cls="discovery-answer-accordion") if item.get("status") == "submitted" else "",
            cls="admin-surface-card discovery-answers-panel mt-3",
        ),
    )
    can_edit = item.get("status") == "active" and not item.get("submitted_at") and public_discovery_state(item) == "active"
    edit_content = _discovery_editor_form(record=item, csrf_token=csrf_token) if can_edit else Div(P("Questions and client details are locked after submission or closure so the shared brief stays intact.", cls="admin-module-copy"))
    tab_bar = Tabs(("discovery-overview", "Overview", True), ("discovery-edit", "Edit"), variant="tabs", cls="discovery-detail-tabs")
    return page_frame(
        Div(
            A("← All discovery links", href="/discovery", cls="btn admin-muted-btn btn-sm mb-3"),
            P(message, cls=f"alert alert-{tone} py-2") if message else "",
            Div(id="discovery-admin-feedback", cls="mb-3"),
            Card(
                Div(Div(Badge(status, variant=variant, cls="mb-2"), H1(item.get("project_title") or "Project brief", cls="admin-section-title mb-1"), P(" · ".join(value for value in (item.get("client_name", ""), item.get("company", "")) if value), cls="admin-module-copy mb-0")), Div(*actions, cls="d-flex flex-wrap gap-2"), cls="d-flex justify-content-between align-items-start gap-3 flex-wrap"),
                cls="admin-surface-card discovery-detail-head mb-3",
            ),
            tab_bar,
            Div(
                TabPane(overview, tab_id="discovery-overview", active=True, cls="pt-3"),
                TabPane(edit_content, tab_id="discovery-edit", cls="pt-3"),
                cls="tab-content discovery-detail-content",
            ),
            cls="admin-panel-stack",
        ),
        current="/discovery",
        title="Discovery brief",
    )
    label, variant = _status(item)
    return Card(
        Div(
            Div(
                H3(item.get("project_title") or "Untitled project", cls="admin-subsection-title mb-1"),
                P(" · ".join(value for value in (item.get("client_name", ""), item.get("company", "")) if value), cls="admin-module-copy mb-0"),
            ),
            Badge(label, variant=variant),
            cls="d-flex align-items-start justify-content-between gap-3",
        ),
        Div(
            Span(_TRACK_LABELS.get(item.get("track", "general"), "General project"), cls="small text-body-secondary"),
            Span(f"Created {_date_text(item.get('created_at', ''))}", cls="small text-body-secondary"),
            Span(f"Expires {_date_text(item.get('expires_at', ''))}", cls="small text-body-secondary"),
            cls="discovery-card-meta",
        ),
        A("Open brief →", href=f"/discovery/admin/{item.get('id', '')}", cls="btn admin-muted-btn btn-sm mt-3"),
        cls="admin-surface-card discovery-admin-card",
    )


_QUESTION_BUILDER_JS = r"""
(() => {
  const root = document.getElementById('discovery-question-builder');
  const track = document.querySelector('[data-question-track]');
  const output = document.getElementById('discovery-questions-json');
  const add = document.getElementById('discovery-add-question');
  if (!root || !track || !output || !add) return;
  const templates = __QUESTION_TEMPLATES__;
  const framingTemplates = __FRAMING_TEMPLATES__;
  const esc = value => String(value || '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const makeId = () => 'q_' + Math.random().toString(36).slice(2, 11);
  const optionTypes = new Set(['single_choice','checkboxes']);
  const editMode = document.querySelector('form[data-edit-mode="true"]') !== null;
  const render = (questions) => {
    root.innerHTML = '';
    questions.slice(0,35).forEach((q,index) => {
      const row = document.createElement('section'); row.className='accordion-item discovery-builder-row'; row.dataset.id=q.id||'';
      const headId=`discovery-question-builder-header-${index}`, collapseId=`discovery-question-builder-collapse-${index}`;
      row.innerHTML = `<h2 class="accordion-header" id="${headId}"><button type="button" class="accordion-button ${index===0?'':'collapsed'}" data-bs-toggle="collapse" data-bs-target="#${collapseId}" aria-expanded="${index===0?'true':'false'}" aria-controls="${collapseId}"><span class="discovery-builder-title"><span data-question-number>Question ${index+1}</span><span class="discovery-builder-title-preview">${esc(q.label||'New question')}</span><span class="badge text-bg-light border ms-2" data-section-badge ${q.section?'':'hidden'}>${esc(q.section||'')}</span><span class="badge text-bg-secondary ms-2">${esc((q.type||'short_text').replaceAll('_',' '))}</span></span></button></h2>
        <div id="${collapseId}" class="accordion-collapse collapse ${index===0?'show':''}" aria-labelledby="${headId}" data-bs-parent="#discovery-question-builder"><div class="accordion-body"><div class="discovery-builder-row-head"><div class="discovery-builder-actions"><button type="button" class="btn btn-sm admin-muted-btn" data-up aria-label="Move question up" title="Move up"><i class="bi bi-arrow-up"></i></button><button type="button" class="btn btn-sm admin-muted-btn" data-down aria-label="Move question down" title="Move down"><i class="bi bi-arrow-down"></i></button><button type="button" class="btn btn-sm btn-outline-danger" data-remove aria-label="Remove question" title="Remove question"><i class="bi bi-trash3"></i><span class="discovery-builder-remove-label">Remove</span></button></div></div>
        <label class="form-label">Section heading <span class="text-body-secondary">(optional, groups questions e.g. "1. About your business")</span><input class="form-control" data-section maxlength="120" value="${esc(q.section||'')}"></label>
        <label class="form-label">Question text<input class="form-control" data-label maxlength="240" value="${esc(q.label)}" required></label>
        <div class="discovery-builder-controls"><label class="form-label">Answer type<select class="form-select" data-type>${[['short_text','Short answer'],['long_text','Long answer'],['yes_no','Yes / No'],['single_choice','Choose one'],['checkboxes','Choose all that apply']].map(([v,l])=>`<option value="${v}" ${q.type===v?'selected':''}>${l}</option>`).join('')}</select></label>
        <label class="discovery-builder-required"><input type="checkbox" data-required ${q.required?'checked':''}> Required</label></div>
        <label class="form-label discovery-options-field" data-options-wrap ${optionTypes.has(q.type)?'':'hidden'}>Options <span class="text-body-secondary">(one per line; 2–12)</span><textarea class="form-control" data-options rows="3">${esc((q.options||[]).join('\n'))}</textarea></label>
        <label class="form-label">Help text <span class="text-body-secondary">(optional, supports line breaks &amp; markdown bullets)</span><textarea class="form-control" data-help rows="3" maxlength="1200">${esc(q.help)}</textarea></label></div></div>`;
      row.querySelector('[data-type]').addEventListener('change', e => { row.querySelector('[data-options-wrap]').hidden=!optionTypes.has(e.target.value); sync(); });
      row.querySelector('[data-remove]').addEventListener('click', () => { row.remove(); renumber(); sync(); });
      row.querySelector('[data-up]').addEventListener('click', () => { const previous=row.previousElementSibling; if(previous) root.insertBefore(row,previous); renumber(); sync(); });
      row.querySelector('[data-down]').addEventListener('click', () => { const next=row.nextElementSibling; if(next) root.insertBefore(next,row); renumber(); sync(); });
      row.addEventListener('input', sync); row.addEventListener('change', sync); root.append(row);
    });
    renumber(); sync();
  };
  window.__discoveryRenderQuestions = render;
  const renumber=()=>root.querySelectorAll('.discovery-builder-row').forEach((row,i)=>{ row.querySelector('[data-question-number]').textContent=`Question ${i+1}`; row.querySelector('[data-bs-toggle="collapse"]').dataset.bsTarget=`#discovery-question-builder-collapse-${i}`; row.querySelector('[data-bs-toggle="collapse"]').setAttribute('aria-controls',`discovery-question-builder-collapse-${i}`); row.querySelector('.accordion-header').id=`discovery-question-builder-header-${i}`; row.querySelector('.accordion-collapse').id=`discovery-question-builder-collapse-${i}`; row.querySelector('.accordion-collapse').setAttribute('aria-labelledby',`discovery-question-builder-header-${i}`); });
  const sync=()=>{
    const questions=[...root.querySelectorAll('.discovery-builder-row')].map(row=>({id:row.dataset.id||makeId(),section:row.querySelector('[data-section]').value.trim(),label:row.querySelector('[data-label]').value.trim(),type:row.querySelector('[data-type]').value,required:row.querySelector('[data-required]').checked,help:row.querySelector('[data-help]').value.trim(),options:row.querySelector('[data-options]')?.value.split('\n').map(v=>v.trim()).filter(Boolean)||[]}));
    root.querySelectorAll('.discovery-builder-row').forEach((row,i)=>row.dataset.id=questions[i].id);
    root.querySelectorAll('.discovery-builder-row').forEach((row,i)=>{
      row.querySelector('.discovery-builder-title-preview').textContent=questions[i].label||'New question';
      const secBadge=row.querySelector('[data-section-badge]');
      if(secBadge){ secBadge.textContent=questions[i].section||''; secBadge.hidden=!questions[i].section; }
      const badges=row.querySelectorAll('.discovery-builder-title .badge');
      if(badges.length) badges[badges.length-1].textContent=questions[i].type.replaceAll('_',' ');
    });
    output.value=JSON.stringify(questions);
    add.disabled=questions.length>=35;
  };
  const loadTemplate=()=>{
    render(templates[track.value]||templates.general);
    const framing=framingTemplates[track.value]||framingTemplates.general;
    if(framing){
      ['purpose','intro_note','closing_note'].forEach(key=>{
        const el=document.querySelector(`[data-framing-field="${key}"]`);
        if(el) el.value=framing[key]||'';
      });
    }
  };
  if(!editMode) track.addEventListener('change',loadTemplate);
  add.addEventListener('click',()=>{const q=[...root.querySelectorAll('.discovery-builder-row')].map(row=>({id:row.dataset.id,section:row.querySelector('[data-section]').value,label:row.querySelector('[data-label]').value,type:row.querySelector('[data-type]').value,required:row.querySelector('[data-required]').checked,help:row.querySelector('[data-help]').value,options:row.querySelector('[data-options]')?.value.split('\n').filter(Boolean)||[]}));const lastSec=q.length?q[q.length-1].section||'':'';q.push({id:makeId(),section:lastSec,label:'',type:'short_text',required:false,help:'',options:[]});render(q);});
  const form=document.querySelector('.discovery-editor-form');
  form?.addEventListener('submit', e=>{
    sync();
    const questions=JSON.parse(output.value);
    if(!questions.length||!questions.some(q=>q.required)){e.preventDefault();alert('Add at least one question and mark at least one as required.');return;}
    if(editMode){const submit=form.querySelector('button[type="submit"]');if(submit)submit.disabled=true;}
  });
  if(editMode){try{render(JSON.parse(output.value||'[]'));}catch(_){render(templates.general);}}else loadTemplate();
})();
""".replace("__QUESTION_TEMPLATES__", json.dumps({key: default_discovery_questions(key) for key in ("general", "fintech", "other")})).replace("__FRAMING_TEMPLATES__", json.dumps({key: default_discovery_framing(key) for key in ("general", "fintech", "other")}))


def _group_public_questions(questions: list[dict]) -> list[tuple[str, list[tuple[int, dict]]]]:
    """Group public questions by section while preserving global 1-based numbering."""
    groups: list[tuple[str, list[tuple[int, dict]]]] = []
    section_index: dict[str, int] = {}
    for number, question in enumerate(questions, start=1):
        sec = str(question.get("section") or "").strip() or "Project Questions"
        if sec not in section_index:
            section_index[sec] = len(groups)
            groups.append((sec, []))
        groups[section_index[sec]][1].append((number, question))
    return groups


def _render_public_question(question: dict, value, *, number: int = 1):
    qid = str(question.get("id") or "")
    raw_label = re.sub(r"^\d+\.\s*", "", str(question.get("label") or "Question").strip())
    label = f"{number}. {raw_label or 'Question'}"
    kind = str(question.get("type") or "long_text")
    required = bool(question.get("required"))
    help_text = str(question.get("help") or "")
    field_name = f"answer__{qid}"
    if kind in {"short_text", "long_text"}:
        control = Input(
            field_name,
            input_type="textarea" if kind == "long_text" else "text",
            value=str(value or ""),
            required=required,
            maxlength="5000" if kind == "long_text" else "1200",
            rows="3" if kind == "long_text" else None,
            cls="discovery-textarea",
        ) if kind == "long_text" else Input(field_name, input_type="text", value=str(value or ""), required=required, maxlength="1200", cls="discovery-textarea")
    elif kind == "yes_no":
        control = Div(*[
            Label(Input(field_name, input_type="radio", value=choice, required=required, checked=str(value or "") == choice, cls="form-check-input"), Span(choice.title()), cls="discovery-choice-option")
            for choice in ("yes", "no")
        ], cls="discovery-choice-list")
    else:
        choices = question.get("options") or []
        selected = value if isinstance(value, list) else [value] if value else []
        is_multi = kind == "checkboxes"
        control = Div(*[
            Label(Input(field_name, input_type="checkbox" if is_multi else "radio", value=option, required=required and not is_multi and index == 0 and not selected, checked=option in selected, cls="form-check-input"), Span(option), cls="discovery-choice-option")
            for index, option in enumerate(choices)
        ], cls="discovery-choice-list")
    return Div(
        Label(label + (" *" if required else ""), for_=field_name, cls="form-label"),
        Div(Markdown(help_text, extensions=["tables", "fenced_code", "nl2br"]), cls="form-text discovery-help-markdown") if help_text else "",
        control,
        cls="discovery-question-field",
    )


def _answer_text(value) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) or "Not provided"
    return str(value or "Not provided")


def _meta_cell(label: str, value: str) -> Div:
    return Div(
        Span(label, cls="doc-meta-label"),
        Span(value or "—", cls="doc-meta-value"),
        cls="doc-meta-cell",
    )


def public_discovery_page(token: str, *, message: str = "", values: dict[str, object] | None = None, submitted: bool = False):
    values = values or {}
    item = get_discovery_by_token(token)
    profile = get_site_profile()
    site_name = getattr(profile, "site_name", "") or settings.owner_name
    state = public_discovery_state(item) if item else "invalid"
    submitted = submitted or state == "submitted"
    track = str((item or {}).get("track") or "general")
    framing_defaults = default_discovery_framing(track)
    purpose_text = str((item or {}).get("purpose") or "").strip() or framing_defaults["purpose"]
    intro_text = str((item or {}).get("intro_note") or "").strip() or framing_defaults["intro_note"]
    closing_text = str((item or {}).get("closing_note") or "").strip() or framing_defaults["closing_note"]

    meta_strip = ""
    round_num = int((item or {}).get("round_number") or 1)
    if item and state in {"active", "submitted"}:
        client_label = str(item.get("company") or "").strip() or str(item.get("client_name") or "Client")
        owner_label = getattr(profile, "full_name", "") or settings.owner_name
        expires_label = str(item.get("expires_at") or "")[:10] or "—"
        status_text = "Submitted" if submitted else "Awaiting Response"
        doc_type_label = f"Project Discovery (Round {round_num})" if round_num > 1 else "Project Discovery"
        meta_strip = Div(
            _meta_cell("Prepared For", client_label),
            _meta_cell("Prepared By", owner_label),
            _meta_cell("Document Type", doc_type_label),
            _meta_cell("Status / Expires", f"{status_text} · {expires_label}"),
            cls="doc-meta-strip",
        )

    pdf_cta = None
    if state == "invalid":
        title, body, form_content = "This link is unavailable", "This private project brief link is invalid or no longer available. Please contact the person who shared it with you.", []
    elif state == "expired":
        title, body, form_content = "This link has expired", "Please ask the person who shared this link for a fresh one.", []
    elif state == "closed":
        title, body, form_content = "This link is closed", "This private project brief is no longer accepting responses. Please contact the person who shared it with you.", []
    elif submitted:
        title = str((item or {}).get("project_title") or "Thank you. Your brief is in.")
        body = "Your project information has been received privately. We will review your responses and follow up with a tailored proposal and quotation."
        pdf_cta = A(Icon("file-earmark-pdf"), "Download Completed Brief (PDF)", href=f"/discovery/{token}/pdf", cls="doc-btn-primary")
        form_content = [
            Div(
                Div(
                    Div(cls="doc-section-accent"),
                    H2("Brief Submitted Successfully", cls="doc-section-title"),
                    cls="doc-section-head",
                ),
                Div(
                    Div(Icon("check-circle-fill"), cls="discovery-success-icon"),
                    P("You can download a branded PDF copy of your submitted questionnaire and answers below.", cls="doc-subtitle mb-3"),
                    pdf_cta,
                    cls="doc-card-body",
                ),
                cls="doc-card",
            )
        ]
    else:
        title = str((item or {}).get("project_title") or "Initial Project Discovery Questionnaire")
        body = purpose_text
        pdf_cta = A(Icon("file-earmark-pdf"), "Download PDF", href=f"/discovery/{token}/pdf", cls="doc-btn-ghost discovery-hero-pdf-btn")
        questions = item.get("questions") or default_discovery_questions(track)
        grouped = _group_public_questions(questions)

        section_cards = [
            Div(
                Div(
                    Div(cls="doc-section-accent"),
                    H2(section_title, cls="doc-section-title"),
                    cls="doc-section-head",
                ),
                Div(
                    Div(*[_render_public_question(q, values.get(f"answer__{q['id']}", ""), number=num) for num, q in section_items], cls="discovery-form-section mt-0"),
                    cls="doc-card-body",
                ),
                cls="doc-card",
            )
            for section_title, section_items in grouped
        ]

        form_content = [
            Div(
                Div(
                    Div(cls="doc-section-accent"),
                    H2("Introduction", cls="doc-section-title"),
                    cls="doc-section-head",
                ),
                Div(Markdown(intro_text, extensions=["tables", "fenced_code", "nl2br"]), cls="doc-card-body"),
                cls="doc-card",
            ) if intro_text else "",
            Form(
                Div(
                    Div(
                        Div(cls="doc-section-accent"),
                        H2("Contact Information", cls="doc-section-title"),
                        cls="doc-section-head",
                    ),
                    Div(
                        Row(
                            Col(Input("client_name", input_type="text", label="Your name", value=str(values.get("client_name") or item.get("client_name") or ""), required=True, maxlength="120", autocomplete="name"), span=12, md=6),
                            Col(Input("client_email", input_type="email", label="Email address", value=str(values.get("client_email") or item.get("client_email") or ""), required=True, maxlength="254", autocomplete="email"), span=12, md=6),
                            Col(Input("company", input_type="text", label="Organization / Business name (optional)", value=str(values.get("company") or item.get("company") or ""), maxlength="160", autocomplete="organization"), span=12),
                            cls="g-3",
                        ),
                        cls="doc-card-body",
                    ),
                    cls="doc-card",
                ),
                *section_cards,
                Div(
                    Input("website", input_type="text", tabindex="-1", autocomplete="off", aria_label="Leave this field blank", cls="discovery-honeypot"),
                    Div(
                        Div(cls="doc-section-accent"),
                        H2("Submit Discovery Questionnaire", cls="doc-section-title text-white"),
                        cls="doc-section-head border-secondary border-opacity-25",
                    ),
                    Div(
                        Div(Markdown(closing_text, extensions=["tables", "fenced_code", "nl2br"]), cls="discovery-closing-copy mb-3") if closing_text else "",
                        P("Please don't include passwords, card details, bank credentials, BVN/NIN values, or identity document numbers.", cls="discovery-privacy-note"),
                        Button(Icon("send"), "Submit Discovery Questionnaire", type="submit", cls="doc-btn-primary"),
                        P("Your answers are shared privately with the person who sent you this link.", cls="discovery-submit-footnote mt-3 mb-0"),
                        cls="doc-card-body",
                    ),
                    cls="doc-card discovery-submit-zone",
                ),
                action=f"/discovery/{token}/submit",
                method="post",
                cls="discovery-form discovery-form-stack",
            ),
        ]

    status_pill_cls = "accepted" if submitted else ("expired" if state in {"expired", "closed", "invalid"} else "sent")
    status_pill_label = "Submitted" if submitted else ("Unavailable" if state in {"expired", "closed", "invalid"} else "Awaiting Response")

    return (
        *SEO(
            robots="noindex, nofollow",
            title=f"Project Discovery | {site_name}",
            description="A private project brief.",
            url=f"{settings.base_url}/discovery/{token}",
            image=f"{settings.base_url}/assets/og-share-card.png?v=20261228",
        ),
        Meta(property="og:image:alt", content="Olorundare Micheal — Project Discovery Brief"),
        Meta(property="og:image:width", content="1200"),
        Meta(property="og:image:height", content="630"),
        Meta(property="og:image:type", content="image/png"),
        Link(rel="stylesheet", href="/assets/css/doc-portal.css?v=20261203h"),
        Link(rel="stylesheet", href="/assets/css/discovery.css?v=20261228a"),
        Meta(name="referrer", content="no-referrer"),
        Div(
            Div(
                Div(
                    Div(
                        _doc_logo_mark(profile),
                        Div(
                            Span((getattr(profile, "site_name", "") or "").replace(" Portfolio", "").strip().split(None, 1)[0] if (getattr(profile, "site_name", "") or "").replace(" Portfolio", "").strip() else settings.owner_name.split(None, 1)[0], cls="doc-brand-name"),
                            Span(getattr(profile, "role", "") or "Full-Stack Developer", cls="doc-brand-role"),
                            cls="doc-brand-text",
                        ),
                        cls="doc-brand-identity",
                    ),
                    Span("Project Discovery", cls="doc-type-badge"),
                    cls="doc-brand-bar-inner",
                ),
                cls="doc-brand-bar",
            ),
            Div(
                Div(
                    Span("INITIAL PROJECT DISCOVERY QUESTIONNAIRE", cls="doc-kicker"),
                    H1(title, cls="doc-title"),
                    P(Strong("Purpose: "), body, cls="doc-subtitle") if state == "active" and not submitted else P(body, cls="doc-subtitle"),
                    Div(
                        Span(status_pill_label, cls=f"doc-status-pill {status_pill_cls}"),
                        Span(f"Round {round_num} · Follow-up", cls="doc-status-pill draft") if round_num > 1 else "",
                        pdf_cta if (pdf_cta and state == "active" and not submitted) else "",
                        cls="doc-status-row",
                    ),
                    cls="doc-hero",
                ),
                meta_strip,
                P(message, cls="discovery-alert") if message else "",
                *form_content,
                P(f"A private project conversation with {settings.owner_name}.", cls="discovery-footer"),
                cls="doc-page",
            ),
            cls="doc-shell discovery-doc-shell",
            data_bs_theme="light",
        ),
    )
