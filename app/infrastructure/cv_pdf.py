"""ATS-clean, branded PDF generation for the live curated CV and Cover Letters."""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infrastructure.cv_repository import (
    get_cv_meta,
    list_certifications,
    list_competencies,
    list_core_skills,
    list_education,
    list_languages,
    list_tool_categories,
    list_work_history,
)
from app.infrastructure.deal_pdf import CYAN, LINE, MUTED, NAVY, OUTPUT_DIR, TEXT, WHITE, _cleanup_old_pdfs, _footer


def _esc(value: object) -> str:
    return escape(str(value or "")).replace("\n", "<br/>")


def _cv_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "name": ParagraphStyle("CvName", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=18, leading=21, textColor=WHITE),
        "role": ParagraphStyle("CvRole", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=CYAN),
        "contact": ParagraphStyle("CvContact", parent=base["BodyText"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=WHITE),
        "section": ParagraphStyle("CvSection", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10, leading=12, textColor=NAVY, spaceBefore=8, spaceAfter=3),
        "item_title": ParagraphStyle("CvItemTitle", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=9.6, leading=12.5, textColor=NAVY),
        "item_meta": ParagraphStyle("CvItemMeta", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=8.5, leading=11.5, textColor=MUTED),
        "body": ParagraphStyle("CvBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9.0, leading=13.0, textColor=TEXT),
        "bullet": ParagraphStyle("CvBullet", parent=base["BodyText"], fontName="Helvetica", fontSize=8.8, leading=12.5, textColor=TEXT, leftIndent=10),
    }


def _section_heading(title: str, styles: dict[str, ParagraphStyle]) -> list:
    rule = Table([[""]], colWidths=[170 * mm], rowHeights=[0.6 * mm])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CYAN)]))
    return [Paragraph(title.upper(), styles["section"]), rule, Spacer(1, 5)]


def build_curated_cv_pdf(*, filename: str = "curated-cv.pdf") -> Path:
    """Build an ATS-friendly PDF from the live curated CV in cv_repository."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_old_pdfs()
    output_path = OUTPUT_DIR / filename

    meta = get_cv_meta()
    work = list_work_history()
    education = list_education()
    certs = list_certifications()
    tools = list_tool_categories()
    skills = list_core_skills()
    competencies = list_competencies()
    languages = list_languages()

    styles = _cv_styles()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    doc._watermark = None

    contact_parts = [p for p in (meta.email, meta.phone, meta.location) if p]
    links_parts = [p for p in (meta.github, meta.linkedin) if p]
    right_lines = ([_esc(" | ".join(contact_parts))] if contact_parts else []) + [_esc(p) for p in links_parts]
    header = Table(
        [[
            [
                Paragraph(_esc(meta.name or "Olorundare Micheal"), styles["name"]),
                Paragraph(_esc(meta.role or "Full-Stack & AI Systems Developer"), styles["role"]),
            ],
            Paragraph("<br/>".join(right_lines), styles["contact"]),
        ]],
        colWidths=[102 * mm, 68 * mm],
    )
    header.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), NAVY),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 11),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )

    story: list = [header, Spacer(1, 8)]

    if meta.summary:
        story.extend(_section_heading("Professional Summary", styles))
        story.append(Paragraph(_esc(meta.summary), styles["body"]))
        story.append(Spacer(1, 6))

    if skills or competencies or tools:
        story.extend(_section_heading("Core Skills & Technical Stack", styles))
        if skills:
            story.append(Paragraph(f"<b>Core Skills:</b> {_esc(', '.join(skills))}", styles["body"]))
            story.append(Spacer(1, 3))
        if competencies:
            story.append(Paragraph(f"<b>Competencies:</b> {_esc(', '.join(competencies))}", styles["body"]))
            story.append(Spacer(1, 3))
        for cat in tools:
            if getattr(cat, "tools", None):
                story.append(Paragraph(f"<b>{_esc(cat.label)}:</b> {_esc(', '.join(cat.tools))}", styles["body"]))
                story.append(Spacer(1, 2))
        story.append(Spacer(1, 4))

    if work:
        story.extend(_section_heading("Work Experience", styles))
        for item in work:
            story.append(Paragraph(f"{_esc(item.title)} — {_esc(item.organisation)}", styles["item_title"]))
            meta_line = " · ".join(p for p in (item.period, item.location) if p)
            if meta_line:
                story.append(Paragraph(_esc(meta_line), styles["item_meta"]))
            for bullet in (item.bullets or ()):
                story.append(Paragraph(f"• {_esc(bullet)}", styles["bullet"]))
            story.append(Spacer(1, 6))

    if education:
        story.extend(_section_heading("Education", styles))
        for edu in education:
            story.append(Paragraph(f"{_esc(edu.degree)} — {_esc(edu.institution)}", styles["item_title"]))
            meta_line = " · ".join(p for p in (edu.period, edu.note) if p)
            if meta_line:
                story.append(Paragraph(_esc(meta_line), styles["item_meta"]))
            story.append(Spacer(1, 4))

    if certs:
        story.extend(_section_heading("Certifications", styles))
        for cert in certs:
            line = " — ".join(p for p in (cert.name, cert.issuer, cert.year) if p)
            story.append(Paragraph(f"• {_esc(line)}", styles["bullet"]))
        story.append(Spacer(1, 4))

    if languages:
        story.extend(_section_heading("Languages", styles))
        lang_text = ", ".join(f"{lbl} ({prof})" if prof else lbl for lbl, prof, _ in languages if lbl)
        if lang_text:
            story.append(Paragraph(_esc(lang_text), styles["body"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_path


def build_cover_letter_pdf(*, recipient_company: str, role_title: str, letter_body: str, filename: str = "cover-letter.pdf") -> Path:
    """Build a clean branded Cover Letter PDF matching the curated CV header."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_old_pdfs()
    output_path = OUTPUT_DIR / filename

    meta = get_cv_meta()
    styles = _cv_styles()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    doc._watermark = None

    contact_parts = [p for p in (meta.email, meta.phone, meta.location) if p]
    header = Table(
        [[
            [
                Paragraph(_esc(meta.name or "Olorundare Micheal"), styles["name"]),
                Paragraph(_esc(meta.role or "Full-Stack & AI Systems Developer"), styles["role"]),
            ],
            Paragraph(_esc(" | ".join(contact_parts)), styles["contact"]),
        ]],
        colWidths=[102 * mm, 64 * mm],
    )
    header.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), NAVY),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 11),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ])
    )

    story: list = [
        header,
        Spacer(1, 10),
        Paragraph(_esc(datetime.now().strftime("%B %d, %Y")), styles["item_meta"]),
        Spacer(1, 4),
    ]
    if recipient_company or role_title:
        story.append(Paragraph(_esc(f"Re: {role_title or 'Application'}" + (f" — {recipient_company}" if recipient_company else "")), styles["item_title"]))
        story.append(Spacer(1, 8))

    for para in (letter_body or "").split("\n\n"):
        cleaned = para.strip()
        if cleaned:
            story.append(Paragraph(_esc(cleaned), styles["body"]))
            story.append(Spacer(1, 7))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_path
