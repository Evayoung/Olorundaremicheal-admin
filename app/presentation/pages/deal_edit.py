"""Deal detail edit tab module â€” form management, section editor, payment terms, and deletion."""

from __future__ import annotations

from fasthtml.common import A, Button, Div, Form, Input, Label, P, Span, Textarea
from faststrap import Badge, Card, Col, EmptyState, FormSection, Fx, Icon, Modal, Row, SEO, Spinner

from app.config import settings
from app.domain.deal_content import parse_document_sections
from app.domain.models import AdminDeal
from app.infrastructure.deal_repository import get_deal_with_documents
from app.infrastructure.payment_account_repository import list_payment_accounts
from app.presentation.page_helpers import floating_field, loading_action_button, textarea_field, toggle_pill_group
from app.presentation.pages.deal_helpers import (
    _document_options,
    _document_status_options,
    _money,
    _stage_options,
    _status_color,
    _workflow_pipeline,
)
from app.presentation.shell import page_frame
from app.security import csrf_token_context


def _section_items_list(sections: list) -> list:
    """Render section list items for initial load."""
    items = []
    for i, s in enumerate(sections):
        title = s.get("title", f"Section {i+1}")
        order = s.get("order", i + 1)
        items.append(
            Div(
                Span(f"#{order}", cls="badge bg-secondary me-2", style="font-size:0.7rem;"),
                Span(title, cls="fw-semibold", style="flex:1;"),
                Button(
                    "Edit",
                    type="button",
                    cls="btn btn-sm btn-outline-primary",
                    style="font-size:0.75rem; padding:0.2rem 0.5rem;",
                    onclick=f"editSection({i})",
                ),
                Button(
                    "Del",
                    type="button",
                    cls="btn btn-sm btn-outline-danger",
                    style="font-size:0.75rem; padding:0.2rem 0.5rem;",
                    onclick=f"removeSection({i})",
                ),
                cls="d-flex align-items-center gap-2 py-2 border-bottom",
            )
        )
    if not items:
        items = [P("No sections yet. Add your first section below.", cls="text-muted small mb-0")]
    return items


def _section_edit_modal() -> Modal:
    """Root-level modal for adding/editing proposal sections (kept outside animated cards/forms)."""
    return Modal(
        Div(
            Div(
                Label("Section Title", cls="form-label fw-semibold"),
                Input(
                    type="text",
                    id="deal-section-title-input",
                    cls="form-control",
                    placeholder="e.g. Technical Approach, Timeline, Deliverables...",
                ),
                cls="mb-3",
            ),
            Div(
                Label("Content (Markdown)", cls="form-label fw-semibold"),
                Textarea(
                    id="deal-section-content-input",
                    rows=10,
                    cls="form-control",
                    placeholder=(
                        "Write your section content here. Markdown is supported.\n\n## Subheading\n- List item 1\n-"
                        " List item 2\n\n> Blockquote text"
                    ),
                ),
                P("Supports markdown: headings, lists, bold, italic, tables, code blocks.", cls="form-text text-muted small"),
                cls="mb-3",
            ),
            Input(type="hidden", id="section-edit-index", value="-1"),
        ),
        modal_id="deal-section-modal",
        title="Add Section",
        footer=Div(
            Button("Cancel", type="button", cls="btn btn-secondary", **{"data_bs_dismiss": "modal"}),
            Button("Save Section", type="button", cls="btn btn-primary", id="deal-section-save-btn"),
            cls="d-flex gap-2 justify-content-end",
        ),
        centered=True,
        size="lg",
    )


def _section_manager(selected: AdminDeal) -> Div:
    """Section manager; one controller owns draft changes until the form is saved."""
    sections = parse_document_sections(selected.sections_json)

    return Div(
        Div(
            P("Document Sections", cls="admin-form-section-title"),
            Div(id="deal-sections-container", data_deal_sections="", *_section_items_list(sections)),
            Div(
                Button(
                    "+ Add Section",
                    type="button",
                    id="deal-section-add-btn",
                    data_deal_section_add="",
                    cls="btn btn-outline-primary btn-sm",
                    style="font-size:0.82rem;",
                ),
                cls="mt-3",
            ),
            cls="admin-form-section",
        ),
    )


def _edit_tab(selected: AdminDeal) -> Div:
    """Edit tab â€” deal settings form refactored from the old editor."""
    accounts = list_payment_accounts()
    return Form(
        Input(type="hidden", name="deal_id", value=selected.deal_id),
        Input(type="hidden", name="_csrf", value=csrf_token_context.get()),
        FormSection(
            Row(
                Col(floating_field("Client Name", "client_name", selected.client_name, placeholder="Client name", required=True), span=12, md=6),
                Col(floating_field("Client Email", "client_email", selected.client_email, input_type="email", placeholder="client@example.com", required=True), span=12, md=6, cls="mt-3 mt-md-0"),
                cls="g-3",
            ),
            Row(
                Col(floating_field("Client Phone", "client_phone", selected.client_phone, placeholder="+234..."), span=12, md=6),
                Col(floating_field("Company", "company", selected.company, placeholder="Client company"), span=12, md=6, cls="mt-3 mt-md-0"),
                cls="g-3 mt-3",
            ),
            title="Client information",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            Row(
                Col(floating_field("Project Title", "project_title", selected.project_title, placeholder="Project title", required=True), span=12, md=7),
                Col(floating_field("Service Type", "service_type", selected.service_type, placeholder="custom-saas, quick-build"), span=12, md=5, cls="mt-3 mt-md-0"),
                cls="g-3",
            ),
            Div(
                Label("Pipeline Stage", cls="admin-form-label"),
                toggle_pill_group("stage", _stage_options(), selected_value=selected.stage),
                cls="admin-form-group mt-3",
            ),
            title="Project brief",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            Div(
                Label("Document Type", cls="admin-form-label"),
                toggle_pill_group(
                    "document_kind",
                    _document_options(),
                    selected_value=selected.latest_document.kind if selected.latest_document else "proposal",
                ),
                cls="admin-form-group",
            ),
            Div(
                Label("Document Status", cls="admin-form-label"),
                toggle_pill_group(
                    "document_status",
                    _document_status_options(),
                    selected_value=selected.latest_document.status if selected.latest_document else "draft",
                ),
                cls="admin-form-group mt-3",
            ),
            floating_field(
                "Document Title",
                "document_title",
                selected.latest_document.title if selected.latest_document else "",
                placeholder="Proposal for Project X",
                required=True,
            ),
            Row(
                Col(
                    floating_field(
                        "Valid Until",
                        "valid_until",
                        selected.latest_document.valid_until if selected.latest_document else "",
                        input_type="date",
                    ),
                    span=12, md=6,
                ),
                Col(
                    floating_field(
                        "Due Date",
                        "due_date",
                        selected.latest_document.due_date if selected.latest_document else "",
                        input_type="date",
                    ),
                    span=12, md=6, cls="mt-3 mt-md-0",
                ),
                cls="g-3 mt-3",
            ),
            title="Document settings",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        FormSection(
            textarea_field(
                "Proposal / quote payment terms",
                "payment_terms",
                selected.payment_terms,
                rows=4,
                placeholder="Only used on proposals and quotations.",
            ),
            textarea_field(
                "Invoice terms & policies or optional installments",
                "invoice_payment_terms",
                (
                    selected.latest_document.payment_terms
                    if selected.latest_document
                    and selected.latest_document.kind == "invoice"
                    and selected.latest_document.payment_terms != selected.payment_terms
                    else ""
                ),
                rows=2,
                placeholder="Optional. Add concise terms or installment amounts and dates.",
                maxlength="600",
            ),
            P("Leave blank for a simple one-time invoice. Add any project terms only when they apply to this invoice.", cls="admin-module-copy small mb-3"),
            Row(
                Col(floating_field("Amount (\u20a6)", "amount_ngn", str(selected.amount_ngn), input_type="number", placeholder="850000"), span=12, md=6),
                Col(floating_field("Deposit %", "deposit_percent", str(selected.deposit_percent), input_type="number", placeholder="50"), span=12, md=6, cls="mt-3 mt-md-0"),
                cls="g-3 mt-1",
            ),
            title="Financials and payment terms",
            description="",
            divider=False,
            cls="admin-form-section",
        ),
        # Document Sections
        _section_manager(selected),
        # Hidden fields for backward compat
        Input(type="hidden", name="summary", value=selected.summary),
        Input(type="hidden", name="background_text", value=selected.background_text),
        Input(type="hidden", name="scope_notes", value=selected.scope_notes),
        Input(type="hidden", name="option_notes_text", value=selected.option_notes_text),
        Input(type="hidden", name="tech_stack", value=", ".join(selected.tech_stack)),
        Input(type="hidden", name="timeline_text", value=selected.timeline_text),
        Input(type="hidden", name="exclusions_text", value=selected.exclusions_text),
        Input(type="hidden", name="closing_note", value=selected.closing_note),
        Input(type="hidden", name="sections_json", value=selected.sections_json, id="sections_json", data_sections_input=""),
        Input(type="hidden", name="line_items", value=selected.line_items_text),
        Div(
            loading_action_button(
                Span(
                    "Save Changes",
                    Span(cls="spinner-border spinner-border-sm deal-action-spinner ms-2", role="status", aria_hidden="true"),
                ),
                endpoint="/deals/save",
                target="#deal-edit-result",
                button_cls="btn admin-install-btn w-100 deal-action-button",
                type="button",
                aria_label="Save deal changes",
            ),
            loading_action_button(
                Span(
                    "Delete Deal",
                    Span(cls="spinner-border spinner-border-sm deal-action-spinner ms-2", role="status", aria_hidden="true"),
                ),
                endpoint="/deals/delete",
                target="#deal-edit-result",
                variant="outline-danger",
                button_cls="btn btn-outline-danger w-100 deal-action-button",
                hx_vals=f'{{"deal_id": "{selected.deal_id}"}}',
                hx_confirm="Are you sure you want to permanently delete this deal and all its documents?",
                type="button",
                aria_label="Delete this deal",
            ),
            cls="deal-edit-actions mt-4",
        ),
        Div(id="deal-edit-result", cls="mt-3"),
        action="/deals/save",
        method="post",
        hx_post="/deals/save",
        hx_target="#deal-edit-result",
        hx_swap="innerHTML",
        cls="admin-settings-form deal-edit-form",
    )


def deal_edit_page(*, deal_id: str = "", view: str = "edit") -> tuple:
    """Deal edit tab page layout."""
    selected = get_deal_with_documents(deal_id) if deal_id else None
    if not selected:
        return (
            *SEO(robots="noindex, nofollow",
                title=f"{settings.app_name} | Deal Not Found",
                description="Deal not found.",
                url=f"{settings.base_url}/deals",
            ),
            *page_frame(
                EmptyState(
                    icon="exclamation-circle",
                    title="Deal not found",
                    description="The deal you're looking for doesn't exist or has been deleted.",
                    cls="py-5",
                ),
                current="/deals",
                title="Deal Not Found",
            ),
        )

    def _nav_pill(label: str, target_view: str) -> A:
        pill_href = f"/deals/{deal_id}?view={target_view}"
        return A(
            label,
            href=pill_href,
            hx_get=pill_href,
            hx_target="body",
            hx_swap="innerHTML",
            hx_push_url="true",
            cls=f"admin-filter-chip{' active' if view == target_view else ''}",
        )

    nav_pills = Div(
        _nav_pill("Overview", "overview"),
        _nav_pill("Documents", "documents"),
        _nav_pill("Edit", "edit"),
        cls="d-flex flex-wrap gap-2 mb-4",
    )

    back_link = A(
        Icon("arrow-left", cls="me-2"),
        "Back to Pipeline",
        Spinner(size="sm", cls="admin-back-spinner ms-2"),
        href="/deals",
        hx_get="/deals",
        hx_target="body",
        hx_swap="innerHTML",
        hx_push_url="true",
        hx_indicator="#deal-back-link",
        id="deal-back-link",
        cls="admin-back-link mb-3",
    )

    return (
        *SEO(robots="noindex, nofollow",
            title=f"{settings.app_name} | {selected.project_title} - Edit",
            description=f"Edit deal settings for {selected.project_title}",
            url=f"{settings.base_url}/deals/{deal_id}",
        ),
        *page_frame(
            back_link,
            Div(
                Div(
                    Span(selected.client_name, cls="admin-project-meta"),
                    Badge(
                        selected.stage.replace("_", " ").title(),
                        cls=f"bg-{_status_color(selected.stage)} bg-opacity-10 text-{_status_color(selected.stage)} ms-2",
                    ),
                    Span(_money(selected.amount_ngn), cls="admin-project-meta ms-2"),
                    cls="d-flex align-items-center gap-2 flex-wrap",
                ),
                _workflow_pipeline(selected),
                A("Open source lead", href=f"/leads/{selected.source_lead_id}", cls="btn btn-sm admin-muted-btn mt-2") if selected.source_lead_id else "",
                cls="deal-detail-header mb-3",
            ),
            nav_pills,
            Card(
                _edit_tab(selected),
                cls=[Fx.base, Fx.fade_in, "admin-surface-card deal-edit-card"],
            ),
            _section_edit_modal(),
            current="/deals",
            title=selected.project_title,
        ),
    )
