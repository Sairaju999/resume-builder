"""ATS keyword extraction, match scoring, and gap analysis."""

from __future__ import annotations

import re
from collections import Counter
from typing import Dict, List, Optional, Set, Tuple

from .models import ATSAnalysis, StructuredResume

# Curated catalog of high-signal skills/terms (stored lowercase -> display form)
KNOWN_SKILLS: Dict[str, str] = {
    "python": "Python",
    "java": "Java",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "c++": "C++",
    "c#": "C#",
    "go": "Go",
    "golang": "Golang",
    "rust": "Rust",
    "sql": "SQL",
    "nosql": "NoSQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "react": "React",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "vue": "Vue.js",
    "angular": "Angular",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "spring boot": "Spring Boot",
    "graphql": "GraphQL",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "microservices": "Microservices",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "terraform": "Terraform",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "google cloud": "Google Cloud",
    "ci/cd": "CI/CD",
    "github actions": "GitHub Actions",
    "jenkins": "Jenkins",
    "linux": "Linux",
    "git": "Git",
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "nlp": "NLP",
    "llm": "LLMs",
    "llms": "LLMs",
    "rag": "RAG",
    "generative ai": "Generative AI",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "scikit-learn": "scikit-learn",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "spark": "Apache Spark",
    "kafka": "Apache Kafka",
    "airflow": "Apache Airflow",
    "dbt": "dbt",
    "snowflake": "Snowflake",
    "bigquery": "BigQuery",
    "tableau": "Tableau",
    "power bi": "Power BI",
    "figma": "Figma",
    "html": "HTML5",
    "css": "CSS3",
    "tailwind": "Tailwind CSS",
    "agile": "Agile",
    "scrum": "Scrum",
    "product management": "Product Management",
    "a/b testing": "A/B Testing",
    "system design": "System Design",
    "distributed systems": "Distributed Systems",
    "observability": "Observability",
    "prometheus": "Prometheus",
    "grafana": "Grafana",
    "cybersecurity": "Cybersecurity",
    "oauth": "OAuth 2.0",
    "sso": "SSO",
    "unit testing": "Unit Testing",
    "pytest": "pytest",
    "playwright": "Playwright",
    "selenium": "Selenium",
    "data structures": "Data Structures",
    "algorithms": "Algorithms",
    "etl": "ETL",
    "data pipelines": "Data Pipelines",
    "stakeholder management": "Stakeholder Management",
    "cross-functional": "Cross-functional Collaboration",
    "leadership": "Technical Leadership",
    "mentoring": "Mentoring",
}

STOPWORDS: Set[str] = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of",
    "with", "by", "from", "as", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could", "should",
    "may", "might", "must", "can", "about", "into", "over", "after", "under",
    "above", "below", "between", "through", "during", "before", "while", "where",
    "when", "what", "which", "who", "whom", "whose", "why", "how", "all", "any",
    "both", "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "just", "also",
    "you", "your", "yours", "we", "our", "ours", "they", "their", "theirs", "this",
    "that", "these", "those", "it", "its", "if", "then", "else", "up", "out",
    "job", "role", "position", "company", "team", "work", "working", "experience",
    "years", "year", "plus", "required", "preferred", "requirements", "responsibilities",
    "qualifications", "including", "skills", "ability", "strong", "excellent",
    "good", "great", "build", "building", "develop", "developing", "design",
    "designing", "help", "support", "using", "use", "used", "across", "within",
    "well", "new", "high", "large", "end", "looking", "join", "seeking", "candidate",
    "ideal", "bonus", "nice", "benefits", "salary", "remote", "hybrid", "full",
    "time", "part", "equal", "opportunity", "employer", "please", "apply",
}

ACTION_VERBS: Set[str] = {
    "architected", "accelerated", "automated", "built", "collaborated", "created",
    "decreased", "delivered", "deployed", "designed", "developed", "drove",
    "eliminated", "engineered", "enhanced", "established", "executed", "expanded",
    "generated", "implemented", "improved", "increased", "initiated", "integrated",
    "launched", "led", "managed", "mentored", "migrated", "modernized",
    "optimized", "orchestrated", "owned", "pioneered", "reduced", "refactored",
    "scaled", "shipped", "simplified", "spearheaded", "standardized", "streamlined",
    "transformed", "unified",
}


def extract_target_role(job_description: str) -> str:
    """Infer the target job title from the job description."""
    lines = [line.strip() for line in job_description.splitlines() if line.strip()]
    for line in lines[:12]:
        match = re.match(
            r"^(?:job\s*title|title|role|position)\s*[:\-]\s*(.+)$",
            line,
            re.IGNORECASE,
        )
        if match:
            return match.group(1).strip(" -|•")[:80]

    for line in lines[:5]:
        cleaned = re.sub(r"^(?:we are looking for (?:a|an)\s+)", "", line, flags=re.I)
        cleaned = cleaned.strip(" -|•*#")
        if 2 <= len(cleaned.split()) <= 8 and not cleaned.lower().startswith(
            ("about ", "overview", "company", "summary", "responsibilities", "requirements")
        ):
            return cleaned[:80]
    return "Target Role"


def extract_jd_keywords(job_description: str, limit: int = 24) -> List[str]:
    """Extract prioritized technical skills and high-signal domain keywords from a JD."""
    jd_lower = job_description.lower()
    found: List[str] = []
    seen_lower: Set[str] = set()

    # 1. Exact known skills first (longest phrases first to catch "spring boot" before "spring")
    for raw_key in sorted(KNOWN_SKILLS.keys(), key=len, reverse=True):
        pattern = r"(?<![a-z0-9])" + re.escape(raw_key) + r"(?![a-z0-9])"
        if re.search(pattern, jd_lower):
            display = KNOWN_SKILLS[raw_key]
            if display.lower() not in seen_lower:
                found.append(display)
                seen_lower.add(display.lower())

    # 2. Extract capitalized/technical tokens and frequent meaningful terms
    raw_tokens = re.findall(r"\b[A-Za-z][A-Za-z0-9\+\#\.\-/]{1,24}\b", job_description)
    freq: Counter[str] = Counter()
    display_map: Dict[str, str] = {}
    for tok in raw_tokens:
        clean = tok.strip(".,;:()[]{}/")
        low = clean.lower()
        if len(low) < 3 or low in STOPWORDS or low in seen_lower:
            continue
        if low.isdigit():
            continue
        freq[low] += 1
        if low not in display_map:
            display_map[low] = clean

    for low, count in freq.most_common(40):
        if len(found) >= limit:
            break
        if count >= 2 or (display_map[low][0].isupper() and len(low) >= 3):
            found.append(display_map[low])
            seen_lower.add(low)

    return found[:limit]


def resume_to_plain_text(resume: StructuredResume) -> str:
    """Flatten a StructuredResume into searchable text for ATS scoring."""
    parts: List[str] = [
        resume.contact.full_name,
        resume.headline,
        resume.summary,
        " ".join(resume.skills),
        " ".join(resume.certifications),
    ]
    for exp in resume.experience:
        parts.append(f"{exp.role} {exp.company} {' '.join(exp.bullets)}")
    for proj in resume.projects:
        parts.append(f"{proj.name} {' '.join(proj.tech_stack)} {' '.join(proj.bullets)}")
    for edu in resume.education:
        parts.append(f"{edu.degree} {edu.institution} {edu.details}")
    return "\n".join(p for p in parts if p)


def _keyword_present(keyword: str, text_lower: str) -> bool:
    kw_lower = keyword.lower().strip()
    if not kw_lower:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(kw_lower) + r"(?![a-z0-9])"
    if re.search(pattern, text_lower):
        return True
    # Also handle plural/singular minor variants
    if kw_lower.endswith("s") and len(kw_lower) > 3:
        alt = kw_lower[:-1]
        if re.search(r"(?<![a-z0-9])" + re.escape(alt) + r"(?![a-z0-9])", text_lower):
            return True
    return False


def analyze_ats(
    job_description: str,
    resume_text_or_struct: str | StructuredResume,
    before_text: Optional[str] = None,
) -> ATSAnalysis:
    """Compute ATS score, matched/missing keywords, and actionable insights."""
    if isinstance(resume_text_or_struct, StructuredResume):
        resume_text = resume_to_plain_text(resume_text_or_struct)
        struct = resume_text_or_struct
    else:
        resume_text = resume_text_or_struct
        struct = None

    jd_keywords = extract_jd_keywords(job_description, limit=22)
    target_role = extract_target_role(job_description)
    text_lower = resume_text.lower()

    matched: List[str] = []
    missing: List[str] = []
    for kw in jd_keywords:
        if _keyword_present(kw, text_lower):
            matched.append(kw)
        else:
            missing.append(kw)

    before_score: Optional[int] = None
    added_or_highlighted: List[str] = []
    if before_text:
        before_lower = before_text.lower()
        before_matched = [kw for kw in jd_keywords if _keyword_present(kw, before_lower)]
        added_or_highlighted = [kw for kw in matched if kw not in before_matched]
        before_score = _compute_score(before_text, before_matched, jd_keywords, None)

    score = _compute_score(resume_text, matched, jd_keywords, struct)

    strengths: List[str] = []
    recommendations: List[str] = []

    if matched:
        strengths.append(
            f"Strong alignment on {len(matched)}/{max(len(jd_keywords), 1)} key job terms "
            f"({', '.join(matched[:6])}{'...' if len(matched) > 6 else ''})."
        )
    metric_hits = len(re.findall(r"\b\d+(?:\.\d+)?%|\$\d+[kKmMbB]?|\b\d+x\b|\b\d+\+", resume_text))
    if metric_hits >= 3:
        strengths.append(f"Contains {metric_hits} quantified impact metrics (percentages, scale, or revenue).")
    else:
        recommendations.append("Add more quantified outcomes (e.g., '% latency reduction', 'revenue impact', 'users served').")

    verb_hits = sum(1 for v in ACTION_VERBS if re.search(rf"\b{v}\b", text_lower))
    if verb_hits >= 4:
        strengths.append("Uses strong action verbs across accomplishments.")
    else:
        recommendations.append("Lead bullet points with stronger action verbs (e.g., Architected, Accelerated, Reduced, Scaled).")

    if missing:
        recommendations.append(
            f"Review missing JD keywords and add any you genuinely possess: {', '.join(missing[:8])}."
        )
    else:
        strengths.append("Covers all top extracted keywords from the job description.")

    if struct is not None and not struct.summary.strip():
        recommendations.append("Include a concise 2-3 sentence targeted summary tailored to the role.")

    return ATSAnalysis(
        score=score,
        before_score=before_score,
        target_role=target_role,
        matched_keywords=matched,
        missing_keywords=missing,
        added_or_highlighted_keywords=added_or_highlighted,
        strengths=strengths,
        recommendations=recommendations,
    )


def _compute_score(
    resume_text: str,
    matched: List[str],
    jd_keywords: List[str],
    struct: Optional[StructuredResume],
) -> int:
    kw_ratio = len(matched) / max(len(jd_keywords), 1)
    kw_score = round(kw_ratio * 70)

    text_lower = resume_text.lower()
    # Structure check (15 pts)
    section_points = 0
    if "@" in resume_text or (struct and struct.contact.email):
        section_points += 3
    if (struct and struct.summary) or any(w in text_lower for w in ("summary", "profile", "objective")):
        section_points += 3
    if (struct and struct.skills) or "skills" in text_lower:
        section_points += 3
    if (struct and struct.experience) or "experience" in text_lower:
        section_points += 3
    if (struct and struct.education) or "education" in text_lower:
        section_points += 3

    # Impact & action verbs (15 pts)
    metric_hits = len(re.findall(r"\b\d+(?:\.\d+)?%|\$\d+[kKmMbB]?|\b\d+x\b|\b\d+\+", resume_text))
    verb_hits = sum(1 for v in ACTION_VERBS if re.search(rf"\b{v}\b", text_lower))
    impact_points = min(8, metric_hits * 2) + min(7, verb_hits)

    total = max(5, min(100, kw_score + section_points + impact_points))
    return total
