# ResumeForge — AI Resume Builder & Job Description Tailor

**Live Demo:** https://resume-builder-mauve-two.vercel.app

A full-stack web application that:
1. **Creates a tailored resume** from a job description (with optional candidate profile notes).
2. **Updates an existing resume** (pasted text or uploaded `.pdf`, `.docx`, `.txt`, `.md`) to match a target job description—prioritizing relevant skills, aligning the summary, strengthening bullet points, and calculating before/after ATS match scores.

## Features

- **Two Workflows**: Create from JD or Tailor Existing Resume.
- **Document Upload & Parsing**: Extract text & sections from `.pdf` (PyMuPDF), `.docx` (OOXML / `python-docx`), `.txt`, and `.md`.
- **AI + Offline Engine**: Supports **Google Gemini**, **OpenAI**, and **Anthropic Claude** (via `.env` or per-session UI settings), plus a built-in **Offline ATS Tailoring Engine** so it works immediately with zero API keys.
- **ATS Match & Keyword Gap Analysis**: Shows match score (and before/after improvement), matched vs. missing keywords, and tailoring recommendations.
- **Live Editable Preview & Multi-Format Export**: Fine-tune directly in the browser and export to **PDF**, **DOCX**, **Markdown**, **JSON**, or **Print**.

## Quick Start

From inside `resume-builder/`:

```powershell
# Optional: copy .env.example to .env and add an API key
copy .env.example .env

# Run the FastAPI server
python -m uvicorn backend.main:app --reload --port 8000
```

Then open http://127.0.0.1:8000 in your browser.

## Running Tests

```powershell
python -m pytest tests/test_resume_builder.py -v
```
