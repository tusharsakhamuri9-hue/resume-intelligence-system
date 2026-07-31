"""
Reference data for the resume intelligence engine:
curated word lists, section-heading synonyms, and regex patterns.
Kept dependency-free (no spaCy/nltk) so the whole project runs with
just python-docx + pdfplumber + streamlit.
"""

import re

# ---------------------------------------------------------------------------
# Strong action verbs (bullets should ideally start with one of these)
# ---------------------------------------------------------------------------
ACTION_VERBS = {
    "achieved", "administered", "advanced", "advised", "analyzed", "architected",
    "assembled", "authored", "automated", "boosted", "budgeted", "built",
    "championed", "coached", "collaborated", "conceived", "conducted",
    "configured", "constructed", "consulted", "coordinated", "created",
    "cultivated", "decreased", "delivered", "deployed", "designed", "developed",
    "devised", "directed", "drove", "earned", "engineered", "enhanced",
    "established", "evaluated", "executed", "expanded", "expedited",
    "facilitated", "forecasted", "formulated", "founded", "generated",
    "guided", "headed", "identified", "implemented", "improved", "increased",
    "influenced", "initiated", "innovated", "instituted", "instructed",
    "integrated", "introduced", "invented", "launched", "led", "leveraged",
    "maintained", "managed", "mentored", "migrated", "minimized", "modernized",
    "monitored", "motivated", "negotiated", "operated", "optimized",
    "orchestrated", "organized", "overhauled", "oversaw", "partnered",
    "pioneered", "planned", "presented", "prioritized", "produced",
    "programmed", "promoted", "proposed", "provided", "published",
    "quantified", "recruited", "redesigned", "reduced", "refined",
    "reorganized", "reported", "researched", "resolved", "restructured",
    "revamped", "reviewed", "scaled", "scheduled", "secured", "simplified",
    "solved", "spearheaded", "standardized", "streamlined", "strengthened",
    "supervised", "supported", "surpassed", "targeted", "trained",
    "transformed", "translated", "trimmed", "upgraded", "utilized",
    "validated", "won",
}

# Weak / filler openers that are common but low-impact
WEAK_OPENERS = {
    "responsible", "responsible for", "worked", "helped", "helped with",
    "was responsible", "duties included", "tasked with", "involved in",
    "assisted", "participated",
}

# Overused resume buzzwords / clichés (flag if used too often)
BUZZWORDS = {
    "hardworking", "hard-working", "team player", "detail-oriented",
    "detail oriented", "results-driven", "results driven", "synergy",
    "go-getter", "go getter", "think outside the box", "self-starter",
    "self starter", "dynamic", "passionate", "people person",
    "proven track record", "fast-paced", "fast paced", "wear many hats",
    "value add", "value-add", "bottom line", "win-win", "circle back",
    "best of breed", "guru", "ninja", "rockstar",
}

# Irregular past participles (for the lightweight passive-voice heuristic)
IRREGULAR_PARTICIPLES = {
    "built", "chosen", "done", "driven", "given", "gone", "grown", "held",
    "known", "led", "made", "met", "paid", "sent", "shown", "spent", "taken",
    "taught", "told", "won", "written", "brought", "bought", "caught",
    "sold", "sought", "spoken",
}
BE_VERBS = {"is", "are", "was", "were", "been", "being", "be"}

# Section heading synonyms -> canonical category
SECTION_SYNONYMS = {
    "summary": [
        "summary", "professional summary", "career summary", "objective",
        "career objective", "profile", "professional profile", "about me",
    ],
    "experience": [
        "experience", "work experience", "professional experience",
        "employment history", "work history", "career history",
    ],
    "education": [
        "education", "academic background", "educational qualifications",
        "academic qualifications",
    ],
    "skills": [
        "skills", "technical skills", "core competencies", "key skills",
        "competencies", "skill set",
    ],
    "projects": [
        "projects", "personal projects", "academic projects", "key projects",
    ],
    "certifications": [
        "certifications", "certificates", "licenses", "licenses & certifications",
    ],
}

# Common technical / soft skill keywords used for a generic keyword-density
# check when no job description is supplied. Not exhaustive by design.
GENERIC_KEYWORDS = {
    "python", "java", "javascript", "typescript", "sql", "nosql", "aws",
    "azure", "gcp", "docker", "kubernetes", "react", "node.js", "git",
    "linux", "machine learning", "data analysis", "data analytics",
    "project management", "agile", "scrum", "communication", "leadership",
    "problem solving", "excel", "power bi", "tableau", "rest api",
    "ci/cd", "testing", "automation", "cloud computing", "cybersecurity",
}

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "of", "in", "on", "at", "to",
    "for", "with", "by", "from", "as", "is", "are", "was", "were", "be",
    "been", "being", "this", "that", "these", "those", "it", "its", "i",
    "you", "he", "she", "we", "they", "them", "his", "her", "our", "your",
    "their", "not", "no", "so", "if", "than", "then", "will", "would",
    "can", "could", "should", "may", "might", "have", "has", "had",
}

# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(
    r"(\+?\d{1,3}[\s.-]?)?(\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{3,4}"
)
LINKEDIN_RE = re.compile(r"linkedin\.com/in/[A-Za-z0-9\-_/%]+", re.IGNORECASE)
URL_RE = re.compile(r"https?://[^\s,)]+|www\.[^\s,)]+", re.IGNORECASE)
METRIC_RE = re.compile(
    r"(\$\s?\d[\d,\.]*|\d+[\d,\.]*\s?%|\b\d[\d,\.]*\+?(\s+\w+){0,2}\s?"
    r"(users|clients|customers|hours|days|weeks|months|years|projects|"
    r"people|team|members|revenue|sales|leads|records|tickets|followers|"
    r"subscribers|views|impressions|downloads|units|accounts|stores|"
    r"locations|countries|employees|engineers|reports|applications|"
    r"transactions|orders|bugs|issues|incidents|x\b))",
    re.IGNORECASE,
)
DATE_RE_PATTERNS = [
    re.compile(r"\b\d{1,2}/\d{4}\b"),                      # 03/2020
    re.compile(r"\b\d{4}\s?[-–—]\s?\d{4}\b"),               # 2020-2022
    re.compile(r"\b\d{4}\s?[-–—]\s?(present|current)\b", re.IGNORECASE),
    re.compile(
        r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)"
        r"[a-z]*\.?\s+\d{4}\b", re.IGNORECASE,
    ),
]
