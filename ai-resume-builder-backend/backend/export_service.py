from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


def _add_bottom_border(paragraph, color_hex: str = "1E3A5F"):
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color_hex)
    pBdr.append(bottom)
    pPr.append(pBdr)


def _format_contact_line(contact: Dict[str, Any]) -> str:
    parts: List[str] = []
    for key in ("email", "phone", "location", "linkedin"):
        val = str(contact.get(key) or "").strip()
        if val:
            parts.append(val)
    for link in contact.get("links") or []:
        link_str = str(link).strip()
        if link_str and link_str not in parts:
            parts.append(link_str)
    return "  |  ".join(parts)


def generate_docx(resume: Dict[str, Any], output_path: Path) -> Path:
    """Generate a clean, single-column ATS-friendly DOCX resume."""
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Calibri"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

    # Header: Name
    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_p.paragraph_format.space_before = Pt(0)
    name_p.paragraph_format.space_after = Pt(2)
    name_run = name_p.add_run(str(resume.get("full_name", "Candidate Name")).upper())
    name_run.bold = True
    name_run.font.size = Pt(18)
    name_run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)

    # Target Title
    target_title = str(resume.get("target_title") or "").strip()
    if target_title:
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_p.paragraph_format.space_before = Pt(0)
        title_p.paragraph_format.space_after = Pt(3)
        title_run = title_p.add_run(target_title)
        title_run.bold = True
        title_run.font.size = Pt(11)
        title_run.font.color.rgb = RGBColor(0x37, 0x41, 0x51)

    # Contact line
    contact_line = _format_contact_line(resume.get("contact") or {})
    if contact_line:
        contact_p = doc.add_paragraph()
        contact_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        contact_p.paragraph_format.space_before = Pt(0)
        contact_p.paragraph_format.space_after = Pt(8)
        c_run = contact_p.add_run(contact_line)
        c_run.font.size = Pt(9.5)
        c_run.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)

    def add_section_heading(title: str):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(8)
        h.paragraph_format.space_after = Pt(4)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(title.upper())
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
        _add_bottom_border(h)

    # Summary
    summary = str(resume.get("summary") or "").strip()
    if summary:
        add_section_heading("Professional Summary")
        p = doc.add_paragraph(summary)
        p.paragraph_format.space_after = Pt(4)

    # Technical Skills
    skills = resume.get("skills") or []
    if skills:
        add_section_heading("Technical Skills")
        for group in skills:
            cat = str(group.get("category") or "Skills").strip()
            items = ", ".join(str(i).strip() for i in (group.get("items") or []) if str(i).strip())
            if items:
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(2)
                r_cat = p.add_run(f"{cat}: ")
                r_cat.bold = True
                p.add_run(items)

    # Experience
    experience = resume.get("experience") or []
    if experience:
        add_section_heading("Professional Experience")
        for exp in experience:
            role = str(exp.get("role") or "").strip()
            company = str(exp.get("company") or "").strip()
            duration = str(exp.get("duration") or "").strip()
            location = str(exp.get("location") or "").strip()

            header_p = doc.add_paragraph()
            header_p.paragraph_format.space_before = Pt(4)
            header_p.paragraph_format.space_after = Pt(2)
            header_p.paragraph_format.keep_with_next = True
            r_role = header_p.add_run(role)
            r_role.bold = True
            meta = " | ".join(x for x in [company, location, duration] if x)
            if meta:
                header_p.add_run(f" — {meta}")

            for bullet in exp.get("bullets") or []:
                b_text = str(bullet).strip()
                if b_text:
                    bp = doc.add_paragraph(b_text, style="List Bullet")
                    bp.paragraph_format.space_before = Pt(1)
                    bp.paragraph_format.space_after = Pt(2)

    # Projects
    projects = resume.get("projects") or []
    if projects:
        add_section_heading("Projects")
        for proj in projects:
            name = str(proj.get("name") or "").strip()
            tech = str(proj.get("tech_stack") or "").strip()
            link = str(proj.get("link") or "").strip()

            hp = doc.add_paragraph()
            hp.paragraph_format.space_before = Pt(4)
            hp.paragraph_format.space_after = Pt(2)
            hp.paragraph_format.keep_with_next = True
            r_name = hp.add_run(name)
            r_name.bold = True
            if tech:
                hp.add_run(f"  |  {tech}")
            if link:
                hp.add_run(f"  ({link})")

            for bullet in proj.get("bullets") or []:
                b_text = str(bullet).strip()
                if b_text:
                    bp = doc.add_paragraph(b_text, style="List Bullet")
                    bp.paragraph_format.space_before = Pt(1)
                    bp.paragraph_format.space_after = Pt(2)

    # Education
    education = resume.get("education") or []
    if education:
        add_section_heading("Education")
        for edu in education:
            degree = str(edu.get("degree") or "").strip()
            inst = str(edu.get("institution") or "").strip()
            year = str(edu.get("year") or "").strip()
            line = " — ".join(x for x in [degree, inst, year] if x)
            if line:
                p = doc.add_paragraph(line)
                p.paragraph_format.space_after = Pt(2)

    # Certifications
    certs = [str(c).strip() for c in (resume.get("certifications") or []) if str(c).strip()]
    if certs:
        add_section_heading("Certifications")
        for cert in certs:
            bp = doc.add_paragraph(cert, style="List Bullet")
            bp.paragraph_format.space_after = Pt(2)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    return output_path


def generate_pdf(resume: Dict[str, Any], output_path: Path) -> Path:
    """Generate a clean, single-column ATS-friendly PDF resume using pure-Python ReportLab."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    styles = getSampleStyleSheet()
    accent = colors.HexColor("#1E3A5F")
    dark_text = colors.HexColor("#1F2937")
    muted_text = colors.HexColor("#4B5563")

    name_style = ParagraphStyle(
        "ResumeName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        alignment=1,
        textColor=accent,
        spaceAfter=2,
    )
    title_style = ParagraphStyle(
        "ResumeTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14,
        alignment=1,
        textColor=dark_text,
        spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        alignment=1,
        textColor=muted_text,
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=accent,
        spaceBefore=8,
        spaceAfter=2,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.8,
        leading=13.5,
        textColor=dark_text,
        spaceAfter=3,
    )
    subhead_style = ParagraphStyle(
        "ResumeSubhead",
        parent=body_style,
        fontName="Helvetica-Bold",
        spaceBefore=4,
        spaceAfter=2,
        keepWithNext=True,
    )
    bullet_style = ParagraphStyle(
        "ResumeBullet",
        parent=body_style,
        leftIndent=14,
        firstLineIndent=-8,
        spaceAfter=2,
    )

    story: List[Any] = []

    story.append(Paragraph(escape(str(resume.get("full_name", "Candidate Name")).upper()), name_style))
    target_title = str(resume.get("target_title") or "").strip()
    if target_title:
        story.append(Paragraph(escape(target_title), title_style))

    contact_line = _format_contact_line(resume.get("contact") or {})
    if contact_line:
        story.append(Paragraph(escape(contact_line), contact_style))

    def add_section(heading: str):
        story.append(Paragraph(escape(heading.upper()), section_style))
        story.append(HRFlowable(width="100%", thickness=0.8, color=accent, spaceBefore=0, spaceAfter=4))

    summary = str(resume.get("summary") or "").strip()
    if summary:
        add_section("Professional Summary")
        story.append(Paragraph(escape(summary), body_style))

    skills = resume.get("skills") or []
    if skills:
        add_section("Technical Skills")
        for group in skills:
            cat = escape(str(group.get("category") or "Skills").strip())
            items = escape(", ".join(str(i).strip() for i in (group.get("items") or []) if str(i).strip()))
            if items:
                story.append(Paragraph(f"<b>{cat}:</b> {items}", body_style))

    experience = resume.get("experience") or []
    if experience:
        add_section("Professional Experience")
        for exp in experience:
            role = escape(str(exp.get("role") or "").strip())
            meta = escape(
                " | ".join(
                    str(exp.get(k) or "").strip()
                    for k in ("company", "location", "duration")
                    if str(exp.get(k) or "").strip()
                )
            )
            header = f"<b>{role}</b>" + (f" — {meta}" if meta else "")
            story.append(Paragraph(header, subhead_style))
            for bullet in exp.get("bullets") or []:
                b_text = str(bullet).strip()
                if b_text:
                    story.append(Paragraph(f"&bull; {escape(b_text)}", bullet_style))

    projects = resume.get("projects") or []
    if projects:
        add_section("Projects")
        for proj in projects:
            name = escape(str(proj.get("name") or "").strip())
            tech = escape(str(proj.get("tech_stack") or "").strip())
            link = escape(str(proj.get("link") or "").strip())
            line = f"<b>{name}</b>"
            if tech:
                line += f" | {tech}"
            if link:
                line += f" ({link})"
            story.append(Paragraph(line, subhead_style))
            for bullet in proj.get("bullets") or []:
                b_text = str(bullet).strip()
                if b_text:
                    story.append(Paragraph(f"&bull; {escape(b_text)}", bullet_style))

    education = resume.get("education") or []
    if education:
        add_section("Education")
        for edu in education:
            parts = [str(edu.get(k) or "").strip() for k in ("degree", "institution", "year")]
            line = " — ".join(p for p in parts if p)
            if line:
                story.append(Paragraph(escape(line), body_style))

    certs = [str(c).strip() for c in (resume.get("certifications") or []) if str(c).strip()]
    if certs:
        add_section("Certifications")
        for cert in certs:
            story.append(Paragraph(f"&bull; {escape(cert)}", bullet_style))

    story.append(Spacer(1, 4))
    doc.build(story)
    return output_path
