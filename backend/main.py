"""FastAPI application for the Resume Builder & Job-Description Tailor."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ats import analyze_ats
from .engine import generate_or_tailor_resume
from .exporter import export_docx, export_pdf, resume_to_markdown
from .models import (
    ATSAnalysis,
    ExportRequest,
    GenerateResumeRequest,
    GenerateResumeResponse,
    ParseResumeResponse,
    StructuredResume,
)
from .parser import extract_text_from_bytes

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

load_dotenv(BASE_DIR / ".env")

app = FastAPI(
    title="ResumeForge — AI Resume Builder & JD Tailor",
    version="1.0.0",
    description="Create a tailored resume from a job description or update an existing resume to match a JD.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AnalyzeRequest(BaseModel):
    job_description: str = Field(min_length=10)
    resume: StructuredResume


@app.get("/api/health")
async def health() -> Dict[str, object]:
    """Return service health and available env-configured LLM providers."""
    return {
        "status": "ok",
        "env_providers": {
            "gemini": bool(os.getenv("GEMINI_API_KEY")),
            "openai": bool(os.getenv("OPENAI_API_KEY")),
            "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
        },
        "default_provider": os.getenv("DEFAULT_LLM_PROVIDER", "auto"),
    }


@app.post("/api/parse-resume", response_model=ParseResumeResponse)
async def parse_resume_endpoint(file: UploadFile = File(...)) -> ParseResumeResponse:
    """Extract text and detect sections from an uploaded PDF, DOCX, TXT, or MD resume."""
    filename = file.filename or "resume.txt"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 5 MB upload limit.")

    try:
        extracted, sections = extract_text_from_bytes(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse file: {exc}") from exc

    if not extracted:
        raise HTTPException(
            status_code=422,
            detail="No selectable text could be extracted from this file (it may be a scanned image PDF).",
        )

    return ParseResumeResponse(
        filename=filename,
        extracted_text=extracted,
        char_count=len(extracted),
        detected_sections=sections,
    )


@app.post("/api/generate", response_model=GenerateResumeResponse)
async def generate_endpoint(payload: GenerateResumeRequest) -> GenerateResumeResponse:
    """Generate a new resume from a JD or update an existing resume to match the JD."""
    return await generate_or_tailor_resume(payload)


@app.post("/api/analyze-ats", response_model=ATSAnalysis)
async def analyze_ats_endpoint(payload: AnalyzeRequest) -> ATSAnalysis:
    """Re-run ATS keyword and match scoring on an edited StructuredResume."""
    return analyze_ats(payload.job_description, payload.resume)


@app.post("/api/export")
async def export_endpoint(payload: ExportRequest) -> Response:
    """Export StructuredResume to PDF, DOCX, Markdown, or JSON."""
    safe_name = "".join(
        c if c.isalnum() or c in ("-", "_") else "_"
        for c in (payload.resume.contact.full_name or "tailored_resume")
    ).strip("_") or "tailored_resume"

    if payload.format == "pdf":
        pdf_bytes = export_pdf(payload.resume, payload.template)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'},
        )
    if payload.format == "docx":
        docx_bytes = export_docx(payload.resume, payload.template)
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.docx"'},
        )
    if payload.format == "markdown":
        md = resume_to_markdown(payload.resume)
        return Response(
            content=md.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.md"'},
        )

    json_bytes = json.dumps(payload.resume.model_dump(), indent=2).encode("utf-8")
    return Response(
        content=json_bytes,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.json"'},
    )


@app.get("/")
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
