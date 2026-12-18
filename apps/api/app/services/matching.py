"""Match score (0-100) between a student and a job, computed without an LLM (spec 7.2).

  40%  skill overlap (normalised names, synonym map)
  30%  embedding cosine similarity between resume and job description
  15%  experience level and graduation-year fit
  15%  location / work-mode preference fit

Pure functions only; the breakdown is stored in applications.match_breakdown.
"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

WEIGHTS = {"skills": 40, "semantic": 30, "experience": 15, "location": 15}
NEUTRAL = 0.5  # used when we lack the data to judge a component

# Cosine similarities from the local embedding model rarely leave this band; map it to 0..1.
SEMANTIC_LOW, SEMANTIC_HIGH = 0.45, 0.85

SYNONYMS = {
    "js": "javascript",
    "ts": "typescript",
    "py": "python",
    "python3": "python",
    "golang": "go",
    "c sharp": "c#",
    "cpp": "c++",
    "node": "node.js",
    "nodejs": "node.js",
    "react.js": "react",
    "reactjs": "react",
    "next": "next.js",
    "nextjs": "next.js",
    "vue.js": "vue",
    "vuejs": "vue",
    "postgres": "postgresql",
    "psql": "postgresql",
    "mongo": "mongodb",
    "k8s": "kubernetes",
    "tf": "tensorflow",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "ml": "machine learning",
    "dl": "deep learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llm": "large language models",
    "llms": "large language models",
    "genai": "generative ai",
    "gen ai": "generative ai",
    "aws": "amazon web services",
    "gcp": "google cloud",
    "ms excel": "excel",
    "microsoft excel": "excel",
    "dsa": "data structures and algorithms",
    "oops": "object oriented programming",
    "oop": "object oriented programming",
    "rest": "rest api",
    "restful": "rest api",
    "rest apis": "rest api",
}


def normalise_skill(skill: str) -> str:
    s = re.sub(r"\s+", " ", skill.strip().lower())
    s = s.removesuffix(" programming").removesuffix(" language")
    return SYNONYMS.get(s, s)


def skill_score(required: list[str], have: list[str]) -> tuple[float, list[str], list[str]]:
    req = {normalise_skill(s): s for s in required if s.strip()}
    if not req:
        return NEUTRAL, [], []
    got = {normalise_skill(s) for s in have if s.strip()}
    matched = [orig for norm, orig in req.items() if norm in got]
    missing = [orig for norm, orig in req.items() if norm not in got]
    return len(matched) / len(req), matched, missing


def semantic_score(similarity: float | None) -> float:
    if similarity is None:
        return NEUTRAL
    return min(1.0, max(0.0, (similarity - SEMANTIC_LOW) / (SEMANTIC_HIGH - SEMANTIC_LOW)))


def experience_score(
    job_type: str, experience_level: str, graduation_year: int | None, today: date
) -> float:
    if graduation_year is None:
        return NEUTRAL
    years_out = today.year - graduation_year  # negative while still studying
    studying = years_out < 0 or (years_out == 0 and today.month < 7)
    if job_type == "internship":
        return 1.0 if studying or years_out <= 0 else 0.6
    if experience_level == "fresher":
        return 1.0 if -1 <= years_out <= 1 else (0.7 if years_out < -1 else 0.5)
    if experience_level == "0-1":
        return 1.0 if 0 <= years_out <= 2 else (0.5 if years_out == -1 else 0.3)
    if experience_level == "1-3":
        return 1.0 if 1 <= years_out <= 4 else 0.3
    if experience_level == "3+":
        return 1.0 if years_out >= 3 else 0.2
    return NEUTRAL


def location_score(work_mode: str, location: str | None, preferred: list[str]) -> float:
    if work_mode == "remote":
        return 1.0
    prefs = [p.strip().lower() for p in preferred if p.strip()]
    if not prefs:
        return NEUTRAL
    loc = (location or "").strip().lower()
    if loc and any(p in loc or loc in p for p in prefs):
        return 1.0
    if any(p in ("anywhere", "any", "pan india", "india") for p in prefs):
        return 0.8
    if "remote" in prefs and work_mode == "hybrid":
        return 0.5
    return 0.0


@dataclass
class MatchResult:
    score: int
    breakdown: dict[str, Any]


def compute_match(
    *,
    job_skills: list[str],
    job_type: str,
    experience_level: str,
    work_mode: str,
    location: str | None,
    student_skills: list[str],
    graduation_year: int | None,
    preferred_locations: list[str],
    similarity: float | None,
    today: date,
) -> MatchResult:
    skills, matched, missing = skill_score(job_skills, student_skills)
    parts = {
        "skills": skills,
        "semantic": semantic_score(similarity),
        "experience": experience_score(job_type, experience_level, graduation_year, today),
        "location": location_score(work_mode, location, preferred_locations),
    }
    total = sum(parts[k] * w for k, w in WEIGHTS.items())
    return MatchResult(
        score=round(total),
        breakdown={
            "components": {
                k: {"score": round(parts[k] * 100), "weight": WEIGHTS[k]} for k in WEIGHTS
            },
            "matched_skills": matched,
            "missing_skills": missing,
            "similarity": None if similarity is None else round(similarity, 3),
        },
    )
