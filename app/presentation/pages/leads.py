"""Signal Hunter Lead Generator — Faststrap workspace and lead detail with AI Outreach Studio."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fasthtml.common import A, Div, Form, H2, H3, H4, Input, Label, P, Span, Strong, Textarea
from faststrap import Badge, Button, Card, Checkbox, Col, EmptyState, Fx, Icon, Input as FastInput, Modal, Row, SEO, Select, Spinner, StatCard, StatusBadge

from app.config import settings
from app.infrastructure.lead_hunt_service import SOURCE_LABELS
from app.infrastructure.lead_repository import get_lead, leads_storage_state, list_due_leads, list_leads
from app.presentation.page_helpers import loading_action_button, status_alert, toggle_pill_group
from app.presentation.shell import page_frame
from app.security import csrf_token_context


_LOCAL_TZ = ZoneInfo("Africa/Lagos")


def _weekly_activity_counts(leads: tuple[dict, ...]) -> tuple[dict[str, int], str]:
    today = datetime.now(_LOCAL_TZ).date()
    first_day = today - timedelta(days=6)
    events_by_type = {
        "research_checked": "reviewed",
        "outreach_sent": "contacted",
        "reply_received": "replies",
        "qualified": "qualified",
        "discovery_created": "discoveries",
        "proposal_sent": "proposals",
        "project_signed": "signed",
        "project_paid": "paid",
        "lost": "lost",
    }
    counts = {key: 0 for key in events_by_type.values()}
    qualified_leads: set[str] = set()
    reply_delays: list[float] = []
    for lead in leads:
        lead_id = str(lead.get("id") or "")
        events = lead.get("activity_log") or []
        if not isinstance(events, list):
            continue
        for event in events:
            if not isinstance(event, dict) or event.get("type") not in events_by_type:
                continue
            try:
                stamp_text = str(event.get("occurred_at") or "")
                stamp = datetime.fromisoformat(stamp_text.replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                local_day = stamp.astimezone(_LOCAL_TZ).date()
            except (ValueError, TypeError):
                continue
            if first_day <= local_day <= today:
                key = events_by_type[event["type"]]
                if key == "qualified":
                    qualified_leads.add(lead_id)
                else:
                    counts[key] += 1
                    if key == "replies":
                        sent_stamps = []
                        for candidate in events:
                            if not isinstance(candidate, dict) or candidate.get("type") != "outreach_sent":
                                continue
                            try:
                                sent_at = datetime.fromisoformat(str(candidate.get("occurred_at") or "").replace("Z", "+00:00"))
                                if sent_at.tzinfo is None:
                                    sent_at = sent_at.replace(tzinfo=timezone.utc)
                                sent_stamps.append(sent_at.astimezone(timezone.utc))
                            except (ValueError, TypeError):
                                continue
                        prior_sends = [sent_at for sent_at in sent_stamps if sent_at <= stamp.astimezone(timezone.utc)]
                        if prior_sends:
                            reply_delays.append(max(0.0, (stamp.astimezone(timezone.utc) - max(prior_sends)).total_seconds() / 86400))
    counts["qualified"] = len(qualified_leads)
    counts["median_reply_days"] = round(median(reply_delays), 1) if reply_delays else 0
    return counts, f"Last 7 days · {first_day:%d %b}–{today:%d %b %Y} (Lagos time) · loaded lead sample (max 150)"


def _local_timestamp(value: str) -> str:
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(_LOCAL_TZ).strftime("%d %b %Y, %H:%M")
    except (ValueError, TypeError):
        return value[:16].replace("T", " ")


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
                Col(FastInput("website", label="Website URL (optional)", placeholder="https://example.com"), span=12, md=6),
                Col(FastInput("location", label="City / Country", id="manual-lead-location", placeholder="e.g. London, UK or Lagos"), span=12, md=6),
                Col(FastInput("category", label="Niche / Role", placeholder="e.g. Healthcare, SaaS, E-commerce"), span=12),
                Col(FastInput("observed_at", input_type="date", label="Date evidence checked"), span=12, md=6),
                Col(FastInput("evidence_url", label="Evidence URL", placeholder="Public page or request URL you reviewed"), span=12, md=6),
                Col(
                    Select(
                        "offer_key",
                        ("", "Choose a service fit", True),
                        ("education_workflow", "Education workflow tools"),
                        ("operations_portal", "Small-team operations portal"),
                        label="Service fit",
                    ),
                    span=12, md=6,
                ),
                Col(
                    Select(
                        "contact_route",
                        ("unknown", "Not checked yet", True),
                        ("email", "Email"),
                        ("whatsapp", "WhatsApp"),
                        ("phone", "Phone"),
                        ("referral", "Referral"),
                        ("public_form", "Public contact form"),
                        ("platform", "Public project platform"),
                        ("other", "Other"),
                        label="Best contact route",
                    ),
                    span=12, md=6,
                ),
                Col(FastInput("contact_route_detail", label="Contact route detail", placeholder="Optional public route or introduction context"), span=12, md=6),
                Col(FastInput("fit_note", input_type="textarea", rows="2", label="Why this may fit", placeholder="A specific, checked reason this prospect fits the selected service"), span=12),
                Col(FastInput("next_action", label="Next action", placeholder="e.g. Review the public brief and draft a short note"), span=12, md=6),
                Col(FastInput("next_action_at", input_type="date", label="Next action date"), span=12, md=6),
                Col(FastInput("notes", input_type="textarea", rows="3", label="Notes", placeholder="Context or pain points observed..."), span=12),
                Col(Checkbox("analyze_site", label="I reviewed this URL and want to scan it for technical signals", value="true"), span=12),
                cls="g-3",
            ),
            Div(id="add-lead-feedback", cls="mt-3"),
            Div(
                Button("Cancel", type="button", variant="secondary", **{"data_bs_dismiss": "modal"}),
                loading_action_button("Save Lead", endpoint="/leads/create", target="#add-lead-feedback", button_cls="btn btn-primary"),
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


def leads_workspace_page(*, status: str = "all", source: str = "all", search: str = "", message: str = "", tone: str = "info", saved_sources: tuple[dict, ...] = (), review_offer: str = "all", review_audience: str = "all", review_source: str = "all") -> tuple:
    storage_state = leads_storage_state()
    all_leads = list_leads() if storage_state == "ready" else ()
    filtered = list_leads(status=status, source_type=source, search=search) if storage_state == "ready" else ()
    review_leads = tuple(
        lead for lead in all_leads
        if (review_offer == "all" or str(lead.get("offer_key") or "") == review_offer)
        and (review_audience == "all" or str(lead.get("category") or "") == review_audience)
        and (review_source == "all" or str(lead.get("source_type") or "") == review_source)
    )
    weekly_counts, weekly_label = _weekly_activity_counts(review_leads)
    reply_ratio = f"{weekly_counts['replies']}/{weekly_counts['contacted']}" if weekly_counts["contacted"] else "not enough outreach data"
    qualified_ratio = f"{weekly_counts['qualified']}/{weekly_counts['replies']}" if weekly_counts["replies"] else "not enough reply data"
    due_leads = list_due_leads()
    current_day = datetime.now(_LOCAL_TZ).date()
    due_groups: dict[str, list] = {"Overdue": [], "Today": [], "Upcoming": []}
    for due_lead in due_leads:
        if due_lead.get("do_not_contact") or due_lead.get("status") in {"converted", "archived"}:
            continue
        activity_log = due_lead.get("activity_log") or []
        if isinstance(activity_log, list) and any(
            isinstance(event, dict) and event.get("type") == "next_action_completed"
            and str(event.get("completed_for") or "") == str(due_lead.get("next_action_at") or "")
            for event in activity_log
        ):
            continue
        try:
            due_date = datetime.fromisoformat(str(due_lead.get("next_action_at") or "").replace("Z", "+00:00"))
            if due_date.tzinfo is None:
                due_date = due_date.replace(tzinfo=timezone.utc)
            day = due_date.astimezone(_LOCAL_TZ).date()
        except (ValueError, TypeError):
            due_groups["Upcoming"].append(due_lead)
            continue
        due_groups["Overdue" if day < current_day else "Today" if day == current_day else "Upcoming"].append(due_lead)

    kpis = Row(
        Col(StatCard("Evidence Checks", str(weekly_counts["reviewed"]), icon=Icon("journal-check"), icon_bg="bg-info bg-opacity-10 text-info", cls="admin-surface-card h-100"), span=12, md=6, lg=3),
        Col(StatCard("Outreach Sent", str(weekly_counts["contacted"]), icon=Icon("send-check"), icon_bg="bg-primary bg-opacity-10 text-primary", cls="admin-surface-card h-100"), span=12, md=6, lg=3),
        Col(StatCard("Replies", str(weekly_counts["replies"]), icon=Icon("chat-dots"), icon_bg="bg-success bg-opacity-10 text-success", cls="admin-surface-card h-100"), span=12, md=6, lg=3),
        Col(StatCard("Qualified Conversations", str(weekly_counts["qualified"]), icon=Icon("person-check"), icon_bg="bg-success bg-opacity-10 text-success", cls="admin-surface-card h-100"), span=12, md=6, lg=3),
        cls="g-3 mb-4 admin-lead-kpis",
    )

    due_items = []
    for group_name, group_rows in due_groups.items():
        for due_lead in group_rows[:10]:
            lead_id = str(due_lead.get("id") or "")
            due_items.append(Div(
                Div(
                    Badge(group_name, variant="danger" if group_name == "Overdue" else "warning" if group_name == "Today" else "secondary"),
                    A(str(due_lead.get("business_name") or "Lead"), href=f"/leads/{lead_id}", cls="ms-2 fw-semibold"),
                    P(f"{str(due_lead.get('next_action') or 'Next action')[:100]} · {str(due_lead.get('next_action_at') or '')[:10]}", cls="admin-module-copy small mb-0 mt-1"),
                    cls="flex-grow-1",
                ),
                Form(
                    Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                    Button("Complete", type="submit", cls="btn btn-sm admin-muted-btn"),
                    action=f"/leads/{lead_id}/next-action/complete", method="post",
                    hx_post=f"/leads/{lead_id}/next-action/complete", hx_target="#due-action-feedback", hx_swap="innerHTML",
                ),
                cls="d-flex flex-wrap align-items-center gap-2 py-2 border-bottom border-secondary border-opacity-25",
            ))
    due_card = Card(
        H3("Next Action Queue", cls="admin-subsection-title mb-1"),
        P("Due dates shown in Lagos time. Archived, converted, and suppressed prospects are excluded from reminders.", cls="admin-module-copy small mb-2"),
        *(due_items or [EmptyState(icon="calendar-check", title="No dated actions", description="Set a next action and date on a lead to see it here.")]),
        Div(id="due-action-feedback", cls="mt-2"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    source_rows = []
    for saved in saved_sources:
        source_id = str(saved.get("id") or "")
        source_rows.append(Div(
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Input(type="hidden", name="source_id", value=source_id),
                FastInput("name", label="Preset name", value=str(saved.get("name") or ""), required=True, id=f"saved-{source_id}-name"),
                Select("source_type", *[(key, SOURCE_LABELS.get(key, key), saved.get("source_type") == key) for key in ("remotive", "remoteok", "hn_freelance", "github", "manual")], label="Source", id=f"saved-{source_id}-source"),
                FastInput("query", label="Keywords", value=str(saved.get("query") or ""), required=True, id=f"saved-{source_id}-query"),
                FastInput("location", label="Geography", value=str(saved.get("location") or ""), id=f"saved-{source_id}-location"),
                FastInput("target_service", label="Offer / audience note", value=str(saved.get("target_service") or ""), id=f"saved-{source_id}-target"),
                Button("Save changes", type="submit", cls="btn btn-sm admin-muted-btn"),
                action="/leads/sources/save", method="post", hx_post="/leads/sources/save", hx_target="#saved-hunt-feedback", hx_swap="innerHTML",
                cls="d-grid gap-2 flex-grow-1",
            ),
                Form(Input(type="hidden", name="_csrf", value=csrf_token_context.get()), loading_action_button("Run", endpoint=f"/leads/sources/{source_id}/run", target="#saved-hunt-feedback", button_cls="btn btn-sm admin-module-btn"), action=f"/leads/sources/{source_id}/run", method="post", hx_post=f"/leads/sources/{source_id}/run", hx_target="#saved-hunt-feedback", hx_swap="innerHTML") if saved.get("active") and saved.get("source_type") != "manual" else P("Paused", cls="small text-body-secondary mb-0"),
                Form(Input(type="hidden", name="_csrf", value=csrf_token_context.get()), Input(type="hidden", name="active", value="false" if saved.get("active") else "true"), Button("Pause" if saved.get("active") else "Enable", type="submit", cls="btn btn-sm admin-muted-btn"), action=f"/leads/sources/{source_id}/toggle", method="post", hx_post=f"/leads/sources/{source_id}/toggle", hx_target="#saved-hunt-feedback", hx_swap="innerHTML"),
                cls="d-flex align-items-center flex-wrap gap-2 justify-content-between py-2 border-bottom border-secondary border-opacity-25"))
    source_form = Form(
        Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
        Row(
            Col(FastInput("name", label="Preset name", required=True, placeholder="e.g. UK education workflow teams", id="new-saved-hunt-name"), span=12, md=6),
            Col(Select("source_type", ("remotive", "Remotive contracts"), ("remoteok", "RemoteOK contracts"), ("hn_freelance", "HN public requests"), ("github", "GitHub research"), ("manual", "Manual research"), label="Source", id="new-saved-hunt-source"), span=12, md=6),
            Col(FastInput("query", label="Keywords", required=True, placeholder="education, portal, workflow", id="new-saved-hunt-query"), span=12, md=6),
            Col(FastInput("location", label="Geography", placeholder="Nigeria, UK, US or remote", id="new-saved-hunt-location"), span=12, md=6),
            Col(FastInput("target_service", label="Offer / audience note", placeholder="Who this preset is intended to find", id="new-saved-hunt-offer"), span=12),
            cls="g-2",
        ),
        Button("Save Preset", type="submit", cls="btn btn-sm admin-module-btn mt-2"),
        action="/leads/sources/save", method="post", hx_post="/leads/sources/save", hx_target="#saved-hunt-feedback", hx_swap="innerHTML",
    )
    sources_card = Card(
        H3("Saved Hunts / ICP Presets", cls="admin-subsection-title mb-1"),
        P("Presets save audience research filters and source. Running one only imports review candidates; it never contacts anyone.", cls="admin-module-copy small mb-2"),
        *(source_rows or [P("No saved presets yet.", cls="admin-module-copy small")]),
        source_form,
        Div(id="saved-hunt-feedback", cls="mt-2"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )
    offer_options = sorted({str(lead.get("offer_key") or "") for lead in all_leads if lead.get("offer_key")})
    audience_options = sorted({str(lead.get("category") or "") for lead in all_leads if lead.get("category")})
    review_filters = Form(
        Select("review_source", ("all", "All sources", review_source == "all"), *[(key, SOURCE_LABELS.get(key, key), review_source == key) for key in SOURCE_LABELS], label="Acquisition source"),
        Select("review_offer", ("all", "All offers", review_offer == "all"), *[(key, key.replace("_", " ").title(), review_offer == key) for key in offer_options], label="Offer"),
        Select("review_audience", ("all", "All audiences", review_audience == "all"), *[(key, key, review_audience == key) for key in audience_options], label="Audience"),
        Button("Update review", type="submit", cls="btn btn-sm admin-muted-btn"),
        action="/leads", method="get", cls="d-flex flex-wrap align-items-end gap-2 mb-3",
    )

    hunt_card = Card(
        Form(
            Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
            Div(
                Div(
                    H3("Research Prospects", cls="admin-subsection-title mb-1"),
                    P("Review a small number of relevant opportunities. Check the evidence and fit before deciding on contact.", cls="admin-module-copy small mb-0"),
                ),
                Button(Icon("plus-lg", cls="me-1"), "Add Lead Manually", type="button", cls="btn btn-sm admin-muted-btn admin-lead-action", **{"data_bs_toggle": "modal", "data_bs_target": "#addLeadModal"}),
                cls="d-flex justify-content-between align-items-start flex-wrap gap-2 mb-3",
            ),
            Row(
                Col(
                    Select(
                        "source_type",
                        ("remotive", "Remotive (Contract / Freelance)"),
                        ("remoteok", "RemoteOK (Contract / Freelance)"),
                        ("hn_freelance", "Hacker News (Public Contract Requests)"),
                        ("github", "GitHub (Research Candidates; Verify Intent)"),
                        ("google_places", "Google Places (paused; manual research only)"),
                        label="Signal Source",
                    ),
                    span=12, md=4,
                ),
                Col(
                    FastInput("query", label="Niche / Keywords", value="python", placeholder="e.g. python, fastapi, ai, clinic, restaurant"),
                    span=12, md=4,
                ),
                Col(
                    FastInput("location", label="Location (for manual research)", id="hunt-location", placeholder="e.g. London, UK or Austin, TX"),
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
                    Badge("Do not contact", variant="danger", pill=True) if item.get("do_not_contact") else "",
                        cls="d-flex justify-content-between align-items-center gap-2 mb-2",
                    ),
                    H4(str(item.get("business_name") or "Lead"), cls="admin-project-title mb-1"),
                    P(" · ".join(v for v in (str(item.get("category") or ""), str(item.get("location") or "")) if v) or SOURCE_LABELS.get(str(item.get("source_type") or ""), "Lead"), cls="admin-project-meta small mb-2"),
                    P(("Automated signal: " if top_sig else "Notes: ") + sig_text, cls="admin-module-copy small mb-3"),
                    P(f"Fit: {item.get('fit_note')}", cls="admin-module-copy small mb-2") if item.get("fit_note") else "",
                    P(f"Evidence checked: {str(item.get('observed_at') or '')[:10]}", cls="admin-module-copy small mb-2") if item.get("observed_at") else "",
                    P(f"Next: {item.get('next_action')} · Due {str(item.get('next_action_at') or 'date not set')[:10]}", cls="admin-module-copy small mb-2") if item.get("next_action") else "",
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
        storage_notice = EmptyState(icon="database-exclamation", title="Apply the Lead Hunter migrations", description="Run app/infrastructure/sql/018_leads_pipeline.sql, 019_trust_first_lead_workflow.sql, 020_lead_activity_and_reply.sql, and 021_lead_conversion_backlinks.sql in the Supabase SQL Editor to enable the full workflow.")
    elif storage_state == "unavailable":
        storage_notice = EmptyState(icon="exclamation-circle", title="Leads storage unavailable", description="Could not reach Supabase right now.")

    body = [
        kpis,
        P(f"{weekly_label} · counts use loaded records (up to 150 leads).", cls="admin-module-copy small mb-3"),
        review_filters,
        P(f"7-day funnel · {reply_ratio} replies/contacted · {qualified_ratio} qualified/replies · {weekly_counts['discoveries']} discoveries · {weekly_counts['proposals']} proposals · {weekly_counts['signed']} signed · {weekly_counts['paid']} paid · {weekly_counts['lost']} lost · median reply {weekly_counts['median_reply_days']} days (matched replies).", cls="admin-module-copy small mb-3"),
        status_alert("Lead Hunter", message, tone) if message else "",
        storage_notice if storage_state != "ready" else Div(
            hunt_card,
            sources_card,
            due_card,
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
    evidence_url = str(lead.get("evidence_url") or "")
    route = str(lead.get("contact_route") or "unknown")
    offer_key = str(lead.get("offer_key") or "")
    qualification = lead.get("qualification") if isinstance(lead.get("qualification"), dict) else {}
    suppression_locked = bool(lead.get("suppression_locked"))

    discovery_href = f"/discovery/new?lead_id={quote(lead_id)}&client_name={quote(contact)}&client_email={quote(email)}&company={quote(biz)}&project_title={quote(f'{biz} — Project Discovery')}"
    deal_href = f"/deals?lead_id={quote(lead_id)}&client_name={quote(contact)}&client_email={quote(email)}&client_phone={quote(phone)}&company={quote(biz)}&project_title={quote(category or biz)}"
    linked_discovery_id = str(lead.get("linked_discovery_id") or "")
    linked_deal_id = str(lead.get("linked_deal_id") or "")

    snapshot_card = Card(
        Div(
            _score_badge(int(lead.get("signal_score") or 0)),
            _status_badge(str(lead.get("status") or "new")),
            Badge("Do not contact", variant="danger", pill=True) if lead.get("do_not_contact") else "",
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
            P("Research & Next Step", cls="admin-subsection-title mb-2"),
            FastInput("fit_note", label="Why this prospect fits", value=str(lead.get("fit_note") or ""), placeholder="Connect an observed need to one of your offers"),
            FastInput("observed_at", input_type="date", label="Evidence checked on", value=str(lead.get("observed_at") or "")[:10]),
            FastInput("evidence_url", input_type="url", label="Evidence link", value=evidence_url, placeholder="https://..."),
            Select(
                "offer_key",
                ("", "Choose service fit", offer_key == ""),
                ("education_workflow", "Education workflow tools", offer_key == "education_workflow"),
                ("operations_portal", "Small-team operations portal", offer_key == "operations_portal"),
                label="Service fit",
            ),
            Select(
                "contact_route",
                ("unknown", "Choose contact route", route == "unknown"),
                ("email", "Email", route == "email"),
                ("phone", "Phone", route == "phone"),
                ("whatsapp", "WhatsApp", route == "whatsapp"),
                ("public_form", "Website form", route == "public_form"),
                ("referral", "Referral", route == "referral"),
                ("platform", "Platform message", route == "platform"),
                label="Best contact route",
            ),
            FastInput("contact_route_detail", label="Contact route details", value=str(lead.get("contact_route_detail") or ""), placeholder="Public business email, named referral, etc."),
            FastInput("next_action", label="Next action", value=str(lead.get("next_action") or ""), placeholder="Verify contact, request introduction, send reviewed note"),
            FastInput("next_action_at", input_type="date", label="Next action date", value=str(lead.get("next_action_at") or "")[:10]),
            Input(type="hidden", name="do_not_contact", value="true") if suppression_locked else "",
            Checkbox(
                "do_not_contact",
                label="Do not contact this prospect (locked after decline / opt-out)" if suppression_locked else "Do not contact this prospect",
                value="true",
                checked=bool(lead.get("do_not_contact")),
                disabled=suppression_locked,
            ),
            FastInput("suppression_reason", label="Suppression reason", value=str(lead.get("suppression_reason") or ""), placeholder="Optional reason, such as declined or opted out"),
            Div(cls="border-top border-secondary border-opacity-25 my-3"),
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
            cls="mb-4 p-3 rounded border border-secondary border-opacity-25",
        ),
        Div(
            P("Convert to Client Pipeline", cls="admin-subsection-title mb-2"),
            Div(
                A(Icon("clipboard2-check", cls="me-1"), "Open Discovery", href=f"/discovery/admin/{linked_discovery_id}", cls="btn btn-sm btn-outline-primary admin-lead-action") if linked_discovery_id else A(Icon("clipboard2-check", cls="me-1"), "Send to Discovery", href=discovery_href, cls="btn btn-sm btn-outline-primary admin-lead-action"),
                A(Icon("briefcase", cls="me-1"), "Open Deal", href=f"/deals/{linked_deal_id}?view=overview", cls="btn btn-sm btn-outline-success admin-lead-action") if linked_deal_id else A(Icon("briefcase", cls="me-1"), "Convert to Deal", href=deal_href, cls="btn btn-sm btn-outline-success admin-lead-action"),
                A(Icon("envelope-paper", cls="me-1"), "Draft Job Application", href=f"/applications?lead_id={lead_id}", cls="btn btn-sm btn-outline-info admin-lead-action"),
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
        Div(
            P("Conversation Qualification", cls="admin-subsection-title mb-1"),
            P("Fill this in after a real conversation. Keep unknown details marked as unknown.", cls="admin-module-copy small mb-3"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Select(
                    "need",
                    ("unknown", "Unknown", qualification.get("need", "unknown") == "unknown"),
                    ("yes", "Need confirmed", qualification.get("need") == "yes"),
                    ("no", "No current need", qualification.get("need") == "no"),
                    label="Has a relevant need?",
                ),
                Select(
                    "decision_access",
                    ("unknown", "Unknown", qualification.get("decision_access", "unknown") == "unknown"),
                    ("yes", "Can decide / reach decision maker", qualification.get("decision_access") == "yes"),
                    ("no", "Cannot decide / reach decision maker", qualification.get("decision_access") == "no"),
                    label="Decision access",
                ),
                FastInput("budget_range", label="Budget or range", value=str(qualification.get("budget_range") or "unknown"), placeholder="Unknown, or the range they shared"),
                Select(
                    "timing",
                    ("unknown", "Unknown", qualification.get("timing", "unknown") == "unknown"),
                    ("now", "Ready now", qualification.get("timing") == "now"),
                    ("within_1_month", "Within one month", qualification.get("timing") == "within_1_month"),
                    ("within_3_months", "Within three months", qualification.get("timing") == "within_3_months"),
                    ("later", "Later", qualification.get("timing") == "later"),
                    ("not_now", "Not proceeding now", qualification.get("timing") == "not_now"),
                    label="Timing",
                ),
                FastInput("next_step", label="Agreed next step", value=str(qualification.get("next_step") or ""), placeholder="The action and owner agreed in the conversation"),
                loading_action_button("Save Conversation Notes", endpoint=f"/leads/{lead_id}/qualify", target="#lead-qualification-feedback", button_cls="btn btn-sm admin-module-btn mt-2"),
                Div(id="lead-qualification-feedback", cls="mt-2"),
                action=f"/leads/{lead_id}/qualify",
                method="post",
                hx_post=f"/leads/{lead_id}/qualify",
                hx_target="#lead-qualification-feedback",
                hx_swap="innerHTML",
            ),
            cls="mt-4 pt-3 border-top border-secondary border-opacity-25",
        ),
        Div(
            P("Record a Reply", cls="admin-subsection-title mb-1"),
            P("Save the outcome and agreed next action only. The prospect's reply text is not stored here.", cls="admin-module-copy small mb-3"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Select(
                    "outcome",
                    ("interested", "Interested", True),
                    ("not_now", "Not now"),
                    ("declined", "Declined"),
                    ("do_not_contact", "Requested no further contact"),
                    label="Reply outcome",
                ),
                FastInput("next_action", label="Agreed next action (optional)", placeholder="e.g. Send the scope outline they requested"),
                FastInput("next_action_at", input_type="date", label="Next action date (optional)"),
                loading_action_button("Record Reply", endpoint=f"/leads/{lead_id}/reply", target="#lead-reply-feedback", button_cls="btn btn-sm admin-module-btn mt-2"),
                Div(id="lead-reply-feedback", cls="mt-2"),
                action=f"/leads/{lead_id}/reply",
                method="post",
                hx_post=f"/leads/{lead_id}/reply",
                hx_target="#lead-reply-feedback",
                hx_swap="innerHTML",
            ),
        Div(
            P("Record a Project Outcome", cls="admin-subsection-title mb-1"),
            P("Record a proposal only after it was sent, and signed or paid only after the client confirms it.", cls="admin-module-copy small mb-3"),
            Form(
                Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
                Select("outcome", ("proposal_sent", "Proposal sent"), ("project_signed", "Project signed"), ("project_paid", "Project paid"), ("lost", "Opportunity lost"), label="Outcome"),
                FastInput("reason", label="Reason / context (optional)", placeholder="Short factual note; avoid storing sensitive details"),
                loading_action_button("Record Outcome", endpoint=f"/leads/{lead_id}/outcome", target="#lead-outcome-feedback", button_cls="btn btn-sm admin-module-btn mt-2"),
                Div(id="lead-outcome-feedback", cls="mt-2"),
                action=f"/leads/{lead_id}/outcome", method="post", hx_post=f"/leads/{lead_id}/outcome", hx_target="#lead-outcome-feedback", hx_swap="innerHTML",
            ),
            cls="mt-4 pt-3 border-top border-secondary border-opacity-25",
        ),
            cls="mt-4 pt-3 border-top border-secondary border-opacity-25",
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
            H3("Automated Website Checks", cls="admin-subsection-title mb-0"),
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
        Div(*signal_items) if signal_items else P("No website checks recorded. These technical checks are research clues, not confirmed buying intent.", cls="admin-module-copy small mb-0"),
        cls=[Fx.base, Fx.fade_in, "admin-surface-card mb-4"],
    )

    outreach_card = Card(
        H3("✨ AI Outreach Studio", cls="admin-subsection-title mb-1"),
        P("Draft an editable WhatsApp or email note from your checked evidence and selected service fit. Review it before sending. One initial note and one follow-up are allowed before a reply.", cls="admin-module-copy small mb-3"),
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
    history_entries = [
        {**entry, "type": "outreach_sent", "occurred_at": entry.get("sent_at", "")}
        for entry in history if isinstance(entry, dict)
    ]
    history_entries.extend(
        event for event in (lead.get("activity_log") or [])
        if isinstance(event, dict) and event.get("type") in {"reply_received", "qualified", "discovery_created", "deal_created", "proposal_sent", "project_signed", "project_paid", "lost"}
    )
    history_entries.sort(key=lambda entry: str(entry.get("occurred_at") or ""), reverse=True)
    history_items = []
    for entry in history_entries:
        event_type = str(entry.get("type") or "outreach_sent")
        is_outbound = event_type == "outreach_sent"
        label = str(entry.get("channel") or "outreach").upper() if is_outbound else event_type.replace("_", " ").upper()
        detail = str(entry.get("message") or "") if is_outbound else str(entry.get("reason") or entry.get("outcome") or "").replace("_", " ").title()
        history_items.append(
            Div(
                Div(
                    Badge(label, variant="primary" if is_outbound else "success" if event_type in {"reply_received", "qualified", "project_signed"} else "secondary", cls="me-2"),
                    Span(_local_timestamp(str(entry.get("occurred_at") or "")), cls="small text-body-secondary"),
                    cls="mb-1",
                ),
                P(detail or "Recorded activity", cls="admin-module-copy small mb-0"),
                cls="py-2 border-bottom border-secondary border-opacity-25",
            )
        )
    history_card = Card(
        H3(f"Contact History ({len(history_items)})", cls="admin-subsection-title mb-2"),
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
