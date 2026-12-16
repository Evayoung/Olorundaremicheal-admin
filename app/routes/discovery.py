"""Admin-issued private project discovery links."""

from __future__ import annotations

from datetime import date, timedelta
import json
from typing import Any
from urllib.parse import quote

from fasthtml.common import Div
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response

from app.infrastructure.discovery_pdf import build_discovery_pdf
from app.infrastructure.discovery_repository import (
    close_discovery_link,
    create_discovery_link,
    default_discovery_questions,
    delete_discovery_link,
    find_discovery_by_source_lead,
    get_discovery_by_token,
    get_discovery_request,
    mark_discovery_reviewed,
    public_discovery_state,
    submit_discovery_response,
    update_discovery_link,
)
from app.presentation.pages.discovery import (
    discovery_admin_page,
    discovery_detail_page,
    discovery_editor_page,
    public_discovery_page,
)


def setup_discovery_routes(app: Any) -> None:
    @app.get("/discovery")
    def discovery_admin(session, message: str = "", tone: str = "info"):
        return discovery_admin_page(message=message, tone=tone, csrf_token=session.get("_csrf_token", ""))

    @app.get("/discovery/new")
    def discovery_new(session, parent_id: str = "", client_name: str = "", client_email: str = "", company: str = "", project_title: str = "", lead_id: str = ""):
        from app.security import csrf_token_context
        csrf_token_context.set(session.get("_csrf_token", ""))
        prefill = {
            "client_name": client_name,
            "client_email": client_email,
            "company": company,
            "project_title": project_title,
            "source_lead_id": lead_id[:64],
        } if any((client_name, client_email, company, project_title)) else None
        return discovery_editor_page(parent_id=parent_id, prefill=prefill, csrf_token=session.get("_csrf_token", ""))

    @app.post("/discovery/admin/ai-generate")
    def discovery_ai_generate(session, ai_discovery_prompt: str = "", track: str = "general"):
        from fasthtml.common import Script
        from app.infrastructure.ai_draft_repository import generate_discovery_draft

        if not ai_discovery_prompt.strip():
            return Div("Describe the client's project or idea first.", cls="alert alert-warning py-2 mb-0")
        res = generate_discovery_draft(prompt_text=ai_discovery_prompt, track=track, actor_email=session.get("admin_login_email", ""))
        if not res.success:
            return Div(res.message, cls=f"alert alert-{res.tone} py-2 mb-0")
        data = res.structured or {}
        if not data.get("questions"):
            return Div("AI returned plain text instead of structured questions. Try adding a bit more detail.", cls="alert alert-info py-2 mb-0")
        js = Script(f"""
        (() => {{
            const d = {json.dumps(data)};
            const setField = (sel, v) => {{ const el = document.querySelector(sel); if (el && v) el.value = v; }};
            setField('[name="project_title"]', d.project_title);
            setField('[data-framing-field="purpose"]', d.purpose);
            setField('[data-framing-field="intro_note"]', d.intro_note);
            setField('[data-framing-field="closing_note"]', d.closing_note);
            const qJson = document.getElementById('discovery-questions-json');
            if (qJson && Array.isArray(d.questions)) {{
                qJson.value = JSON.stringify(d.questions);
                if (window.__discoveryRenderQuestions) window.__discoveryRenderQuestions(d.questions);
            }}
        }})();
        """)
        return Div(Div("AI generated framing & questions below. Review and click Create private link.", cls="alert alert-success py-2 mb-0"), js)

    @app.post("/discovery/admin/create")
    def discovery_create(
        req: Request,
        session,
        client_name: str = "",
        client_email: str = "",
        company: str = "",
        project_title: str = "",
        track: str = "general",
        expires_on: str = "",
        purpose: str = "",
        intro_note: str = "",
        closing_note: str = "",
        parent_discovery_id: str = "",
        questions_json: str = "[]",
        source_lead_id: str = "",
    ):
        if not parent_discovery_id and source_lead_id:
            from uuid import UUID
            try:
                UUID(source_lead_id)
            except (ValueError, TypeError, AttributeError):
                pass
            else:
                from app.infrastructure.lead_repository import get_lead
                source_lead = get_lead(source_lead_id)
                existing_discovery_id = str((source_lead or {}).get("linked_discovery_id") or "")
                try:
                    UUID(existing_discovery_id)
                except (ValueError, TypeError, AttributeError):
                    pass
                else:
                    target = f"/discovery/admin/{existing_discovery_id}"
                    if req.headers.get("HX-Request", "").lower() == "true":
                        return Response("", headers={"HX-Redirect": target})
                    return RedirectResponse(target, status_code=303)
                # A prior create may have persisted the discovery row but failed
                # before the lead backlink was written. Recover it before retrying.
                existing = find_discovery_by_source_lead(source_lead_id)
                existing_discovery_id = str((existing or {}).get("id") or "")
                try:
                    UUID(existing_discovery_id)
                except (ValueError, TypeError, AttributeError):
                    pass
                else:
                    from app.infrastructure.lead_repository import link_lead_conversion
                    link_lead_conversion(source_lead_id, discovery_id=existing_discovery_id)
                    target = f"/discovery/admin/{existing_discovery_id}"
                    if req.headers.get("HX-Request", "").lower() == "true":
                        return Response("", headers={"HX-Redirect": target})
                    return RedirectResponse(target, status_code=303)
        try:
            questions = json.loads(questions_json)
        except (json.JSONDecodeError, TypeError):
            questions = None
        success, message, item = create_discovery_link(
            client_name=client_name,
            client_email=client_email,
            company=company,
            project_title=project_title,
            track=track,
            expires_on=expires_on,
            purpose=purpose,
            intro_note=intro_note,
            closing_note=closing_note,
            parent_discovery_id=parent_discovery_id,
            questions=questions,
            actor_email=session.get("admin_login_email", ""),
            base_url=str(req.base_url).rstrip("/") if req.url.hostname in {"localhost", "127.0.0.1", "::1"} else "",
            source_lead_id=source_lead_id if source_lead_id else "",
        )
        if not success or not item:
            return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")
        if source_lead_id:
            from app.infrastructure.lead_repository import link_lead_conversion
            link_lead_conversion(source_lead_id, discovery_id=str(item.get("id") or ""))
        detail_url = f"/discovery/admin/{item['id']}"
        if req.headers.get("HX-Request", "").lower() == "true":
            return Response("", headers={"HX-Redirect": detail_url})
        return RedirectResponse(detail_url, status_code=303)

    @app.get("/discovery/admin/{record_id}")
    def discovery_admin_detail(req: Request, session, record_id: str, message: str = "", tone: str = "info"):
        local_base = str(req.base_url).rstrip("/") if req.url.hostname in {"localhost", "127.0.0.1", "::1"} else ""
        return discovery_detail_page(record_id, message=message, tone=tone, base_url=local_base, csrf_token=session.get("_csrf_token", ""))

    @app.post("/discovery/admin/{record_id}/edit")
    def discovery_edit(
        session,
        record_id: str,
        client_name: str = "",
        client_email: str = "",
        company: str = "",
        project_title: str = "",
        track: str = "general",
        expires_on: str = "",
        purpose: str = "",
        intro_note: str = "",
        closing_note: str = "",
        questions_json: str = "[]",
    ):
        try:
            questions = json.loads(questions_json)
        except (json.JSONDecodeError, TypeError):
            questions = None
        success, message = update_discovery_link(
            record_id,
            client_name=client_name,
            client_email=client_email,
            company=company,
            project_title=project_title,
            track=track,
            expires_on=expires_on,
            purpose=purpose,
            intro_note=intro_note,
            closing_note=closing_note,
            questions=questions,
            actor_email=session.get("admin_login_email", ""),
        )
        if success:
            return RedirectResponse(f"/discovery/admin/{record_id}?message={quote(message, safe='')}", status_code=303)
        return discovery_detail_page(record_id, message=message, tone="warning", csrf_token=session.get("_csrf_token", ""))

    @app.get("/discovery/admin/{record_id}/pdf")
    def discovery_admin_pdf(record_id: str):
        item = get_discovery_request(record_id)
        if not item:
            return JSONResponse({"error": "Discovery brief not found"}, status_code=404)
        pdf_path = build_discovery_pdf(item)
        raw_title = str(item.get("project_title") or "discovery-brief").strip().replace(" ", "-")
        safe_title = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in raw_title).strip("-") or "discovery-brief"
        return FileResponse(pdf_path, filename=f"{safe_title}-discovery.pdf", media_type="application/pdf")

    @app.post("/discovery/admin/{record_id}/delete")
    def discovery_delete(session, record_id: str):
        success, message = delete_discovery_link(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return RedirectResponse(f"/discovery?message={quote(message, safe='')}", status_code=303)
        return RedirectResponse(f"/discovery/admin/{record_id}?message={quote(message, safe='')}&tone=warning", status_code=303)

    @app.post("/discovery/admin/close")
    def discovery_close(session, record_id: str = ""):
        success, message = close_discovery_link(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return Response("", status_code=200, headers={"HX-Redirect": f"/discovery/admin/{record_id}"})
        return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")

    @app.post("/discovery/admin/review")
    def discovery_review(session, record_id: str = ""):
        success, message = mark_discovery_reviewed(record_id, actor_email=session.get("admin_login_email", ""))
        if success:
            return Response("", status_code=200, headers={"HX-Redirect": f"/discovery/admin/{record_id}"})
        return Div(message, cls="alert alert-warning py-2 mb-0", role="alert")

    @app.post("/discovery/admin/{record_id}/ai-proposal")
    def discovery_ai_to_proposal(session, record_id: str):
        from app.infrastructure.ai_draft_repository import generate_proposal_from_context
        from app.infrastructure.deal_repository import save_deal_document

        item = get_discovery_request(record_id)
        if not item:
            return Div("Discovery record not found.", cls="alert alert-warning py-2 mb-0", role="alert")
        questions = item.get("questions") or default_discovery_questions(str(item.get("track") or "general"))
        answers = item.get("answers") or {}
        qa_lines = []
        for idx, q in enumerate(questions, 1):
            ans = answers.get(str(q.get("id") or ""), "")
            if isinstance(ans, list):
                ans = ", ".join(str(x) for x in ans)
            qa_lines.append(f"{idx}. {q.get('label')}\nAnswer: {ans or 'Not provided'}")

        ai_res = generate_proposal_from_context(
            context={
                "client_name": str(item.get("client_name") or ""),
                "client_email": str(item.get("client_email") or ""),
                "company": str(item.get("company") or ""),
                "project_title": str(item.get("project_title") or ""),
                "discovery_qa": "\n\n".join(qa_lines),
            },
            actor_email=session.get("admin_login_email", ""),
        )
        if not ai_res.success:
            return Div(ai_res.message, cls=f"alert alert-{ai_res.tone} py-2 mb-0", role="alert")

        data = ai_res.structured or {}
        sections = data.get("sections") if isinstance(data.get("sections"), list) else [
            {"order": 1, "title": "1. Project Overview & Scope", "content": ai_res.draft}
        ]
        save_res = save_deal_document(
            deal_id="",
            client_name=str(item.get("client_name") or "Client"),
            client_email=str(item.get("client_email") or "client@example.com"),
            client_phone="",
            company=str(item.get("company") or ""),
            project_title=str(data.get("project_title") or item.get("project_title") or "Proposed Platform"),
            service_type="custom-saas",
            stage="proposal",
            document_kind="proposal",
            document_status="draft",
            document_title=str(data.get("document_title") or f"{item.get('project_title') or 'Project'} — Proposal"),
            summary=str(data.get("summary") or f"Proposal drafted from discovery brief for {item.get('client_name') or 'client'}."),
            background_text="",
            scope_notes="",
            option_notes_text="",
            tech_stack="FastAPI, FastHTML, Faststrap, PostgreSQL",
            timeline_text=str(data.get("timeline_text") or ""),
            payment_terms=str(data.get("payment_terms") or ""),
            line_items=str(data.get("line_items") or ""),
            exclusions_text="",
            closing_note="",
            sections_json=json.dumps(sections),
            payment_account_id="",
            amount_ngn=str(data.get("amount_ngn") or 0),
            deposit_percent="50",
            valid_until=(date.today() + timedelta(days=30)).isoformat(),
            due_date="",
            source_lead_id=str(item.get("source_lead_id") or ""),
        )
        if save_res.success and save_res.deal_id:
            source_lead_id = str(item.get("source_lead_id") or "")
            if source_lead_id:
                from app.infrastructure.lead_repository import link_lead_conversion
                link_lead_conversion(source_lead_id, deal_id=save_res.deal_id)
            return Response("", status_code=200, headers={"HX-Redirect": f"/deals/{save_res.deal_id}"})
        return Div(save_res.message, cls="alert alert-warning py-2 mb-0", role="alert")

    # Register public token routes after static admin paths to avoid route ambiguity.
    @app.get("/discovery/{token}")
    def discovery_public(token: str):
        return public_discovery_page(token)

    @app.get("/discovery/{token}/pdf")
    def discovery_public_pdf(token: str):
        item = get_discovery_by_token(token)
        if not item or public_discovery_state(item) in {"invalid", "expired", "closed"}:
            return JSONResponse({"error": "Discovery brief not found or unavailable"}, status_code=404)
        pdf_path = build_discovery_pdf(item)
        raw_title = str(item.get("project_title") or "discovery-brief").strip().replace(" ", "-")
        safe_title = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in raw_title).strip("-") or "discovery-brief"
        return FileResponse(pdf_path, filename=f"{safe_title}-discovery.pdf", media_type="application/pdf")

    @app.post("/discovery/{token}/submit")
    async def discovery_submit(token: str, req: Request):
        form = await req.form()
        answers = {}
        item = get_discovery_by_token(token)
        questions = (item or {}).get("questions") or default_discovery_questions(str((item or {}).get("track") or "general"))
        for question in questions:
            key = f"answer__{question['id']}"
            values = form.getlist(key)
            answers[question["id"]] = values if question.get("type") == "checkboxes" else (values[0] if values else "")
        client_name = str(form.get("client_name") or "")
        client_email = str(form.get("client_email") or "")
        company = str(form.get("company") or "")
        success, message = submit_discovery_response(
            token=token,
            client_name=client_name,
            client_email=client_email,
            company=company,
            answers=answers,
            honeypot=str(form.get("website") or ""),
        )
        values = {f"answer__{key}": value for key, value in answers.items()}
        values.update({"client_name": client_name, "client_email": client_email, "company": company})
        return public_discovery_page(token, message=message, values=values, submitted=success)
