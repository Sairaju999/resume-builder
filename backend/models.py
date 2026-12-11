"""Pydantic schemas for the Resume Builder & Tailor API."""

from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ContactInfo(BaseModel):
    full_name: str = Field(default="Alex Morgan")
    email: str = Field(default="alex.morgan@example.com")
    phone: str = Field(default="")
    location: str = Field(default="")
    linkedin: str = Field(default="")
    github: str = Field(default="")
    portfolio: str = Field(default="")


class ExperienceItem(BaseModel):
    role: str
    company: str
    location: str = ""
    start_date: str = ""
    end_date: str = "Present"
    bullets: List[str] = Field(default_factory=list)


class EducationItem(BaseModel):
    degree: str
    institution: str
    location: str = ""
    graduation_date: str = ""
    details: str = ""


class ProjectItem(BaseModel):
    name: str
    tech_stack: List[str] = Field(default_factory=list)
    link: str = ""
    bullets: List[str] = Field(default_factory=list)


class StructuredResume(BaseModel):
    contact: ContactInfo = Field(default_factory=ContactInfo)
    headline: str = ""
    summary: str = ""
    skills: List[str] = Field(default_factory=list)
    experience: List[ExperienceItem] = Field(default_factory=list)
    projects: List[ProjectItem] = Field(default_factory=list)
    education: List[EducationItem] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)


class CandidateProfileInput(BaseModel):
    """Optional candidate details when generating a brand-new resume from a JD."""

    full_name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    github: str = ""
    years_experience: str = ""
    background_notes: str = ""
    skills: List[str] = Field(default_factory=list)
    education_notes: str = ""


class ATSAnalysis(BaseModel):
    score: int = Field(ge=0, le=100)
    before_score: Optional[int] = Field(default=None, ge=0, le=100)
    target_role: str = ""
    matched_keywords: List[str] = Field(default_factory=list)
    missing_keywords: List[str] = Field(default_factory=list)
    added_or_highlighted_keywords: List[str] = Field(default_factory=list)
    strengths: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)


class GenerateResumeRequest(BaseModel):
    job_description: str = Field(min_length=20)
    existing_resume_text: Optional[str] = None
    candidate_profile: Optional[CandidateProfileInput] = None
    tone: Literal["impact", "technical", "executive", "concise"] = "impact"
    provider: Literal["auto", "gemini", "openai", "anthropic", "offline"] = "auto"
    model_name: Optional[str] = None
    api_key: Optional[str] = None
    template: Literal["modern", "classic", "minimal"] = "modern"


class GenerateResumeResponse(BaseModel):
    mode: Literal["created", "updated"]
    provider_used: str
    resume: StructuredResume
    markdown: str
    ats: ATSAnalysis
    changes_made: List[str] = Field(default_factory=list)


class ParseResumeResponse(BaseModel):
    filename: str
    extracted_text: str
    char_count: int
    detected_sections: List[str] = Field(default_factory=list)


class ExportRequest(BaseModel):
    resume: StructuredResume
    format: Literal["pdf", "docx", "markdown", "json"] = "pdf"
    template: Literal["modern", "classic", "minimal"] = "modern"
