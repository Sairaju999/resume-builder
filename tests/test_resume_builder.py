"""End-to-end unit and API tests for ResumeForge."""

from __future__ import annotations

import unittest

import fitz
from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

SAMPLE_JD = """
Senior Backend Engineer (Python / Cloud)
We are looking for a Senior Backend Engineer to build scalable REST APIs and microservices.
Responsibilities:
- Build backend services in Python and FastAPI backed by PostgreSQL and Redis.
- Containerize services with Docker and deploy on AWS using Kubernetes and Terraform.
- Implement automated unit testing with pytest and CI/CD pipelines via GitHub Actions.
Qualifications:
- 4+ years of backend software engineering experience.
- Proficiency in Python, SQL, PostgreSQL, Docker, AWS, and REST APIs.
"""

SAMPLE_RESUME = """
Jordan Lee
Software Engineer
jordan.lee@example.com | 555-234-8910 | Austin, TX | linkedin.com/in/jordanlee

Summary
Backend developer building web APIs and cloud tools.

Skills
Python, Flask, SQL, Git, Linux

Experience
Software Engineer | Nimbus Data Corp | Jan 2022 - Present
- Worked on Python and FastAPI microservices handling 10M+ requests per day.
- Responsible for PostgreSQL query optimization and Redis caching, cutting latency by 40%.
- Helped with Docker containerization on AWS and pytest automated testing.

Education
B.S. in Computer Science, UT Austin, 2020
"""


class ResumeBuilderTests(unittest.TestCase):
    def test_health_endpoint(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "env_providers" in data

    def test_create_resume_from_jd_only(self):
        resp = client.post(
            "/api/generate",
            json={
                "job_description": SAMPLE_JD,
                "provider": "offline",
                "candidate_profile": {
                    "full_name": "Taylor Morgan",
                    "email": "taylor@example.com",
                    "skills": ["Python", "FastAPI", "Docker"],
                    "years_experience": "5 years",
                },
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "created"
        assert data["resume"]["contact"]["full_name"] == "Taylor Morgan"
        assert "Python" in data["resume"]["skills"]
        assert data["ats"]["score"] >= 50
        assert data["ats"]["before_score"] is None
        assert "# Taylor Morgan" in data["markdown"]

    def test_update_existing_resume_according_to_jd(self):
        resp = client.post(
            "/api/generate",
            json={
                "job_description": SAMPLE_JD,
                "existing_resume_text": SAMPLE_RESUME,
                "provider": "offline",
                "tone": "impact",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "updated"
        assert data["ats"]["before_score"] is not None
        assert data["ats"]["score"] >= data["ats"]["before_score"]
        skills_lower = [s.lower() for s in data["resume"]["skills"]]
        assert "fastapi" in skills_lower
        assert "docker" in skills_lower
        assert data["resume"]["experience"][0]["company"] == "Nimbus Data Corp"
        bullets_joined = " ".join(data["resume"]["experience"][0]["bullets"])
        assert "Responsible for" not in bullets_joined
        assert len(data["changes_made"]) >= 1

    def test_export_pdf_docx_markdown_and_reparse(self):
        gen = client.post(
            "/api/generate",
            json={"job_description": SAMPLE_JD, "existing_resume_text": SAMPLE_RESUME, "provider": "offline"},
        ).json()
        resume_obj = gen["resume"]

        # 1. Export PDF and verify valid PDF + parse it back via /api/parse-resume
        pdf_resp = client.post(
            "/api/export",
            json={"resume": resume_obj, "format": "pdf", "template": "modern"},
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")

        doc = fitz.open(stream=pdf_resp.content, filetype="pdf")
        assert doc.page_count >= 1
        doc.close()

        parse_pdf = client.post(
            "/api/parse-resume",
            files={"file": ("resume.pdf", pdf_resp.content, "application/pdf")},
        )
        assert parse_pdf.status_code == 200
        assert "Jordan Lee" in parse_pdf.json()["extracted_text"]
        assert "experience" in parse_pdf.json()["detected_sections"]

        # 2. Export DOCX and verify ZIP header + parse it back via /api/parse-resume
        docx_resp = client.post(
            "/api/export",
            json={"resume": resume_obj, "format": "docx", "template": "classic"},
        )
        assert docx_resp.status_code == 200
        assert docx_resp.content.startswith(b"PK")

        parse_docx = client.post(
            "/api/parse-resume",
            files={
                "file": (
                    "resume.docx",
                    docx_resp.content,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert parse_docx.status_code == 200
        assert "Jordan Lee" in parse_docx.json()["extracted_text"]

        # 3. Export Markdown
        md_resp = client.post(
            "/api/export",
            json={"resume": resume_obj, "format": "markdown", "template": "minimal"},
        )
        assert md_resp.status_code == 200
        assert "# Jordan Lee" in md_resp.text

    def test_analyze_ats_endpoint(self):
        gen = client.post(
            "/api/generate",
            json={"job_description": SAMPLE_JD, "provider": "offline"},
        ).json()
        ats_resp = client.post(
            "/api/analyze-ats",
            json={"job_description": SAMPLE_JD, "resume": gen["resume"]},
        )
        assert ats_resp.status_code == 200
        assert 0 <= ats_resp.json()["score"] <= 100

    def test_frontend_index_served(self):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "ResumeForge" in resp.text


if __name__ == "__main__":
    unittest.main()
