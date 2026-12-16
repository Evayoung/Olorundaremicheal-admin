"""Deal routes — workspace, CRUD, AI draft, document management."""

from __future__ import annotations

from typing import Any
from uuid import UUID
from fasthtml.common import A, Button, Div
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

try:
    from ..config import settings
    from ..infrastructure.ai_draft_repository import generate_document_draft
    from ..infrastructure.deal_pdf import build_deal_document_pdf
    from ..infrastructure.deal_repository import (
        get_deal,
        get_deal_with_documents,
        delete_deal,
        generate_next_document,
        regenerate_document_link,
        resend_document_link,
        revoke_document_link,
        delete_deal_document,
        save_deal_document,
        save_quick_document,
        update_document_status,
    )
    from ..infrastructure.submission_repository import get_submission
    from ..presentation.page_helpers import toast_fragment
    from ..presentation.pages.deals import deal_save_status_fragment, deals_workspace_page
    from ..presentation.pages.deal_detail import deal_detail_page, deal_generate_result_fragment
except ImportError:
    from config import settings
    from infrastructure.ai_draft_repository import generate_document_draft
    from infrastructure.deal_pdf import build_deal_document_pdf
    from infrastructure.deal_repository import (
        get_deal,
        get_deal_with_documents,
        delete_deal,
        generate_next_document,
        regenerate_document_link,
        resend_document_link,
        revoke_document_link,
        delete_deal_document,
        save_deal_document,
        save_quick_document,
        update_document_status,
    )
    from infrastructure.submission_repository import get_submission
    from presentation.page_helpers import toast_fragment
    from presentation.pages.deals import deal_save_status_fragment, deals_workspace_page
    from presentation.pages.deal_detail import deal_detail_page, deal_generate_result_fragment



def _valid_uuid(value: str) -> bool:
    if not value:
        return False
    try:
        UUID(value)
        return True
    except (ValueError, TypeError, AttributeError):
        return False

def setup_deal_routes(app: Any) -> None:
    @app.get("/deals")
    def deals(
        stage: str = "all",
        document_kind: str = "all",
        document_status: str = "all",
        search: str = "",
        deal_id: str = "",
        from_submission: str = "",
        from_kind: str = "all",
        client_name: str = "",
        client_email: str = "",
        client_phone: str = "",
        company: str = "",
        project_title: str = "",
        lead_id: str = "",
    ) -> Any:
        prefill = {
            "client_name": client_name[:120],
            "client_email": client_email[:254],
            "client_phone": client_phone[:60],
            "company": company[:160],
            "project_title": project_title[:180],
            "document_title": f"{project_title[:160]} Proposal" if project_title else "",
            "source_lead_id": lead_id[:64],
        } if any((client_name, client_email, client_phone, company, project_title)) else {}
        if from_submission.strip():
            submission = get_submission(from_submission, kind=from_kind)
            if submission:
                title = submission.subject or submission.service or "Client request"
                summary = submission.message
                if submission.budget or submission.timeline:
                    summary = "\n".join(part for part in (summary, f"Budget: {submission.budget}", f"Timeline: {submission.timeline}") if part)
                prefill = {
                    "client_name": submission.name,
                    "client_email": submission.email,
                    "client_phone": submission.phone,
                    "company": "",
                    "project_title": title,
                    "document_title": f"{title} Proposal",
                    "summary": summary,
                    "source_submission_id": submission.entry_id,
                    "source_submission_kind": submission.kind,
                }
        return deals_workspace_page(
            stage=stage,
            document_kind=document_kind,
            document_status=document_status,
            search=search,
            deal_id=deal_id,
            prefill=prefill,
            open_quick=bool(prefill),
        )

    @app.get("/deals/{deal_id}")
    def deal_detail(deal_id: str, view: str = "documents") -> Any:
        return deal_detail_page(deal_id=deal_id, view=view)

    @app.get("/deals/{deal_id}/documents")
    def deal_documents(deal_id: str) -> Any:
        return deal_detail_page(deal_id=deal_id, view="documents")

    @app.get("/deals/{deal_id}/edit")
    def deal_edit(deal_id: str) -> Any:
        return deal_detail_page(deal_id=deal_id, view="edit")

    @app.get("/deals/{deal_id}/documents/{document_kind}/pdf")
    def deal_document_pdf(deal_id: str, document_kind: str) -> Any:
        deal = get_deal(deal_id)
        if not deal:
            return JSONResponse({"error": "Deal not found"}, status_code=404)
        if document_kind not in {"proposal", "quote", "invoice"}:
            return JSONResponse({"error": "Unsupported document type"}, status_code=404)
        pdf_path = build_deal_document_pdf(deal, document_kind)
        safe_title = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in deal.project_title.strip().replace(" ", "-")).strip("-") or "deal-document"
        filename = f"{safe_title}-{document_kind}.pdf"
        return FileResponse(pdf_path, filename=filename, media_type="application/pdf")

    @app.post("/deals/save")
    def deals_save(
        req: Request,
        deal_id: str = "",
        client_name: str = "",
        client_email: str = "",
        client_phone: str = "",
        company: str = "",
        project_title: str = "",
        service_type: str = "",
        stage: str = "lead",
        document_kind: str = "proposal",
        document_status: str = "draft",
        document_title: str = "",
        summary: str = "",
        background_text: str = "",
        scope_notes: str = "",
        option_notes_text: str = "",
        tech_stack: str = "",
        timeline_text: str = "",
        payment_terms: str = "",
        line_items: str = "",
        exclusions_text: str = "",
        closing_note: str = "",
        sections_json: str = "",
        payment_account_id: str = "",
        amount_ngn: str = "0",
        deposit_percent: str = "50",
        valid_until: str = "",
        due_date: str = "",
        invoice_payment_terms: str = "",
        source_submission_id: str = "",
        source_submission_kind: str = "",
        source_lead_id: str = "",
    ) -> Any:
        if not deal_id.strip() and _valid_uuid(source_lead_id):
            from app.infrastructure.lead_repository import get_lead
            source_lead = get_lead(source_lead_id)
            existing_deal_id = str((source_lead or {}).get("linked_deal_id") or "")
            if _valid_uuid(existing_deal_id):
                target = f"/deals/{existing_deal_id}?view=documents"
                if req.headers.get("HX-Request", "").lower() == "true":
                    return Response("", status_code=200, headers={"HX-Redirect": target})
                from starlette.responses import RedirectResponse
                return RedirectResponse(target, status_code=303)
            from app.infrastructure.deal_repository import find_deal_id_by_source_lead
            existing_deal_id = find_deal_id_by_source_lead(source_lead_id)
            if _valid_uuid(existing_deal_id):
                from app.infrastructure.lead_repository import link_lead_conversion
                link_lead_conversion(source_lead_id, deal_id=existing_deal_id)
                target = f"/deals/{existing_deal_id}?view=documents"
                if req.headers.get("HX-Request", "").lower() == "true":
                    return Response("", status_code=200, headers={"HX-Redirect": target})
                from starlette.responses import RedirectResponse
                return RedirectResponse(target, status_code=303)
        result = save_deal_document(
            deal_id=deal_id,
            client_name=client_name,
            client_email=client_email,
            client_phone=client_phone,
            company=company,
            project_title=project_title,
            service_type=service_type,
            stage=stage,
            document_kind=document_kind,
            document_status=document_status,
            document_title=document_title,
            summary=summary,
            background_text=background_text,
            scope_notes=scope_notes,
            option_notes_text=option_notes_text,
            tech_stack=tech_stack,
            timeline_text=timeline_text,
            payment_terms=payment_terms,
            line_items=line_items,
            exclusions_text=exclusions_text,
            closing_note=closing_note,
            sections_json=sections_json,
            payment_account_id=payment_account_id,
            amount_ngn=amount_ngn,
            deposit_percent=deposit_percent,
            valid_until=valid_until,
            due_date=due_date,
            invoice_payment_terms=invoice_payment_terms,
            source_submission_id=source_submission_id,
            source_submission_kind=source_submission_kind,
            source_lead_id=source_lead_id if _valid_uuid(source_lead_id) else "",
        )
        if result.success and result.deal_id and _valid_uuid(source_lead_id):
            from app.infrastructure.lead_repository import link_lead_conversion
            link_lead_conversion(source_lead_id, deal_id=result.deal_id)
        if result.success:
            target_deal_id = result.deal_id or deal_id
            return Response("", status_code=200, headers={"HX-Redirect": f"/deals/{target_deal_id}?view=documents"})
        title_text = "Save not completed"
        return deal_save_status_fragment(title_text, result.message, tone=result.tone)

    @app.post("/deals/delete")
    def deals_delete(deal_id: str = "") -> Any:
        success, tone, message = delete_deal(deal_id=deal_id)
        if success:
            return (
                toast_fragment("Deal deleted", message),
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
            )
        title_text = "Delete not completed"
        return deal_save_status_fragment(title_text, message, tone=tone)

    @app.post("/deals/quick")
    def deals_quick_document_save(
        client_name: str = "",
        client_email: str = "",
        client_phone: str = "",
        company: str = "",
        project_title: str = "",
        document_kind: str = "invoice",
        document_status: str = "draft",
        document_title: str = "",
        summary: str = "",
        line_items: str = "",
        payment_terms: str = "",
        payment_account_id: str = "",
        amount_ngn: str = "0",
        deposit_percent: str = "100",
        valid_until: str = "",
        due_date: str = "",
        invoice_payment_terms: str = "",
        source_submission_id: str = "",
        source_submission_kind: str = "",
        source_lead_id: str = "",
    ) -> Any:
        if _valid_uuid(source_lead_id):
            from app.infrastructure.lead_repository import get_lead
            source_lead = get_lead(source_lead_id)
            existing_deal_id = str((source_lead or {}).get("linked_deal_id") or "")
            if _valid_uuid(existing_deal_id):
                return Response("", status_code=200, headers={"HX-Redirect": f"/deals/{existing_deal_id}?view=documents"})
            from app.infrastructure.deal_repository import find_deal_id_by_source_lead
            existing_deal_id = find_deal_id_by_source_lead(source_lead_id)
            if _valid_uuid(existing_deal_id):
                from app.infrastructure.lead_repository import link_lead_conversion
                link_lead_conversion(source_lead_id, deal_id=existing_deal_id)
                return Response("", status_code=200, headers={"HX-Redirect": f"/deals/{existing_deal_id}?view=documents"})
        result = save_quick_document(
            client_name=client_name,
            client_email=client_email,
            client_phone=client_phone,
            company=company,
            project_title=project_title,
            document_kind=document_kind,
            document_status=document_status,
            document_title=document_title,
            summary=summary,
            line_items=line_items,
            payment_terms=payment_terms,
            payment_account_id=payment_account_id,
            amount_ngn=amount_ngn,
            deposit_percent=deposit_percent,
            valid_until=valid_until,
            due_date=due_date,
            invoice_payment_terms=invoice_payment_terms,
            source_submission_id=source_submission_id,
            source_submission_kind=source_submission_kind,
            source_lead_id=source_lead_id if _valid_uuid(source_lead_id) else "",
        )
        if result.success and result.deal_id:
            if _valid_uuid(source_lead_id):
                from app.infrastructure.lead_repository import link_lead_conversion
                link_lead_conversion(source_lead_id, deal_id=result.deal_id)
            return Response("", status_code=200, headers={"HX-Redirect": f"/deals?deal_id={result.deal_id}"})
        title_text = "Quick document not created"
        return Div(deal_save_status_fragment(title_text, result.message, tone=result.tone))

    @app.post("/deals/ai-draft")
    def deals_ai_draft(
        session,
        ai_draft_kind: str = "proposal",
        client_name: str = "",
        client_email: str = "",
        company: str = "",
        project_title: str = "",
        service_type: str = "",
        document_kind: str = "proposal",
        document_title: str = "",
        summary: str = "",
        background_text: str = "",
        scope_notes: str = "",
        option_notes_text: str = "",
        tech_stack: str = "",
        timeline_text: str = "",
        payment_terms: str = "",
        line_items: str = "",
        exclusions_text: str = "",
        closing_note: str = "",
        amount_ngn: str = "0",
        deposit_percent: str = "50",
        valid_until: str = "",
        due_date: str = "",
    ) -> Any:
        result = generate_document_draft(
            draft_kind=ai_draft_kind,
            actor_email=session.get("admin_login_email", ""),
            context={
                "client_name": client_name,
                "client_email": client_email,
                "company": company,
                "project_title": project_title,
                "service_type": service_type,
                "document_kind": document_kind,
                "document_title": document_title,
                "summary": summary,
                "background": background_text,
                "scope": scope_notes,
                "options": option_notes_text,
                "tech_stack": tech_stack,
                "timeline": timeline_text,
                "payment_terms": payment_terms,
                "line_items": line_items,
                "exclusions": exclusions_text,
                "closing_note": closing_note,
                "amount_ngn": amount_ngn,
                "deposit_percent": deposit_percent,
                "valid_until": valid_until,
                "due_date": due_date,
            },
        )
        title_text = "AI draft ready" if result.success else "AI draft not generated"
        return deal_generate_result_fragment(title_text, result.message, tone=result.tone, draft=result.draft, draft_kind=ai_draft_kind)

    @app.post("/deals/{deal_id}/generate")
    def deal_generate_next(
        deal_id: str,
        from_kind: str = "proposal",
        to_kind: str = "quote",
        package_name: str = "",
        package_amount: str = "0",
    ) -> Any:
        success, tone, message, new_id = generate_next_document(
            deal_id=deal_id,
            from_kind=from_kind,
            to_kind=to_kind,
            package_name=package_name,
            package_amount=package_amount,
        )
        if success:
            return (
                Response("", status_code=200, headers={"HX-Redirect": f"/deals/{deal_id}?view=documents"}),
                toast_fragment(f"{to_kind.title()} created", message),
            )
        return deal_generate_result_fragment("Generation failed", message, tone=tone)

    @app.post("/deals/documents/update")
    def deal_document_update(
        deal_id: str = "",
        document_id: str = "",
        document_kind: str = "",
        status: str = "",
    ) -> Any:
        success, tone, message = update_document_status(
            deal_id=deal_id,
            document_id=document_id,
            document_kind=document_kind,
            status=status,
        )
        if success:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Document updated", message),
            )
        return deal_save_status_fragment("Update not completed", message, tone=tone)

    @app.post("/deals/documents/delete")
    def deal_document_delete(
        deal_id: str = "",
        document_id: str = "",
    ) -> Any:
        success, tone, message = delete_deal_document(deal_id=deal_id, document_id=document_id)
        if success:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Document deleted", message),
            )
        return deal_save_status_fragment("Delete not completed", message, tone=tone)

    @app.post("/deals/documents/link")
    def deal_document_link_action(
        deal_id: str = "",
        document_id: str = "",
        document_kind: str = "",
        action: str = "",
    ) -> Any:
        if action == "revoke":
            success, tone, message = revoke_document_link(deal_id=deal_id, document_id=document_id)
        elif action == "regenerate":
            success, tone, message = regenerate_document_link(deal_id=deal_id, document_id=document_id, document_kind=document_kind)
        elif action == "resend":
            success, tone, message = resend_document_link(document_id=document_id, document_kind=document_kind)
        else:
            success, tone, message = False, "warning", "Choose a valid document link action."
        if success:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("Document link updated", message),
            )
        title_text = "Link action not completed"
        return deal_save_status_fragment(title_text, message, tone=tone)
