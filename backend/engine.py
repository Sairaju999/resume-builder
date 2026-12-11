"""AI + Offline Resume Generation and Job-Description Tailoring Engine."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .ats import analyze_ats, extract_jd_keywords, extract_target_role, resume_to_plain_text
from .exporter import resume_to_markdown
from .models import (
    CandidateProfileInput,
    EducationItem,
    ExperienceItem,
    GenerateResumeRequest,
    GenerateResumeResponse,
    ProjectItem,
    StructuredResume,
)
from .parser import parse_resume_text

WEAK_OPENERS = [
    (r"^responsible for\s+", "Led "),
    (r"^helped\s+(?:with|to)?\s*", "Collaborated to "),
    (r"^worked on\s+", "Engineered "),
    (r"^assisted\s+(?:with|in)?\s*", "Supported and delivered "),
    (r"^tasked with\s+", "Executed "),
    (r"^involved in\s+", "Contributed to "),
    (r"^duties included\s+", "Delivered "),
]


def resolve_provider(requested: str, api_key: Optional[str]) -> Tuple[str, Optional[str]]:
    """Resolve which provider and key to use based on request and environment."""
    if requested == "offline":
        return "offline", None

    if requested == "gemini":
        key = api_key or os.getenv("GEMINI_API_KEY")
        return ("gemini", key) if key else ("offline", None)
    if requested == "openai":
        key = api_key or os.getenv("OPENAI_API_KEY")
        return ("openai", key) if key else ("offline", None)
    if requested == "anthropic":
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        return ("anthropic", key) if key else ("offline", None)

    # auto mode
    env_pref = os.getenv("DEFAULT_LLM_PROVIDER", "auto").lower()
    if env_pref in {"gemini", "openai", "anthropic"}:
        env_key = os.getenv(f"{env_pref.upper()}_API_KEY") or api_key
        if env_key:
            return env_pref, env_key

    for name, env_var in (
        ("gemini", "GEMINI_API_KEY"),
        ("openai", "OPENAI_API_KEY"),
        ("anthropic", "ANTHROPIC_API_KEY"),
    ):
        key = os.getenv(env_var)
        if key:
            return name, key

    return "offline", None


async def generate_or_tailor_resume(req: GenerateResumeRequest) -> GenerateResumeResponse:
    """Create a resume from a JD or update an existing resume to match the JD."""
    has_existing = bool(req.existing_resume_text and req.existing_resume_text.strip())
    mode = "updated" if has_existing else "created"

    provider, key = resolve_provider(req.provider, req.api_key)
    changes_made: List[str] = []
    structured: Optional[StructuredResume] = None
    provider_used = provider

    if provider != "offline" and key:
        try:
            structured, changes_made = await _run_llm(
                provider=provider,
                api_key=key,
                model_name=req.model_name,
                req=req,
                has_existing=has_existing,
            )
        except Exception as exc:
            # Graceful fallback to offline engine while noting why
            provider_used = f"offline (fallback from {provider})"
            structured, changes_made = _offline_generate_or_tailor(req, has_existing)
            changes_made.insert(0, f"LLM call failed ({type(exc).__name__}); used built-in ATS tailoring engine.")
    else:
        provider_used = "offline"
        structured, changes_made = _offline_generate_or_tailor(req, has_existing)

    markdown = resume_to_markdown(structured)
    ats = analyze_ats(
        job_description=req.job_description,
        resume_text_or_struct=structured,
        before_text=req.existing_resume_text if has_existing else None,
    )

    return GenerateResumeResponse(
        mode=mode,
        provider_used=provider_used,
        resume=structured,
        markdown=markdown,
        ats=ats,
        changes_made=changes_made,
    )


def _build_llm_prompts(req: GenerateResumeRequest, has_existing: bool) -> Tuple[str, str]:
    schema_hint = json.dumps(StructuredResume.model_json_schema(), indent=2)
    system_prompt = (
        "You are an expert executive resume writer and ATS optimization specialist.\n"
        "Respond ONLY with valid JSON containing two top-level keys:\n"
        '  "resume": <object matching the StructuredResume schema>,\n'
        '  "changes_made": <array of 3-8 concise bullet strings explaining what was created or updated>\n'
        "Rules:\n"
        "- Tailor vocabulary, summary, skill ordering, and bullet framing to the target Job Description.\n"
        "- Use strong action verbs and highlight measurable impact.\n"
        "- NEVER fabricate employers, job titles, degrees, dates, or fake metrics when updating an existing resume.\n"
        f"- Tone requested: {req.tone}.\n"
        f"StructuredResume JSON Schema:\n{schema_hint}"
    )

    if has_existing:
        user_prompt = (
            f"TASK: Update and tailor the candidate's EXISTING RESUME to match the JOB DESCRIPTION.\n\n"
            f"JOB DESCRIPTION:\n{req.job_description}\n\n"
            f"EXISTING RESUME:\n{req.existing_resume_text}\n"
        )
    else:
        profile_json = req.candidate_profile.model_dump_json(indent=2) if req.candidate_profile else "{}"
        user_prompt = (
            f"TASK: Create a brand-new, ATS-optimized resume tailored to the JOB DESCRIPTION.\n"
            f"Use any candidate details provided below; where details are omitted, provide clean, realistic "
            f"role-aligned placeholders (e.g., [Company Name], [Metric%]) so the candidate can customize quickly.\n\n"
            f"JOB DESCRIPTION:\n{req.job_description}\n\n"
            f"CANDIDATE PROFILE:\n{profile_json}\n"
        )
    return system_prompt, user_prompt


def _extract_json_payload(raw: str) -> Dict[str, Any]:
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1:
            cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


async def _run_llm(
    provider: str,
    api_key: str,
    model_name: Optional[str],
    req: GenerateResumeRequest,
    has_existing: bool,
) -> Tuple[StructuredResume, List[str]]:
    system_prompt, user_prompt = _build_llm_prompts(req, has_existing)

    if provider == "gemini":
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=api_key)
        model = model_name or "gemini-2.5-flash"
        resp = client.models.generate_content(
            model=model,
            contents=f"{system_prompt}\n\n{user_prompt}",
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.35,
            ),
        )
        raw_text = resp.text or ""
    elif provider == "openai":
        model = model_name or "gpt-4o-mini"
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.35,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            r.raise_for_status()
            raw_text = r.json()["choices"][0]["message"]["content"]
    elif provider == "anthropic":
        import anthropic  # type: ignore

        model = model_name or "claude-3-5-sonnet-latest"
        client = anthropic.AsyncAnthropic(api_key=api_key)
        msg = await client.messages.create(
            model=model,
            max_tokens=3000,
            temperature=0.35,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        raw_text = "".join(block.text for block in msg.content if getattr(block, "text", None))
    else:
        raise ValueError(f"Unsupported provider: {provider}")

    payload = _extract_json_payload(raw_text)
    resume = StructuredResume.model_validate(payload["resume"])
    changes = [str(c) for c in payload.get("changes_made", [])]
    return resume, changes


def _offline_generate_or_tailor(
    req: GenerateResumeRequest, has_existing: bool
) -> Tuple[StructuredResume, List[str]]:
    jd_keywords = extract_jd_keywords(req.job_description, limit=18)
    target_role = extract_target_role(req.job_description)

    if has_existing and req.existing_resume_text:
        return _offline_tailor_existing(req.existing_resume_text, req.job_description, jd_keywords, target_role, req.tone)
    return _offline_create_new(req.job_description, req.candidate_profile, jd_keywords, target_role, req.tone)


def _upgrade_bullet(bullet: str, tone: str) -> str:
    text = bullet.strip()
    for pattern, replacement in WEAK_OPENERS:
        new_text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
        if new_text != text:
            text = new_text
            break
    if text and text[0].islower():
        text = text[0].upper() + text[1:]
    if tone == "concise" and len(text) > 155:
        text = text[:152].rsplit(" ", 1)[0].rstrip(",;") + "."
    return text


def _offline_tailor_existing(
    existing_text: str,
    job_description: str,
    jd_keywords: List[str],
    target_role: str,
    tone: str,
) -> Tuple[StructuredResume, List[str]]:
    resume = parse_resume_text(existing_text)
    changes: List[str] = []
    full_lower = existing_text.lower()

    # 1. Align headline
    old_headline = resume.headline
    if target_role and target_role != "Target Role":
        if not old_headline:
            resume.headline = target_role
            changes.append(f"Added targeted headline '{target_role}' matching the job description.")
        elif target_role.lower() not in old_headline.lower():
            resume.headline = f"{target_role} | {old_headline}"
            changes.append(f"Updated headline to lead with '{target_role}'.")

    # 2. Prioritize skills & surface skills already evidenced in resume body
    existing_skills_lower = {s.lower(): s for s in resume.skills}
    prioritized: List[str] = []
    seen_skills = set()

    for kw in jd_keywords:
        kw_low = kw.lower()
        if kw_low in existing_skills_lower and kw_low not in seen_skills:
            prioritized.append(existing_skills_lower[kw_low])
            seen_skills.add(kw_low)
        elif re.search(r"(?<![a-z0-9])" + re.escape(kw_low) + r"(?![a-z0-9])", full_lower) and kw_low not in seen_skills:
            prioritized.append(kw)
            seen_skills.add(kw_low)
            changes.append(f"Promoted '{kw}' (found in your experience) into the Core Skills section.")

    for s in resume.skills:
        if s.lower() not in seen_skills:
            prioritized.append(s)
            seen_skills.add(s.lower())

    if prioritized != resume.skills:
        resume.skills = prioritized
        changes.append("Reordered Core Skills so job-description matches appear first for ATS & recruiter scan.")

    # 3. Tailor summary
    matched_skills = [
        kw for kw in jd_keywords if re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", full_lower)
    ]
    focus_terms = ", ".join(matched_skills[:5]) if matched_skills else ", ".join(resume.skills[:5])

    if resume.summary:
        if target_role != "Target Role" and target_role.lower() not in resume.summary.lower():
            resume.summary = (
                f"Results-driven {target_role} candidate with proven expertise in {focus_terms}. "
                + resume.summary
            )
            changes.append("Tailored Professional Summary to spotlight target role alignment and matching core competencies.")
    else:
        resume.summary = (
            f"Accomplished professional targeting {target_role}, bringing hands-on experience in "
            f"{focus_terms or 'delivering scalable solutions'} and a track record of measurable execution."
        )
        changes.append("Generated a tailored Professional Summary aligned to the job description.")

    # 4. Re-rank and polish experience bullets by JD relevance
    jd_kw_lower = [k.lower() for k in jd_keywords]
    rewritten_count = 0
    reordered_roles = 0
    for exp in resume.experience:
        scored_bullets: List[Tuple[int, int, str]] = []
        for idx, b in enumerate(exp.bullets):
            upgraded = _upgrade_bullet(b, tone)
            if upgraded != b:
                rewritten_count += 1
            b_low = upgraded.lower()
            hits = sum(1 for kw in jd_kw_lower if kw in b_low)
            scored_bullets.append((hits, -idx, upgraded))
        new_order = [item[2] for item in sorted(scored_bullets, reverse=True)]
        if new_order != exp.bullets:
            reordered_roles += 1
        exp.bullets = new_order

    if rewritten_count:
        changes.append(f"Strengthened {rewritten_count} bullet point(s) with stronger action verbs and {tone} framing.")
    if reordered_roles:
        changes.append(f"Prioritized JD-relevant accomplishments at the top of {reordered_roles} role(s).")

    if not changes:
        changes.append("Verified section structure and preserved verified accomplishments aligned to the target role.")

    return resume, changes


def _extract_jd_responsibilities(job_description: str) -> List[str]:
    lines = [re.sub(r"^[-•*●▪\s]+", "", l).strip() for l in job_description.splitlines()]
    candidates = [
        l for l in lines
        if 30 <= len(l) <= 180
        and not l.lower().startswith(("about ", "benefits", "salary", "equal opportunity", "location"))
    ]
    return candidates[:5]


def _offline_create_new(
    job_description: str,
    profile: Optional[CandidateProfileInput],
    jd_keywords: List[str],
    target_role: str,
    tone: str,
) -> Tuple[StructuredResume, List[str]]:
    p = profile or CandidateProfileInput()
    role_title = target_role if target_role != "Target Role" else "Software & Product Specialist"

    combined_skills: List[str] = []
    seen = set()
    for s in list(p.skills) + jd_keywords:
        if s and s.lower() not in seen:
            combined_skills.append(s)
            seen.add(s.lower())

    years_phrase = f" with {p.years_experience} of experience" if p.years_experience else ""
    top_skills_str = ", ".join(combined_skills[:6]) if combined_skills else "modern engineering & delivery"

    summary = (
        f"Detail-oriented {role_title}{years_phrase} specializing in {top_skills_str}. "
        f"Proven ability to translate business requirements into reliable, high-impact deliverables, "
        f"collaborate across cross-functional teams, and continuously improve quality and performance."
    )

    resp_lines = _extract_jd_responsibilities(job_description)
    experience: List[ExperienceItem] = []

    if p.background_notes.strip():
        note_bullets = [
            _upgrade_bullet(re.sub(r"^[-•*●▪\s]+", "", line), tone)
            for line in p.background_notes.splitlines()
            if line.strip()
        ]
        experience.append(
            ExperienceItem(
                role=role_title,
                company="[Current / Most Recent Company]",
                start_date="[Start Date]",
                end_date="Present",
                bullets=note_bullets[:5],
            )
        )
    else:
        bullets_primary = []
        for idx, resp in enumerate(resp_lines[:4]):
            cleaned = resp.rstrip(".")
            verb = ["Architected and delivered", "Led end-to-end execution of", "Optimized", "Collaborated cross-functionally to deliver"][idx % 4]
            bullets_primary.append(f"{verb} {cleaned[0].lower() + cleaned[1:] if cleaned else 'core initiatives'}, driving [X%] improvement.")
        if not bullets_primary:
            bullets_primary = [
                f"Designed and delivered scalable initiatives leveraging {', '.join(combined_skills[:3]) or 'core tools'}, improving key metrics by [X%].",
                "Partnered with stakeholders to scope requirements, mitigate risks, and ship milestones on schedule.",
                "Automated workflows and enforced quality standards, reducing manual effort by [X hours/week].",
            ]
        experience.append(
            ExperienceItem(
                role=role_title,
                company="[Target / Recent Organization]",
                location=p.location or "[City, State / Remote]",
                start_date="[Month YYYY]",
                end_date="Present",
                bullets=bullets_primary,
            )
        )

    projects = [
        ProjectItem(
            name=f"{role_title} Capstone / Portfolio Initiative",
            tech_stack=combined_skills[:4],
            bullets=[
                f"Built an end-to-end solution demonstrating proficiency in {', '.join(combined_skills[:3]) or 'target domain skills'}.",
                "Documented architecture, automated testing, and measurable performance benchmarks.",
            ],
        )
    ]

    education = [
        EducationItem(
            degree=p.education_notes.strip() or "B.S. in Computer Science / Related Field",
            institution="[University / Institution Name]",
            graduation_date="[Year]",
        )
    ]

    from .models import ContactInfo

    resume = StructuredResume(
        contact=ContactInfo(
            full_name=p.full_name.strip() or "[Your Full Name]",
            email=p.email.strip() or "[your.email@example.com]",
            phone=p.phone.strip() or "[+1 (555) 000-0000]",
            location=p.location.strip() or "[City, State]",
            linkedin=p.linkedin.strip(),
            github=p.github.strip(),
        ),
        headline=role_title,
        summary=summary,
        skills=combined_skills[:16],
        experience=experience,
        projects=projects,
        education=education,
    )

    changes = [
        f"Created a structured {role_title} resume aligned to the job description.",
        f"Incorporated {len(combined_skills[:16])} high-priority skills extracted from the job posting.",
        "Added targeted summary, impact-oriented bullet templates, project highlight, and education section.",
        "Marked bracketed placeholders (e.g. [Company Name], [X%]) for quick personalization before applying.",
    ]
    return resume, changes
