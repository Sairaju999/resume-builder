"""Export StructuredResume to Markdown, PDF (via PyMuPDF), DOCX, and JSON."""

from __future__ import annotations

import html
import io
import zipfile
from typing import List
from xml.sax.saxutils import escape as xml_escape

import fitz  # PyMuPDF

from .models import StructuredResume


def resume_to_markdown(resume: StructuredResume) -> str:
    """Render a StructuredResume as clean, ATS-friendly Markdown."""
    lines: List[str] = []
    c = resume.contact
    lines.append(f"# {c.full_name or 'Candidate Name'}")
    if resume.headline:
        lines.append(f"**{resume.headline}**")

    contact_parts = [p for p in [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio] if p]
    if contact_parts:
        lines.append(" | ".join(contact_parts))
    lines.append("")

    if resume.summary:
        lines.append("## Professional Summary")
        lines.append(resume.summary)
        lines.append("")

    if resume.skills:
        lines.append("## Skills")
        lines.append(", ".join(resume.skills))
        lines.append("")

    if resume.experience:
        lines.append("## Experience")
        for exp in resume.experience:
            date_str = " – ".join(p for p in [exp.start_date, exp.end_date] if p)
            header = f"### {exp.role}"
            if exp.company:
                header += f" — {exp.company}"
            if date_str:
                header += f" ({date_str})"
            lines.append(header)
            if exp.location:
                lines.append(f"*{exp.location}*")
            for b in exp.bullets:
                lines.append(f"- {b}")
            lines.append("")

    if resume.projects:
        lines.append("## Projects")
        for proj in resume.projects:
            stack = f" | {', '.join(proj.tech_stack)}" if proj.tech_stack else ""
            lines.append(f"### {proj.name}{stack}")
            if proj.link:
                lines.append(proj.link)
            for b in proj.bullets:
                lines.append(f"- {b}")
            lines.append("")

    if resume.education:
        lines.append("## Education")
        for edu in resume.education:
            parts = [p for p in [edu.degree, edu.institution, edu.graduation_date] if p]
            lines.append(f"- **{' | '.join(parts)}**")
            if edu.details:
                lines.append(f"  {edu.details}")
        lines.append("")

    if resume.certifications:
        lines.append("## Certifications")
        for cert in resume.certifications:
            lines.append(f"- {cert}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _build_pdf_html(resume: StructuredResume, template: str) -> str:
    accent = {"modern": "#1d4ed8", "classic": "#111827", "minimal": "#334155"}.get(template, "#1d4ed8")
    font_family = "Georgia, serif" if template == "classic" else "Helvetica, Arial, sans-serif"

    c = resume.contact
    contact_parts = [html.escape(p) for p in [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio] if p]

    sections: List[str] = []

    if resume.summary:
        sections.append(
            f"<h2>Professional Summary</h2><p>{html.escape(resume.summary)}</p>"
        )

    if resume.skills:
        skills_html = " &bull; ".join(html.escape(s) for s in resume.skills)
        sections.append(f"<h2>Core Skills</h2><p class='skills'>{skills_html}</p>")

    if resume.experience:
        exp_blocks: List[str] = ["<h2>Experience</h2>"]
        for exp in resume.experience:
            dates = " – ".join(p for p in [exp.start_date, exp.end_date] if p)
            meta = " | ".join(html.escape(p) for p in [exp.company, exp.location, dates] if p)
            bullets_html = "".join(f"<li>{html.escape(b)}</li>" for b in exp.bullets)
            exp_blocks.append(
                f"<div class='item'>"
                f"<div class='item-title'>{html.escape(exp.role)}</div>"
                f"<div class='item-meta'>{meta}</div>"
                f"<ul>{bullets_html}</ul>"
                f"</div>"
            )
        sections.append("".join(exp_blocks))

    if resume.projects:
        proj_blocks: List[str] = ["<h2>Projects</h2>"]
        for proj in resume.projects:
            stack = ", ".join(proj.tech_stack)
            meta = " | ".join(html.escape(p) for p in [stack, proj.link] if p)
            bullets_html = "".join(f"<li>{html.escape(b)}</li>" for b in proj.bullets)
            proj_blocks.append(
                f"<div class='item'>"
                f"<div class='item-title'>{html.escape(proj.name)}</div>"
                + (f"<div class='item-meta'>{meta}</div>" if meta else "")
                + f"<ul>{bullets_html}</ul></div>"
            )
        sections.append("".join(proj_blocks))

    if resume.education:
        edu_blocks: List[str] = ["<h2>Education</h2>"]
        for edu in resume.education:
            meta = " | ".join(html.escape(p) for p in [edu.institution, edu.location, edu.graduation_date] if p)
            details = f"<p class='edu-details'>{html.escape(edu.details)}</p>" if edu.details else ""
            edu_blocks.append(
                f"<div class='item'>"
                f"<div class='item-title'>{html.escape(edu.degree)}</div>"
                f"<div class='item-meta'>{meta}</div>"
                f"{details}</div>"
            )
        sections.append("".join(edu_blocks))

    if resume.certifications:
        certs_html = "".join(f"<li>{html.escape(cert)}</li>" for cert in resume.certifications)
        sections.append(f"<h2>Certifications</h2><ul>{certs_html}</ul>")

    headline_html = f"<div class='headline'>{html.escape(resume.headline)}</div>" if resume.headline else ""
    contact_html = f"<div class='contact'>{' &nbsp;|&nbsp; '.join(contact_parts)}</div>" if contact_parts else ""

    return f"""
    <html>
    <head>
    <style>
      body {{
        font-family: {font_family};
        font-size: 9.8pt;
        line-height: 1.42;
        color: #1f2937;
      }}
      h1 {{
        font-size: 19pt;
        margin: 0 0 2pt 0;
        color: #0f172a;
      }}
      .headline {{
        font-size: 10.5pt;
        font-weight: bold;
        color: {accent};
        margin-bottom: 4pt;
      }}
      .contact {{
        font-size: 8.8pt;
        color: #4b5563;
        margin-bottom: 10pt;
        padding-bottom: 6pt;
        border-bottom: 1.5pt solid {accent};
      }}
      h2 {{
        font-size: 10.5pt;
        text-transform: uppercase;
        letter-spacing: 0.6pt;
        color: {accent};
        border-bottom: 0.75pt solid #cbd5e1;
        margin: 10pt 0 5pt 0;
        padding-bottom: 2pt;
      }}
      p {{
        margin: 0 0 6pt 0;
      }}
      .item {{
        margin-bottom: 7pt;
      }}
      .item-title {{
        font-weight: bold;
        font-size: 10pt;
        color: #0f172a;
      }}
      .item-meta {{
        font-size: 8.8pt;
        color: #475569;
        margin-bottom: 3pt;
      }}
      ul {{
        margin: 2pt 0 4pt 14pt;
        padding: 0;
      }}
      li {{
        margin-bottom: 2pt;
      }}
    </style>
    </head>
    <body>
      <h1>{html.escape(c.full_name or 'Candidate Name')}</h1>
      {headline_html}
      {contact_html}
      {"".join(sections)}
    </body>
    </html>
    """


def export_pdf(resume: StructuredResume, template: str = "modern") -> bytes:
    """Render StructuredResume into an ATS-friendly multi-page PDF using PyMuPDF Story."""
    html_str = _build_pdf_html(resume, template)
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)
    story = fitz.Story(html=html_str)
    mediabox = fitz.paper_rect("letter")
    content_rect = mediabox + (42, 40, -42, -40)

    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(content_rect)
        story.draw(device, None)
        writer.end_page()

    writer.close()
    return buf.getvalue()


def export_docx(resume: StructuredResume, template: str = "modern") -> bytes:
    """Export StructuredResume to a valid .docx document."""
    try:
        import docx  # type: ignore
        from docx.shared import Pt, RGBColor  # type: ignore

        doc = docx.Document()
        c = resume.contact
        title = doc.add_heading(c.full_name or "Candidate Name", level=0)
        if resume.headline:
            p = doc.add_paragraph()
            run = p.add_run(resume.headline)
            run.bold = True
            run.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)

        contact_parts = [p for p in [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio] if p]
        if contact_parts:
            cp = doc.add_paragraph(" | ".join(contact_parts))
            for run in cp.runs:
                run.font.size = Pt(9.5)

        if resume.summary:
            doc.add_heading("Professional Summary", level=1)
            doc.add_paragraph(resume.summary)

        if resume.skills:
            doc.add_heading("Core Skills", level=1)
            doc.add_paragraph(", ".join(resume.skills))

        if resume.experience:
            doc.add_heading("Experience", level=1)
            for exp in resume.experience:
                dates = " – ".join(p for p in [exp.start_date, exp.end_date] if p)
                meta = " | ".join(p for p in [exp.company, exp.location, dates] if p)
                ep = doc.add_paragraph()
                r1 = ep.add_run(exp.role)
                r1.bold = True
                if meta:
                    ep.add_run(f" — {meta}")
                for b in exp.bullets:
                    doc.add_paragraph(b, style="List Bullet")

        if resume.projects:
            doc.add_heading("Projects", level=1)
            for proj in resume.projects:
                pp = doc.add_paragraph()
                r = pp.add_run(proj.name)
                r.bold = True
                if proj.tech_stack:
                    pp.add_run(f" ({', '.join(proj.tech_stack)})")
                for b in proj.bullets:
                    doc.add_paragraph(b, style="List Bullet")

        if resume.education:
            doc.add_heading("Education", level=1)
            for edu in resume.education:
                parts = [p for p in [edu.degree, edu.institution, edu.graduation_date] if p]
                doc.add_paragraph(" | ".join(parts))
                if edu.details:
                    doc.add_paragraph(edu.details)

        if resume.certifications:
            doc.add_heading("Certifications", level=1)
            for cert in resume.certifications:
                doc.add_paragraph(cert, style="List Bullet")

        out = io.BytesIO()
        doc.save(out)
        return out.getvalue()
    except ImportError:
        return _export_minimal_ooxml_docx(resume)


def _export_minimal_ooxml_docx(resume: StructuredResume) -> bytes:
    """Pure-stdlib fallback OOXML .docx builder when python-docx is not installed."""
    paragraphs: List[tuple[str, bool]] = []
    c = resume.contact
    paragraphs.append((c.full_name or "Candidate Name", True))
    if resume.headline:
        paragraphs.append((resume.headline, True))
    contact_parts = [p for p in [c.email, c.phone, c.location, c.linkedin, c.github, c.portfolio] if p]
    if contact_parts:
        paragraphs.append((" | ".join(contact_parts), False))

    if resume.summary:
        paragraphs.append(("PROFESSIONAL SUMMARY", True))
        paragraphs.append((resume.summary, False))

    if resume.skills:
        paragraphs.append(("CORE SKILLS", True))
        paragraphs.append((", ".join(resume.skills), False))

    if resume.experience:
        paragraphs.append(("EXPERIENCE", True))
        for exp in resume.experience:
            dates = " - ".join(p for p in [exp.start_date, exp.end_date] if p)
            header = " | ".join(p for p in [exp.role, exp.company, exp.location, dates] if p)
            paragraphs.append((header, True))
            for b in exp.bullets:
                paragraphs.append((f"• {b}", False))

    if resume.projects:
        paragraphs.append(("PROJECTS", True))
        for proj in resume.projects:
            stack = f" ({', '.join(proj.tech_stack)})" if proj.tech_stack else ""
            paragraphs.append((f"{proj.name}{stack}", True))
            for b in proj.bullets:
                paragraphs.append((f"• {b}", False))

    if resume.education:
        paragraphs.append(("EDUCATION", True))
        for edu in resume.education:
            parts = [p for p in [edu.degree, edu.institution, edu.graduation_date] if p]
            paragraphs.append((" | ".join(parts), False))

    if resume.certifications:
        paragraphs.append(("CERTIFICATIONS", True))
        for cert in resume.certifications:
            paragraphs.append((f"• {cert}", False))

    body_xml_parts = []
    for text, is_bold in paragraphs:
        rpr = "<w:rPr><w:b/></w:rPr>" if is_bold else ""
        body_xml_parts.append(
            f"<w:p><w:r>{rpr}<w:t xml:space=\"preserve\">{xml_escape(text)}</w:t></w:r></w:p>"
        )

    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_xml_parts)}<w:sectPr/></w:body>'
        "</w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()
