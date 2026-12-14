"""Standalone AI Copilot page — draft proposals, discovery briefs, quotes, invoices, and blog posts."""

from __future__ import annotations

import json
from typing import Any

from fasthtml.common import A, Div, Form, H3, Input, Label, P, Span
from faststrap import Card, Col, EmptyState, Row, SEO

from app.config import settings
from app.presentation.page_helpers import loading_action_button, textarea_field, toggle_pill_group
from app.presentation.shell import page_frame


def _ai_draft_options() -> list[tuple[str, str]]:
    return [
        ("proposal", "Proposal"),
        ("discovery", "Discovery Brief"),
        ("blog", "Blog Post"),
        ("quote", "Quotation"),
        ("invoice", "Invoice"),
        ("scope", "Scope"),
        ("payment_terms", "Payment Terms"),
    ]


def ai_assistant_draft_result(
    title: str,
    message: str,
    tone: str = "info",
    draft: str = "",
    *,
    draft_kind: str = "proposal",
    structured: dict[str, Any] | None = None,
) -> Div:
    """Render the shared draft result fragment with optional 1-click save actions."""
    from app.presentation.pages.deal_helpers import deal_generate_result_fragment

    save_actions = []
    if structured and draft_kind == "blog":
        save_actions.append(
            Form(
                Input(type="hidden", name="payload_json", value=json.dumps(structured)),
                loading_action_button("Save as Draft Blog Post", endpoint="/ai-assistant/save-blog", target="#ai-save-feedback", button_cls="btn btn-primary btn-sm"),
                action="/ai-assistant/save-blog",
                method="post",
                hx_post="/ai-assistant/save-blog",
                hx_target="#ai-save-feedback",
                hx_swap="innerHTML",
                cls="d-inline-flex",
            )
        )
    elif structured and draft_kind == "proposal":
        save_actions.append(
            Form(
                Input(type="hidden", name="payload_json", value=json.dumps(structured)),
                loading_action_button("Save as Draft Deal", endpoint="/ai-assistant/save-proposal", target="#ai-save-feedback", button_cls="btn btn-primary btn-sm"),
                action="/ai-assistant/save-proposal",
                method="post",
                hx_post="/ai-assistant/save-proposal",
                hx_target="#ai-save-feedback",
                hx_swap="innerHTML",
                cls="d-inline-flex",
            )
        )
    elif structured and draft_kind == "discovery":
        save_actions.append(
            Form(
                Input(type="hidden", name="payload_json", value=json.dumps(structured)),
                loading_action_button("Create Discovery Link", endpoint="/ai-assistant/save-discovery", target="#ai-save-feedback", button_cls="btn btn-primary btn-sm"),
                action="/ai-assistant/save-discovery",
                method="post",
                hx_post="/ai-assistant/save-discovery",
                hx_target="#ai-save-feedback",
                hx_swap="innerHTML",
                cls="d-inline-flex",
            )
        )

    return Div(
        deal_generate_result_fragment(title, message, tone, draft, draft_kind=draft_kind),
        Div(*save_actions, cls="d-flex flex-wrap gap-2 mt-3") if save_actions else "",
        Div(id="ai-save-feedback", cls="mt-2"),
    )


def ai_assistant_page() -> tuple:
    draft_form = Form(
        Div(
            H3("Draft inputs", cls="admin-subsection-title"),
            P("Choose what to create, add your client or topic notes, then generate or save directly as a draft.", cls="admin-module-copy"),
            Div(
                Label("Draft Type", cls="admin-form-label"),
                toggle_pill_group("draft_kind", _ai_draft_options(), selected_value="proposal"),
                cls="admin-form-group",
            ),
            textarea_field(
                "Context / Notes",
                "context_text",
                "",
                rows=12,
                placeholder=(
                    "Include client name, email, project goals, scope, budget, or blog topic. "
                    "For example: 'Dr. Adeoye (drayaadeoye@gmail.com) wants a research portfolio and branded PDF generator, budget NGN 1.35M' "
                    "or 'Blog post on building production FastHTML + Faststrap apps'."
                ),
            ),
            Div(
                loading_action_button("Generate Draft", endpoint="/ai-assistant/generate", target="#ai-assistant-result"),
                Span("AI output is a draft. Review it before sharing.", cls="admin-save-note"),
                cls="admin-form-actions mt-3",
            ),
            cls="admin-panel-stack",
        ),
        cls="admin-surface-card",
        action="/ai-assistant/generate",
        method="post",
        hx_post="/ai-assistant/generate",
        hx_target="#ai-assistant-result",
        hx_swap="innerHTML",
        id="ai-assistant-form",
    )
    result_panel = Card(
        Div(
            H3("Generated draft", cls="admin-subsection-title"),
            P("Structured drafts (Proposals, Discovery Briefs, Blog Posts) can be saved straight into your workspace in one click.", cls="admin-module-copy"),
            Div(
                EmptyState(
                    icon="stars",
                    title="Your draft will appear here",
                    description="Add context on the left and generate a draft to review, copy, or save.",
                    cls="py-5",
                ),
                id="ai-assistant-result",
            ),
            cls="admin-panel-stack",
        ),
        cls="admin-surface-card h-100",
    )
    return (
        *SEO(
            robots="noindex, nofollow",
            title=f"{settings.app_name} | AI Copilot",
            description="Generate proposals, discovery briefs, quotes, invoices, and blog drafts with AI.",
            url=f"{settings.base_url}/ai-assistant",
        ),
        *page_frame(
            Div(
                P("Generate structured drafts for Proposals, Discovery Briefs, Blog Posts, Quotes, and Invoices.", cls="admin-module-copy mb-3"),
                Row(
                    Col(draft_form, span=12, lg=5),
                    Col(result_panel, span=12, lg=7),
                    cls="g-4 align-items-start",
                ),
            ),
            current="/ai-assistant",
            title="AI Copilot",
        ),
    )
