"""Job Application Studio routes — AI extraction/drafting, saving, and direct SMTP sending with CV PDF."""

from __future__ import annotations

from typing import Any

from fasthtml.common import Div
from starlette.responses import Response

from app.infrastructure.ai_draft_repository import generate_job_application
from app.infrastructure.application_repository import save_application
from app.infrastructure.cv_pdf import build_cover_letter_pdf, build_curated_cv_pdf
from app.infrastructure.email_service import send_direct_email
from app.presentation.page_helpers import status_alert, toast_fragment
from app.presentation.pages.applications import application_review_form_fragment, applications_studio_page


def setup_application_routes(app: Any) -> None:
    @app.get("/applications")
    def applications_page_get(app_id: str = "", lead_id: str = "", message: str = "", tone: str = "info") -> Any:
        return applications_studio_page(app_id=app_id, lead_id=lead_id, message=message, tone=tone)

    @app.post("/applications/draft")
    def applications_draft(
        session,
        app_id: str = "",
        lead_id: str = "",
        source_url: str = "",
        provider_id: str = "",
        company: str = "",
        role_title: str = "",
        recipient_email: str = "",
        job_description: str = "",
    ) -> Any:
        res = generate_job_application(
            job_description=job_description,
            recipient_email=recipient_email,
            company=company,
            role_title=role_title,
            provider_id=provider_id,
            actor_email=session.get("admin_login_email", ""),
        )
        if not res.success:
            return status_alert("Could not draft application", res.message, res.tone)

        data = res.structured or {}
        feedback = status_alert("Application drafted", res.message, res.tone)
        return application_review_form_fragment(
            app_id=app_id,
            lead_id=lead_id,
            role_title=str(data.get("role_title") or role_title),
            company=str(data.get("company") or company),
            recipient_email=str(data.get("recipient_email") or recipient_email),
            source_url=source_url,
            job_description=job_description,
            email_subject=str(data.get("subject") or ""),
            email_body=str(data.get("email_body") or res.draft),
            cover_letter=str(data.get("cover_letter") or ""),
            matched_skills=list(data.get("matched_skills") or []),
            gaps_to_note=list(data.get("gaps_to_note") or []),
            feedback=feedback,
        )

    @app.post("/applications/save")
    def applications_save(
        session,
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
    ) -> Any:
        ok, msg, item = save_application(
            app_id=app_id,
            lead_id=lead_id,
            role_title=role_title,
            company=company,
            recipient_email=recipient_email,
            source_url=source_url,
            job_description=job_description,
            email_subject=email_subject,
            email_body=email_body,
            cover_letter=cover_letter,
            status="draft",
            actor_email=session.get("admin_login_email", ""),
        )
        if ok:
            return (
                status_alert("Draft saved", msg, "success"),
                toast_fragment("Application saved", msg),
            )
        return status_alert("Save not completed", msg, "warning")

    @app.post("/applications/send")
    def applications_send(
        session,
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
        attach_cv: str = "",
        attach_cover_letter: str = "",
    ) -> Any:
        if not recipient_email.strip():
            return status_alert("Recipient required", "Enter the hiring manager or recruiter's email address before sending.", "warning")

        attachments: list[tuple[str, bytes, str]] = []
        if attach_cv:
            cv_path = build_curated_cv_pdf()
            attachments.append(("Olorundare-Micheal-CV.pdf", cv_path.read_bytes(), "application/pdf"))
        if attach_cover_letter and cover_letter.strip():
            cl_path = build_cover_letter_pdf(recipient_company=company, role_title=role_title, letter_body=cover_letter)
            attachments.append(("Cover-Letter.pdf", cl_path.read_bytes(), "application/pdf"))

        ok, send_msg = send_direct_email(
            to=recipient_email,
            subject=email_subject or f"Application: {role_title}",
            body_text=email_body,
            attachments=attachments,
            reply_to=session.get("admin_login_email", "") or "",
        )
        if not ok:
            return status_alert("Email not sent", send_msg, "danger")

        save_application(
            app_id=app_id,
            lead_id=lead_id,
            role_title=role_title or "Application",
            company=company,
            recipient_email=recipient_email,
            source_url=source_url,
            job_description=job_description,
            email_subject=email_subject,
            email_body=email_body,
            cover_letter=cover_letter,
            status="sent",
            actor_email=session.get("admin_login_email", ""),
        )
        return (
            status_alert("Application sent!", send_msg, "success"),
            toast_fragment("Application sent", send_msg),
        )
