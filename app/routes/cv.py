"""CV routes — workspace page and save handler."""

from __future__ import annotations

import json
from typing import Any

from starlette.responses import FileResponse, Response

try:
    from ..infrastructure.cv_pdf import build_curated_cv_pdf
    from ..infrastructure.cv_repository import (
        save_cv_profile,
        save_cv_section_certifications,
        save_cv_section_competencies,
        save_cv_section_core_skills,
        save_cv_section_education,
        save_cv_section_languages,
        save_cv_section_tool_categories,
        save_cv_section_work_history,
    )
    from ..presentation.page_helpers import toast_fragment
    from ..presentation.pages.cv_admin import cv_edit_page, cv_preview_page, cv_save_status_fragment
except ImportError:
    from infrastructure.cv_pdf import build_curated_cv_pdf
    from infrastructure.cv_repository import (
        save_cv_profile,
        save_cv_section_certifications,
        save_cv_section_competencies,
        save_cv_section_core_skills,
        save_cv_section_education,
        save_cv_section_languages,
        save_cv_section_tool_categories,
        save_cv_section_work_history,
    )
    from presentation.page_helpers import toast_fragment
    from presentation.pages.cv_admin import cv_edit_page, cv_preview_page, cv_save_status_fragment


def _section_save_response(result) -> Any:
    """Return HX-Refresh with toast on success, status alert on failure."""
    if result.success:
        return (
            Response("", status_code=200, headers={"HX-Refresh": "true"}),
            toast_fragment("Section saved", result.message),
        )
    return cv_save_status_fragment("Save not completed", result.message, tone=result.tone)


def _safe_parse_json(data: str) -> list | None:
    if not data:
        return []
    try:
        parsed = json.loads(data)
        if isinstance(parsed, list):
            return parsed
        return None
    except json.JSONDecodeError:
        return None


def setup_cv_routes(app: Any) -> None:
    @app.get("/cv")
    def cv() -> Any:
        return cv_preview_page()

    @app.get("/cv/pdf")
    @app.get("/resume/download/pdf")
    def cv_download_pdf() -> Any:
        pdf_path = build_curated_cv_pdf()
        return FileResponse(pdf_path, filename="Olorundare-Micheal-CV.pdf", media_type="application/pdf")

    @app.get("/cv/edit")
    def cv_edit() -> Any:
        return cv_edit_page()

    @app.post("/cv/save")
    def cv_save(
        name: str = "",
        role: str = "",
        email: str = "",
        phone: str = "",
        whatsapp: str = "",
        location: str = "",
        github: str = "",
        linkedin: str = "",
        summary: str = "",
        core_skills: str = "",
        competencies: str = "",
        work_history: str = "",
        education: str = "",
        certifications: str = "",
        tool_categories: str = "",
        languages: str = "",
    ) -> Any:
        result = save_cv_profile(
            name=name,
            role=role,
            email=email,
            phone=phone,
            whatsapp=whatsapp,
            location=location,
            github=github,
            linkedin=linkedin,
            summary=summary,
            core_skills=core_skills,
            competencies=competencies,
            work_history=work_history,
            education=education,
            certifications=certifications,
            tool_categories=tool_categories,
            languages=languages,
        )
        if result.success:
            return (
                Response("", status_code=200, headers={"HX-Refresh": "true"}),
                toast_fragment("CV profile saved", result.message),
            )
        title_text = "Save not completed"
        return cv_save_status_fragment(title_text, result.message, tone=result.tone)

    @app.post("/cv/section/core_skills/save")
    def cv_section_core_skills_save(data: str = "") -> Any:
        labels = _safe_parse_json(data)
        if labels is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_core_skills(labels)
        return _section_save_response(result)

    @app.post("/cv/section/competencies/save")
    def cv_section_competencies_save(data: str = "") -> Any:
        labels = _safe_parse_json(data)
        if labels is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_competencies(labels)
        return _section_save_response(result)

    @app.post("/cv/section/work_history/save")
    def cv_section_work_history_save(data: str = "") -> Any:
        items = _safe_parse_json(data)
        if items is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_work_history(items)
        return _section_save_response(result)

    @app.post("/cv/section/education/save")
    def cv_section_education_save(data: str = "") -> Any:
        items = _safe_parse_json(data)
        if items is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_education(items)
        return _section_save_response(result)

    @app.post("/cv/section/certifications/save")
    def cv_section_certifications_save(data: str = "") -> Any:
        items = _safe_parse_json(data)
        if items is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_certifications(items)
        return _section_save_response(result)

    @app.post("/cv/section/tools/save")
    def cv_section_tools_save(data: str = "") -> Any:
        items = _safe_parse_json(data)
        if items is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_tool_categories(items)
        return _section_save_response(result)

    @app.post("/cv/section/languages/save")
    def cv_section_languages_save(data: str = "") -> Any:
        items = _safe_parse_json(data)
        if items is None:
            return cv_save_status_fragment("Validation Error", "The section data is malformed. Please reload the page and try again.", tone="danger")
        result = save_cv_section_languages(items)
        return _section_save_response(result)
