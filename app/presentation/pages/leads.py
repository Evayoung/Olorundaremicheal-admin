"""Signal Hunter Lead Generator — Faststrap workspace and lead detail with AI Outreach Studio."""

from __future__ import annotations

from urllib.parse import quote

from fasthtml.common import A, Div, Form, H2, H3, H4, Input, Label, P, Span, Strong, Textarea
from faststrap import Badge, Button, Card, Col, EmptyState, Fx, Icon, Input as FastInput, Modal, Row, SEO, Select, Spinner, StatCard, StatusBadge

from app.config import settings
from app.infrastructure.lead_hunt_service import SOURCE_LABELS
from app.infrastructure.lead_repository import get_lead, leads_storage_state, list_leads
from app.presentation.page_helpers import loading_action_button, status_alert, toggle_pill_group
from app.presentation.shell import page_frame
from app.security import csrf_token_context


def _score_badge(score: int) -> Badge:
    if score >= 65:
        return Badge(f"{score} · HOT", variant="danger", pill=True)
    if score >= 40:
        return Badge(f"{score} · WARM", variant="warning", pill=True)
    return Badge(f"{score} · LOW", variant="secondary", pill=True)


def _status_badge(status: str) -> StatusBadge:
    mapping = {
        "new": ("New", "info"),
        "researched": ("Researched", "warning"),
        "contacted": ("Contacted", "primary"),
        "replied": ("Replied", "success"),
        "converted": ("Converted", "success"),
        "archived": ("Archived", "neutral"),
    }
    label, tone = mapping.get(status, (status.title(), "neutral"))
    return StatusBadge(label, status=tone, show_dot=True, pill=True)


def _add_lead_modal() -> Modal:
    return Modal(
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Row(
                Col(FastInput("business_name", label="Business / Company Name", required=True, placeholder="e.g. Zenith Dental Clinic"), span=12, md=6),
                Col(FastInput("contact_name", label="Contact Name (optional)", placeholder="e.g. Dr. Musa"), span=12, md=6),
                Col(FastInput("email", input_type="email", label="Email (optional)", placeholder="hello@clinic.com"), span=12, md=6),
                Col(FastInput("phone", label="Phone / WhatsApp (optional)", placeholder="+234... / +44..."), span=12, md=6),
                Col(FastInput("website", label="Website URL (auto-scanned for signals)", placeholder="https://example.com"), span=12, md=6),
                Col(FastInput("location", label="City / Country", id="manual-lead-location", placeholder="e.g. London, UK or Lagos"), span=12, md=6),
                Col(FastInput("category", label="Niche / Role", placeholder="e.g. Healthcare, SaaS, E-commerce"), span=12),
                Col(FastInput("notes", input_type="textarea", rows="3", label="Notes", placeholder="Context or pain points observed..."), span=12),
                cls="g-3",
            ),
            Div(id="add-lead-feedback", cls="mt-3"),
            Div(
                Button("Cancel", type="button", variant="secondary", **{"data_bs_dismiss": "modal"}),
                loading_action_button("Save & Scan Signals", endpoint="/leads/create", target="#add-lead-feedback", button_cls="btn btn-primary"),
                cls="d-flex justify-content-end gap-2 mt-3",
            ),
            action="/leads/create",
            method="post",
            hx_post="/leads/create",
            hx_target="#add-lead-feedback",
            hx_swap="innerHTML",
        ),
        modal_id="addLeadModal",
        title="Add Lead Manually",
        centered=True,
        size="lg",
    )


def leads_workspace_page(*, status: str = "all", source: str = "all", search: str = "", message: str = "", tone: str = "info") -> tuple:
    storage_state = leads_storage_state()
    all_leads = list_leads() if storage_state == "ready" else ()
    filtered = list_leads(status=status, source_type=source, search=search) if storage_state == "ready" else ()

    hot_count = sum(1 for item in all_leads if int(item.get("signal_score") or 0) >= 65)
    contacted_count = sum(1 for item in all_leads if item.get("status") == "contacted")
    won_count = sum(1 for item in all_leads if item.get("status") in {"replied", "converted"})

    kpis = Row(
        Col(StatCard("Total Leads", str(len(all_leads)), icon="bullseye"), span=12, md=6, lg=3),
        Col(StatCard("Hot Signals (65+)", str(hot_count), icon="fire", variant="danger"), span=12, md=6, lg=3),
        Col(StatCard("Contacted", str(contacted_count), icon="send-check", variant="primary"), span=12, md=6, lg=3),
        Col(StatCard("Replied / Converted", str(won_count), icon="trophy", variant="success"), span=12, md=6, lg=3),
        cls="g-3 mb-4 admin-lead-kpis",
    )

    hunt_card = Card(
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Div(
                Div(
                    H3("Hunt Client Signals", cls="admin-subsection-title mb-1"),
                    P("Switch between foreign/remote contract feeds and local business directories. Duplicates are skipped automatically.", cls="admin-module-copy small mb-0"),
                ),
                Button(Icon("plus-lg", cls="me-1"), "Add Lead Manually", type="button", cls="btn btn-sm admin-muted-btn admin-lead-action", **{"data_bs_toggle": "modal", "data_bs_target": "#addLeadModal"}),
                cls="d-flex justify-content-between align-items-start flex-wrap gap-2 mb-3",
            ),
            Row(
                Col(
                    Select(
                        "source_type",
                        ("remotive", "Remotive (Remote Tech Jobs)"),
                        ("remoteok", "RemoteOK (Global Remote)"),
                        ("hn_freelance", "Hacker News (Hiring / Freelance)"),
                        ("github", "GitHub (Open Help / Startups)"),
                        ("google_places", "Google Places (Local & Foreign Biz)"),
                        label="Signal Source",
                    ),
                    span=12, md=4,
                ),
                Col(
                    FastInput("query", label="Niche / Keywords", value="python", placeholder="e.g. python, fastapi, ai, clinic, restaurant"),
                    span=12, md=4,
                ),
                Col(
                    FastInput("location", label="Location (for Google Places)", id="hunt-location", placeholder="e.g. London, UK or Austin, TX"),
                    span=12, md=4,
                ),
                cls="g-3",
            ),
            Div(
                loading_action_button("Hunt Signals Now", endpoint="/leads/hunt", target="#leads-hunt-feedback"),
                Div(id="leads-hunt-feedback", cls="flex-grow-1"),
                cls="d-flex align-items-center flex-wrap gap-3 mt-3",
            ),
            action="/leads/hunt",
            method="post",
            hx_post="/leads/hunt",
            hx_target="#leads-hunt-feedback",
            hx_swap="innerHTML",
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    status_tabs = [
        ("all", "All"),
        ("new", "New"),
        ("researched", "Researched"),
        ("contacted", "Contacted"),
        ("replied", "Replied"),
        ("converted", "Converted"),
    ]
    filter_bar = Form(
        Div(
            *[
                A(
                    label,
                    href=f"/leads?status={val}&source={source}&search={quote(search)}",
                    cls=f"admin-filter-chip admin-lead-filter-chip{' active' if status == val else ''}",
                )
                for val, label in status_tabs
            ],
            cls="d-flex flex-wrap gap-2 mb-3",
        ),
        Row(
            Col(
                    Select(
                    "source",
                    ("all", "All sources", source == "all"),
                    *[(k, v, source == k) for k, v in SOURCE_LABELS.items()],
                        label="Filter by source",
                ),
                span=12, md=4,
            ),
            Col(FastInput("search", label="Search leads", value=search, placeholder="Search business, role, city, or notes..."), span=12, md=6),
            Col(Button("Filter", type="submit", cls="btn admin-module-btn w-100"), span=12, md=2),
            Input(type="hidden", name="status", value=status),
            cls="g-2",
        ),
        action="/leads",
        method="get",
        cls="mb-4",
    )

    cards = []
    for item in filtered:
        lid = str(item.get("id") or "")
        signals = item.get("signals") or []
        top_sig = signals[0] if signals and isinstance(signals[0], dict) else None
        sig_text = str(top_sig.get("evidence") or "")[:120] if top_sig else (str(item.get("notes") or "")[:120] or "No signals scanned yet.")
        cards.append(
            Col(
                Card(
                    Div(
                        _score_badge(int(item.get("signal_score") or 0)),
                        _status_badge(str(item.get("status") or "new")),
                        cls="d-flex justify-content-between align-items-center gap-2 mb-2",
                    ),
                    H4(str(item.get("business_name") or "Lead"), cls="admin-project-title mb-1"),
                    P(" · ".join(v for v in (str(item.get("category") or ""), str(item.get("location") or "")) if v) or SOURCE_LABELS.get(str(item.get("source_type") or ""), "Lead"), cls="admin-project-meta small mb-2"),
                    P(sig_text, cls="admin-module-copy small mb-3"),
                    Div(
                        Badge(SOURCE_LABELS.get(str(item.get("source_type") or "manual"), "Lead"), variant="secondary"),
                        A("Open Lead →", href=f"/leads/{lid}", cls="btn btn-sm admin-module-btn admin-lead-action ms-auto"),
                        cls="d-flex align-items-center gap-2 mt-auto",
                    ),
                    cls=[Fx.base, Fx.fade_in, Fx.hover_lift, "admin-surface-card h-100 d-flex flex-column"],
                ),
                span=12, md=6, lg=4,
            )
        )

    storage_notice = ""
    if storage_state == "unconfigured":
        storage_notice = EmptyState(icon="exclamation-circle", title="Supabase not configured", description="Configure the Supabase service role before using Lead Hunter.")
    elif storage_state == "migration_required":
        storage_notice = EmptyState(icon="database-exclamation", title="Apply the Lead Hunter migration", description="Run app/infrastructure/sql/018_leads_pipeline.sql in the Supabase SQL Editor to enable /leads.")
    elif storage_state == "unavailable":
        storage_notice = EmptyState(icon="exclamation-circle", title="Leads storage unavailable", description="Could not reach Supabase right now.")

    body = [
        kpis,
        status_alert("Lead Hunter", message, tone) if message else "",
        storage_notice if storage_state != "ready" else Div(
            hunt_card,
            filter_bar,
            Row(*cards, cls="g-4") if cards else EmptyState(icon="bullseye", title="No leads matching these filters", description="Run 'Hunt Signals Now' above or add a lead manually."),
        ),
    ]

    return (
        *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | Signal Hunter Leads", url=f"{settings.base_url}/leads"),
        *page_frame(*body, current="/leads", title="Lead Signal Hunter"),
        _add_lead_modal(),
    )


def lead_detail_page(lead_id: str, *, message: str = "", tone: str = "info") -> tuple:
    lead = get_lead(lead_id)
    if not lead:
        return (
            *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | Lead Not Found"),
            *page_frame(
                EmptyState(icon="bullseye", title="Lead not found", description="This lead may have been deleted.", action=A("Back to Leads", href="/leads", cls="btn admin-module-btn mt-3")),
                current="/leads",
                title="Lead Not Found",
            ),
        )

    back_link = A(
        Icon("arrow-left", cls="me-2"),
        "Back to Lead Hunter",
        Spinner(size="sm", cls="admin-back-spinner ms-2"),
        href="/leads",
        cls="admin-back-link mb-3",
    )

    biz = str(lead.get("business_name") or "Lead")
    contact = str(lead.get("contact_name") or biz)
    email = str(lead.get("email") or "")
    phone = str(lead.get("phone") or "")
    website = str(lead.get("website") or "")
    source_url = str(lead.get("source_url") or "")
    category = str(lead.get("category") or "")

    discovery_href = f"/discovery/new?lead_id={quote(lead_id)}&client_name={quote(contact)}&client_email={quote(email)}&company={quote(biz)}&project_title={quote(f'{biz} — Project Discovery')}"
    deal_href = f"/deals?lead_id={quote(lead_id)}&client_name={quote(contact)}&client_email={quote(email)}&client_phone={quote(phone)}&company={quote(biz)}&project_title={quote(category or biz)}"

    snapshot_card = Card(
        Div(
            _score_badge(int(lead.get("signal_score") or 0)),
            _status_badge(str(lead.get("status") or "new")),
            cls="d-flex gap-2 mb-3",
        ),
        H2(biz, cls="admin-section-title fs-5 mb-1"),
        P(" · ".join(v for v in (category, str(lead.get("location") or "")) if v), cls="admin-project-meta small mb-3"),
        Div(
            Div(Span("Contact", cls="admin-field-label"), Strong(contact or "—")),
            Div(Span("Email", cls="admin-field-label"), Strong(email or "Not listed")),
            Div(Span("Phone", cls="admin-field-label"), Strong(phone or "Not listed")),
            Div(Span("Website", cls="admin-field-label"), A(website, href=website if website.startswith(("http://", "https://")) else f"https://{website}", target="_blank", rel="noopener noreferrer", cls="text-info small") if website else Strong("None")),
            Div(Span("Source Link", cls="admin-field-label"), A("View Original Listing ↗", href=source_url, target="_blank", rel="noopener noreferrer", cls="text-info small") if source_url.startswith(("http://", "https://")) else Strong("Manual")),
            cls="admin-field-grid mb-4",
        ),
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Select(
                "status",
                ("new", "New", lead.get("status") == "new"),
                ("researched", "Researched", lead.get("status") == "researched"),
                ("contacted", "Contacted", lead.get("status") == "contacted"),
                ("replied", "Replied", lead.get("status") == "replied"),
                ("converted", "Converted", lead.get("status") == "converted"),
                ("archived", "Archived", lead.get("status") == "archived"),
                label="Pipeline Status",
            ),
            FastInput("notes", input_type="textarea", rows="3", label="Notes", value=str(lead.get("notes") or "")),
            loading_action_button("Update Lead", endpoint=f"/leads/{lead_id}/status", target="#lead-status-feedback", button_cls="btn btn-sm admin-module-btn mt-2"),
            Div(id="lead-status-feedback", cls="mt-2"),
            action=f"/leads/{lead_id}/status",
            method="post",
            hx_post=f"/leads/{lead_id}/status",
            hx_target="#lead-status-feedback",
            hx_swap="innerHTML",
            cls="mb-4",
        ),
        Div(
            P("Convert to Client Pipeline", cls="admin-subsection-title mb-2"),
            Div(
                A(Icon("clipboard2-check", cls="me-1"), "Send to Discovery", href=discovery_href, cls="btn btn-sm btn-outline-primary admin-lead-action"),
                A(Icon("briefcase", cls="me-1"), "Convert to Deal", href=deal_href, cls="btn btn-sm btn-outline-success admin-lead-action"),
                cls="d-flex flex-wrap gap-2 mb-3",
            ),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Button(Icon("trash3", cls="me-1"), "Delete Lead", type="submit", variant="danger", outline=True, size="sm", cls="admin-lead-action"),
                action=f"/leads/{lead_id}/delete",
                method="post",
                onsubmit="return confirm('Delete this lead permanently?')",
            ),
        ),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card h-100"],
    )

    signals = lead.get("signals") or []
    signal_items = [
        Div(
            Badge(str(s.get("type") or "SIGNAL"), variant="warning", cls="me-2"),
            Strong(str(s.get("label") or "")),
            P(str(s.get("evidence") or ""), cls="admin-module-copy small mt-1 mb-0"),
            cls="py-2 border-bottom border-secondary border-opacity-25",
        )
        for s in signals if isinstance(s, dict)
    ]

    signals_card = Card(
        Div(
            H3("Detected Pain & Buying Signals", cls="admin-subsection-title mb-0"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                loading_action_button("Re-Scan Website", endpoint=f"/leads/{lead_id}/analyze", target="#lead-analyze-feedback", button_cls="btn btn-sm admin-muted-btn"),
                action=f"/leads/{lead_id}/analyze",
                method="post",
                hx_post=f"/leads/{lead_id}/analyze",
                hx_target="#lead-analyze-feedback",
                hx_swap="innerHTML",
            ),
            cls="d-flex justify-content-between align-items-center mb-3",
        ),
        Div(id="lead-analyze-feedback", cls="mb-2"),
        Div(*signal_items) if signal_items else P("No website signals scanned yet. Add a website URL or click Re-Scan Website.", cls="admin-module-copy small mb-0"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    outreach_card = Card(
        H3("✨ AI Outreach Studio", cls="admin-subsection-title mb-1"),
        P("Generate a personalized WhatsApp or Email opener referencing this prospect's exact signals.", cls="admin-module-copy small mb-3"),
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Div(
                Label("Channel", cls="admin-form-label"),
                toggle_pill_group("channel", [("whatsapp", "WhatsApp (Direct)"), ("email", "Cold Email")], selected_value="whatsapp"),
                cls="admin-form-group mb-3",
            ),
            loading_action_button("Generate Personalized Outreach", endpoint=f"/leads/{lead_id}/outreach", target="#lead-outreach-result"),
            action=f"/leads/{lead_id}/outreach",
            method="post",
            hx_post=f"/leads/{lead_id}/outreach",
            hx_target="#lead-outreach-result",
            hx_swap="innerHTML",
        ),
        Div(id="lead-outreach-result", cls="mt-3"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    history = lead.get("outreach_log") or []
    history_items = [
        Div(
            Div(
                Badge(str(entry.get("channel") or "outreach").upper(), variant="primary", cls="me-2"),
                Span(str(entry.get("sent_at") or "")[:16].replace("T", " "), cls="small text-body-secondary"),
                cls="mb-1",
            ),
            P(str(entry.get("message") or ""), cls="admin-module-copy small mb-0"),
            cls="py-2 border-bottom border-secondary border-opacity-25",
        )
        for entry in history if isinstance(entry, dict)
    ]
    history_card = Card(
        H3(f"Outreach History ({len(history_items)})", cls="admin-subsection-title mb-2"),
        Div(*history_items) if history_items else P("No outreach logged yet.", cls="admin-module-copy small mb-0"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card"],
    )

    return (
        *SEO(robots="noindex, nofollow", title=f"{settings.app_name} | {biz}"),
        *page_frame(
            back_link,
            status_alert("Lead", message, tone) if message else "",
            Row(
                Col(snapshot_card, span=12, lg=4),
                Col(signals_card, outreach_card, history_card, span=12, lg=8),
                cls="g-4",
            ),
            current="/leads",
            title=biz,
        ),
    )
