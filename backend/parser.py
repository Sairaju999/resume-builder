"""Resume document text extraction (PDF, DOCX, TXT/MD) and heuristic parsing."""

from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import List, Tuple

import fitz  # PyMuPDF

from .models import (
    ContactInfo,
    EducationItem,
    ExperienceItem,
    ProjectItem,
    StructuredResume,
)

SECTION_HEADERS = {
    "summary": {"summary", "professional summary", "profile", "about", "about me", "objective", "career objective"},
    "skills": {"skills", "technical skills", "core competencies", "technologies", "tech stack", "tools"},
    "experience": {"experience", "work experience", "professional experience", "employment", "employment history", "career history"},
    "projects": {"projects", "key projects", "selected projects", "personal projects"},
    "education": {"education", "academic background", "academics"},
    "certifications": {"certifications", "licenses & certifications", "certificates", "awards"},
}

DATE_RANGE_RE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\b(?:19|20)\d{2}\b)"
    r"\s*(?:-|–|—|to)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+\d{4}|\b(?:19|20)\d{2}\b|present|current|now)",
    re.IGNORECASE,
)


def extract_text_from_bytes(filename: str, content: bytes) -> Tuple[str, List[str]]:
    """Extract clean plain text and detected section names from PDF, DOCX, TXT, or MD."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        text = _extract_pdf(content)
    elif lower.endswith(".docx"):
        text = _extract_docx(content)
    elif lower.endswith((".txt", ".md", ".markdown")):
        text = _decode_text(content)
    else:
        raise ValueError(
            "Unsupported file type. Please upload a .pdf, .docx, .txt, or .md resume."
        )

    cleaned = "\n".join(line.rstrip() for line in text.splitlines())
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    detected = detect_sections(cleaned)
    return cleaned, detected


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _extract_pdf(content: bytes) -> str:
    doc = fitz.open(stream=content, filetype="pdf")
    pages: List[str] = []
    try:
        for page in doc:
            pages.append(page.get_text("text"))
    finally:
        doc.close()
    return "\n".join(pages)


def _extract_docx(content: bytes) -> str:
    # Prefer python-docx if available, otherwise parse OOXML directly via zipfile
    try:
        import docx  # type: ignore

        document = docx.Document(io.BytesIO(content))
        lines: List[str] = []
        for para in document.paragraphs:
            if para.text.strip():
                lines.append(para.text)
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    lines.append(row_text)
        return "\n".join(lines)
    except ImportError:
        pass

    with zipfile.ZipFile(io.BytesIO(content)) as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Invalid DOCX file: missing word/document.xml")
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs: List[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        joined = "".join(texts).strip()
        if joined:
            paragraphs.append(joined)
    return "\n".join(paragraphs)


def _normalize_header(line: str) -> str:
    cleaned = re.sub(r"^[#*\-\s]+|[:\-*\s]+$", "", line).lower()
    return cleaned


def detect_sections(text: str) -> List[str]:
    detected: List[str] = []
    for line in text.splitlines():
        norm = _normalize_header(line)
        for canonical, aliases in SECTION_HEADERS.items():
            if norm in aliases and canonical not in detected:
                detected.append(canonical)
    return detected


def parse_resume_text(text: str) -> StructuredResume:
    """Parse raw resume text into a StructuredResume best-effort representation."""
    lines = [line.strip() for line in text.splitlines()]
    non_empty = [l for l in lines if l]

    contact = _extract_contact(text, non_empty)

    # Split text into sections
    buckets: dict[str, List[str]] = {
        "header": [],
        "summary": [],
        "skills": [],
        "experience": [],
        "projects": [],
        "education": [],
        "certifications": [],
    }
    current = "header"
    for line in lines:
        if not line:
            if buckets[current] and buckets[current][-1] != "":
                buckets[current].append("")
            continue
        norm = _normalize_header(line)
        matched_section = None
        if len(line) <= 45:
            for canonical, aliases in SECTION_HEADERS.items():
                if norm in aliases:
                    matched_section = canonical
                    break
        if matched_section:
            current = matched_section
        else:
            buckets[current].append(line)

    headline = _extract_headline(buckets["header"], contact.full_name)
    summary = " ".join(l for l in buckets["summary"] if l).strip()
    skills = _parse_skills(buckets["skills"])
    experience = _parse_experience(buckets["experience"])
    projects = _parse_projects(buckets["projects"])
    education = _parse_education(buckets["education"])
    certifications = [
        re.sub(r"^[-•*●▪\s]+", "", l).strip()
        for l in buckets["certifications"]
        if l.strip()
    ]

    return StructuredResume(
        contact=contact,
        headline=headline,
        summary=summary,
        skills=skills,
        experience=experience,
        projects=projects,
        education=education,
        certifications=certifications,
    )


def _extract_contact(text: str, non_empty: List[str]) -> ContactInfo:
    email_match = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    phone_match = re.search(
        r"(?:\+?\d{1,3}[\s\-.]?)?(?:\(?\d{3}\)?[\s\-.]?)\d{3}[\s\-.]?\d{4}",
        text,
    )
    linkedin_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+", text, re.I)
    github_match = re.search(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9\-_]+", text, re.I)

    full_name = ""
    if non_empty:
        first = re.sub(r"^[#*]+\s*", "", non_empty[0]).strip()
        if "@" not in first and len(first.split()) <= 5 and not any(c.isdigit() for c in first):
            full_name = first

    location = ""
    for line in non_empty[:6]:
        loc_match = re.search(r"\b([A-Z][a-zA-Z\s]+,\s*(?:[A-Z]{2}|[A-Z][a-zA-Z]+))\b", line)
        if loc_match and "@" not in loc_match.group(1):
            location = loc_match.group(1).strip()
            break

    return ContactInfo(
        full_name=full_name or "Candidate Name",
        email=email_match.group(0) if email_match else "",
        phone=phone_match.group(0) if phone_match else "",
        location=location,
        linkedin=linkedin_match.group(0) if linkedin_match else "",
        github=github_match.group(0) if github_match else "",
    )


def _extract_headline(header_lines: List[str], full_name: str) -> str:
    for line in header_lines[:5]:
        cleaned = re.sub(r"^[#*]+\s*", "", line).strip()
        if not cleaned or cleaned == full_name:
            continue
        if "@" in cleaned or "linkedin.com" in cleaned.lower() or "github.com" in cleaned.lower():
            continue
        if re.search(r"\d{3}.*\d{4}", cleaned):
            continue
        if 2 <= len(cleaned.split()) <= 10:
            return cleaned
    return ""


def _parse_skills(lines: List[str]) -> List[str]:
    skills: List[str] = []
    seen = set()
    for line in lines:
        if not line.strip():
            continue
        # Strip category prefixes like "Languages: Python, Go"
        cleaned = re.sub(r"^[-•*●▪\s]+", "", line)
        if ":" in cleaned:
            _, rhs = cleaned.split(":", 1)
            cleaned = rhs
        tokens = re.split(r"[,|•;/]+", cleaned)
        for tok in tokens:
            item = tok.strip()
            if item and len(item) <= 45 and item.lower() not in seen:
                skills.append(item)
                seen.add(item.lower())
    return skills


def _is_bullet(line: str) -> bool:
    return bool(re.match(r"^[-•*●▪◦]\s+", line))


def _strip_bullet(line: str) -> str:
    return re.sub(r"^[-•*●▪◦\s]+", "", line).strip()


def _parse_experience(lines: List[str]) -> List[ExperienceItem]:
    items: List[ExperienceItem] = []
    current: ExperienceItem | None = None

    for line in lines:
        if not line.strip():
            continue
        if _is_bullet(line):
            if current is None:
                current = ExperienceItem(role="Experience", company="Prior Role")
            current.bullets.append(_strip_bullet(line))
            continue

        date_match = DATE_RANGE_RE.search(line)
        if date_match or ("|" in line) or ("—" in line) or (" at " in line.lower()):
            if current is not None:
                items.append(current)
            start_date = date_match.group(1).strip() if date_match else ""
            end_date = date_match.group(2).strip() if date_match else ""
            head = DATE_RANGE_RE.sub("", line).strip(" |-–—,")

            role, company = _split_role_company(head)
            current = ExperienceItem(
                role=role or "Role",
                company=company or "Organization",
                start_date=start_date,
                end_date=end_date,
            )
        elif current is None:
            role, company = _split_role_company(line)
            current = ExperienceItem(role=role or line, company=company or "")
        else:
            # Continuation line or non-bulleted achievement
            if len(current.bullets) == 0 and not current.company:
                current.company = line
            else:
                current.bullets.append(line)

    if current is not None:
        items.append(current)
    return items


def _split_role_company(text: str) -> Tuple[str, str]:
    for sep in (" | ", " @ ", " at ", " — ", " – ", " - "):
        if sep in text:
            parts = [p.strip() for p in text.split(sep, 1)]
            return parts[0], parts[1]
    if "," in text:
        parts = [p.strip() for p in text.split(",", 1)]
        return parts[0], parts[1]
    return text.strip(), ""


def _parse_projects(lines: List[str]) -> List[ProjectItem]:
    items: List[ProjectItem] = []
    current: ProjectItem | None = None
    for line in lines:
        if not line.strip():
            continue
        if _is_bullet(line):
            if current is None:
                current = ProjectItem(name="Project")
            current.bullets.append(_strip_bullet(line))
        else:
            if current is not None:
                items.append(current)
            if "|" in line:
                name, stack = [p.strip() for p in line.split("|", 1)]
                tech = [t.strip() for t in re.split(r"[,/]+", stack) if t.strip()]
                current = ProjectItem(name=name, tech_stack=tech)
            else:
                current = ProjectItem(name=line.strip())
    if current is not None:
        items.append(current)
    return items


def _parse_education(lines: List[str]) -> List[EducationItem]:
    items: List[EducationItem] = []
    for line in lines:
        clean = _strip_bullet(line)
        if not clean:
            continue
        year_match = re.search(r"\b(19|20)\d{2}\b", clean)
        grad = year_match.group(0) if year_match else ""
        head = re.sub(r"\b(19|20)\d{2}(?:\s*[-–]\s*(?:19|20)\d{2})?\b", "", clean).strip(" |-–—,")
        if "|" in head:
            deg, inst = [p.strip() for p in head.split("|", 1)]
        elif "," in head:
            deg, inst = [p.strip() for p in head.split(",", 1)]
        else:
            deg, inst = head, ""
        items.append(EducationItem(degree=deg, institution=inst, graduation_date=grad))
    return items
