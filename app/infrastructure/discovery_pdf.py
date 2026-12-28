"""Branded Proposal-style PDF generation for Client Project Discovery Questionnaires."""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path
import re

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infrastructure.deal_pdf import (
    CYAN,
    CYAN_SOFT,
    LINE,
    MUTED,
    NAVY,
    NAVY_SOFT,
    OUTPUT_DIR,
    TEXT,
    WHITE,
    _body_card,
    _cleanup_old_pdfs,
    _footer,
    _section_banner,
    _styles,
)
from app.infrastructure.discovery_repository import (
    default_discovery_framing,
    default_discovery_questions,
    public_discovery_state,
)
from app.infrastructure.settings_repository import get_site_profile


def _esc(value: str) -> str:
    return escape(str(value or "")).replace("\n", "<br/>")


def _cyan_rule() -> Table:
    rule = Table([[""]], colWidths=[170 * mm], rowHeights=[1.6 * mm])
    rule.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CYAN)]))
    return rule


def _group_questions(questions: list[dict]) -> list[tuple[str, list[tuple[int, dict]]]]:
    """Group questions by section while preserving global 1-based question numbering."""
    groups: list[tuple[str, list[tuple[int, dict]]]] = []
    section_index: dict[str, int] = {}
    for number, question in enumerate(questions, start=1):
        sec = str(question.get("section") or "").strip() or "Project Questions"
        if sec not in section_index:
            section_index[sec] = len(groups)
            groups.append((sec, []))
        groups[section_index[sec]][1].append((number, question))
    return groups


def _format_answer(question: dict, raw_answer: object) -> str:
    kind = str(question.get("type") or "long_text")
    if isinstance(raw_answer, list):
        return ", ".join(str(v) for v in raw_answer if str(v).strip()) or "Not provided"
    val = str(raw_answer or "").strip()
    if not val:
        return "Not provided"
    if kind == "yes_no":
        return val.title()
    return val


def build_discovery_pdf(item: dict) -> Path:
    """Generate a branded Proposal-style PDF for a discovery questionnaire (blank or completed)."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_old_pdfs()

    record_id = str(item.get("id") or item.get("public_token") or "discovery")
    safe_id = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "-" for ch in record_id)[:64] or "discovery"
    output_path = OUTPUT_DIR / f"discovery-{safe_id}.pdf"

    profile = get_site_profile()
    styles = _styles()
    q_title_style = ParagraphStyle(
        "DiscoveryQTitle",
        parent=styles["body"],
        fontName="Helvetica-Bold",
        fontSize=9.6,
        leading=13.5,
        textColor=NAVY,
    )
    answer_style = ParagraphStyle(
        "DiscoveryAnswer",
        parent=styles["body"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=13.5,
        textColor=TEXT,
    )
    blank_box_style = ParagraphStyle(
        "DiscoveryBlankHint",
        parent=styles["small"],
        fontName="Helvetica-Oblique",
        fontSize=8.0,
        leading=11,
        textColor=MUTED,
    )

    state = public_discovery_state(item)
    is_submitted = state == "submitted" or bool(item.get("submitted_at"))
    track = str(item.get("track") or "general")
    framing_defaults = default_discovery_framing(track)

    purpose = str(item.get("purpose") or "").strip() or framing_defaults["purpose"]
    intro_note = str(item.get("intro_note") or "").strip() or framing_defaults["intro_note"]
    closing_note = str(item.get("closing_note") or "").strip() or framing_defaults["closing_note"]
    questions = item.get("questions") or default_discovery_questions(track)
    answers = item.get("answers") or {}
    if not isinstance(answers, dict):
        answers = {}

    project_title = str(item.get("project_title") or "Project Discovery Questionnaire")
    client_name = str(item.get("client_name") or "-")
    company = str(item.get("company") or "-")
    client_email = str(item.get("client_email") or "-")
    expires_at = str(item.get("expires_at") or "")[:10] or "-"
    submitted_at = str(item.get("submitted_at") or "")[:10]

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )
    doc._watermark = None if is_submitted else "QUESTIONNAIRE"

    header = Table(
        [[
            Paragraph(f"PROJECT DISCOVERY<br/>{_esc(project_title)}", styles["title"]),
            Paragraph(
                f"{_esc(profile.full_name)}<br/>{_esc(profile.email)}<br/>{datetime.now():%B %Y}",
                styles["meta"],
            ),
        ]],
        colWidths=[110 * mm, 60 * mm],
    )
    header.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 14),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )

    status_label = f"Submitted ({submitted_at})" if is_submitted and submitted_at else ("Submitted" if is_submitted else "Awaiting Client Response")
    round_num = int(item.get("round_number") or 1)
    doc_type_text = f"Project Discovery Questionnaire (Round {round_num} Follow-up)" if round_num > 1 else "Initial Project Discovery Questionnaire"
    cover_rows = [
        [Paragraph("<b>Prepared for</b>", styles["label"]), Paragraph(_esc(f"{client_name}" + (f" ({company})" if company and company != "-" else "")), styles["body"])],
        [Paragraph("<b>Client email</b>", styles["label"]), Paragraph(_esc(client_email), styles["body"])],
        [Paragraph("<b>Prepared by</b>", styles["label"]), Paragraph(_esc(profile.full_name), styles["body"])],
        [Paragraph("<b>Document type</b>", styles["label"]), Paragraph(doc_type_text, styles["body"])],
        [Paragraph("<b>Status</b>", styles["label"]), Paragraph(_esc(status_label), styles["body"])],
        [Paragraph("<b>Link expires</b>", styles["label"]), Paragraph(_esc(expires_at), styles["body"])],
    ]
    cover_meta = Table(cover_rows, colWidths=[36 * mm, 134 * mm])
    cover_meta.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("BOX", (0, 0), (-1, -1), 0.6, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )

    story: list = [
        header,
        _cyan_rule(),
        Spacer(1, 8),
        Paragraph("INITIAL PROJECT DISCOVERY QUESTIONNAIRE", styles["kicker"]),
        Spacer(1, 4),
        Paragraph(
            _esc(project_title),
            ParagraphStyle("DiscoveryDocTitle", parent=styles["body"], fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=NAVY),
        ),
        Spacer(1, 6),
        Paragraph(f"<b>Purpose:</b> {_esc(purpose)}", styles["subtitle"]) if purpose else Spacer(1, 1),
        Spacer(1, 10),
        cover_meta,
        Spacer(1, 12),
    ]

    if intro_note:
        story.extend([
            _body_card([Paragraph(_esc(intro_note), styles["body"])]),
            Spacer(1, 12),
        ])

    for section_title, section_items in _group_questions(questions):
        story.append(_section_banner(_esc(section_title), styles))
        story.append(Spacer(1, 6))
        for number, question in section_items:
            q_label = re.sub(r"^\d+\.\s*", "", str(question.get("label") or "Question").strip()) or "Question"
            q_help = str(question.get("help") or "").strip()
            q_type = str(question.get("type") or "long_text")
            options = question.get("options") or []
            req_mark = " *" if question.get("required") else ""

            card_content: list = [
                Paragraph(f"<b>{number}.</b> {_esc(q_label)}{req_mark}", q_title_style),
            ]
            if q_help:
                card_content.append(Spacer(1, 2))
                card_content.append(Paragraph(_esc(q_help), styles["small"]))

            if is_submitted:
                ans_text = _format_answer(question, answers.get(str(question.get("id") or "")))
                card_content.append(Spacer(1, 5))
                ans_box = Table([[Paragraph(_esc(ans_text), answer_style)]], colWidths=[146 * mm])
                ans_box.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), CYAN_SOFT if ans_text != "Not provided" else WHITE),
                            ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                card_content.append(ans_box)
            else:
                card_content.append(Spacer(1, 5))
                if q_type == "yes_no":
                    card_content.append(Paragraph("[  ] Yes      [  ] No", styles["body"]))
                elif q_type in {"single_choice", "checkboxes"} and options:
                    opts_text = "<br/>".join(f"[  ] {_esc(opt)}" for opt in options)
                    card_content.append(Paragraph(opts_text, styles["body"]))
                else:
                    blank_height = 18 * mm if q_type == "long_text" else 10 * mm
                    blank_box = Table(
                        [[Paragraph("Response:", blank_box_style)]],
                        colWidths=[146 * mm],
                        rowHeights=[blank_height],
                    )
                    blank_box.setStyle(
                        TableStyle(
                            [
                                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                                ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ]
                        )
                    )
                    card_content.append(blank_box)

            story.append(KeepTogether([_body_card(card_content), Spacer(1, 6)]))
        story.append(Spacer(1, 6))

    if closing_note:
        story.extend([
            _section_banner("Closing Note", styles),
            Spacer(1, 6),
            _body_card([Paragraph(_esc(closing_note), styles["body"])]),
            Spacer(1, 12),
        ])

    story.extend([
        Paragraph(f"{_esc(profile.full_name)}  ·  {_esc(profile.email)}  ·  {_esc(profile.phone)}", styles["footer"]),
        Spacer(1, 4),
        Paragraph("Confidential project discovery brief.", styles["footer"]),
    ])

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return output_path
