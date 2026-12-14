"""AI Copilot routes — standalone & 1-click save handlers for proposals, discovery, and blog."""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any

from fasthtml.common import A, Div
from starlette.responses import Response

try:
    from ..infrastructure.ai_draft_repository import (
        generate_blog_draft,
        generate_discovery_draft,
        generate_document_draft,
        generate_proposal_from_context,
    )
    from ..presentation.page_helpers import status_alert, toast_fragment
except ImportError:
    from infrastructure.ai_draft_repository import (
        generate_blog_draft,
        generate_discovery_draft,
        generate_document_draft,
        generate_proposal_from_context,
    )
    from presentation.page_helpers import status_alert, toast_fragment


def setup_ai_assistant_routes(app: Any) -> None:
    @app.get("/ai-assistant")
    def ai_assistant_get() -> Any:
        from ..presentation.pages.ai_assistant import ai_assistant_page
        return ai_assistant_page()

    @app.post("/ai-assistant/generate")
    def ai_assistant_generate(
        session,
        draft_kind: str = "proposal",
        context_text: str = "",
    ) -> Any:
        from ..presentation.pages.ai_assistant import ai_assistant_draft_result

        actor = session.get("admin_login_email", "")
        ctx = context_text or "No additional context provided."
        if draft_kind == "blog":
            result = generate_blog_draft(context_text=ctx, actor_email=actor)
        elif draft_kind == "discovery":
            result = generate_discovery_draft(prompt_text=ctx, actor_email=actor)
        elif draft_kind == "proposal":
            result = generate_proposal_from_context(context={"context": ctx}, actor_email=actor)
        else:
            result = generate_document_draft(draft_kind=draft_kind, actor_email=actor, context={"context": ctx})

        title_text = "AI draft ready" if result.success else "AI draft not generated"
        return ai_assistant_draft_result(
            title_text,
            result.message,
            tone=result.tone,
            draft=result.draft,
            draft_kind=draft_kind,
            structured=result.structured,
        )

    @app.post("/ai-assistant/save-blog")
    def ai_assistant_save_blog(payload_json: str = "{}") -> Any:
        try:
            from ..infrastructure.blog_repository import save_blog_post
        except ImportError:
            from infrastructure.blog_repository import save_blog_post

        try:
            data = json.loads(payload_json)
        except (json.JSONDecodeError, TypeError):
            return status_alert("Save failed", "Invalid AI blog payload.", "warning")

        title = str(data.get("title") or "").strip() or "Untitled AI Draft"
        slug = str(data.get("slug") or "").strip() or title.lower().replace(" ", "-")[:60]
        res = save_blog_post(
            original_slug="",
            slug=slug,
            title=title,
            category=str(data.get("category") or "Engineering"),
            summary=str(data.get("summary") or title),
            content_html=str(data.get("content_html") or ""),
            image_url="",
            read_minutes=str(data.get("read_minutes") or 5),
            tags=str(data.get("tags") or ""),
            published=False,
        )
        if res.success:
            return (
                Div(
                    status_alert("Blog draft saved", res.message, "success"),
                    A("Open in Blog Editor →", href=f"/blog/edit?slug={res.slug or slug}", cls="btn btn-sm btn-outline-primary mt-2"),
                ),
                toast_fragment("Blog draft created", res.message),
            )
        return status_alert("Could not save blog draft", res.message, res.tone)

    @app.post("/ai-assistant/save-proposal")
    def ai_assistant_save_proposal(payload_json: str = "{}") -> Any:
        try:
            from ..infrastructure.deal_repository import save_deal_document
        except ImportError:
            from infrastructure.deal_repository import save_deal_document

        try:
            data = json.loads(payload_json)
        except (json.JSONDecodeError, TypeError):
            return status_alert("Save failed", "Invalid AI proposal payload.", "warning")

        sections = data.get("sections") or []
        res = save_deal_document(
            deal_id="",
            client_name=str(data.get("client_name") or "Prospective Client"),
            client_email=str(data.get("client_email") or "client@example.com"),
            client_phone="",
            company=str(data.get("company") or ""),
            project_title=str(data.get("project_title") or "AI Drafted Project"),
            service_type="custom-saas",
            stage="proposal",
            document_kind="proposal",
            document_status="draft",
            document_title=str(data.get("document_title") or "Project Proposal"),
            summary=str(data.get("summary") or ""),
            background_text="",
            scope_notes="",
            option_notes_text="",
            tech_stack="FastAPI, FastHTML, Faststrap, PostgreSQL",
            timeline_text=str(data.get("timeline_text") or ""),
            payment_terms=str(data.get("payment_terms") or ""),
            line_items=str(data.get("line_items") or ""),
            exclusions_text="",
            closing_note="",
            sections_json=json.dumps(sections) if isinstance(sections, list) else "",
            payment_account_id="",
            amount_ngn=str(data.get("amount_ngn") or 0),
            deposit_percent="50",
            valid_until=(date.today() + timedelta(days=30)).isoformat(),
            due_date="",
        )
        if res.success and res.deal_id:
            return Response("", status_code=200, headers={"HX-Redirect": f"/deals/{res.deal_id}"})
        return status_alert("Could not save proposal draft", res.message, res.tone)

    @app.post("/ai-assistant/save-discovery")
    def ai_assistant_save_discovery(session, payload_json: str = "{}") -> Any:
        try:
            from ..infrastructure.discovery_repository import create_discovery_link
        except ImportError:
            from infrastructure.discovery_repository import create_discovery_link

        try:
            data = json.loads(payload_json)
        except (json.JSONDecodeError, TypeError):
            return status_alert("Save failed", "Invalid AI discovery payload.", "warning")

        ok, msg, item = create_discovery_link(
            client_name=str(data.get("client_name") or "Prospective Client"),
            client_email=str(data.get("client_email") or "client@example.com"),
            company=str(data.get("company") or ""),
            project_title=str(data.get("project_title") or "Project Discovery"),
            track="general",
            expires_on=(date.today() + timedelta(days=30)).isoformat(),
            purpose=str(data.get("purpose") or ""),
            intro_note=str(data.get("intro_note") or ""),
            closing_note=str(data.get("closing_note") or ""),
            questions=data.get("questions"),
            actor_email=session.get("admin_login_email", ""),
        )
        if ok and item:
            return Response("", status_code=200, headers={"HX-Redirect": f"/discovery/admin/{item['id']}"})
        return status_alert("Could not create discovery link", msg, "warning")
