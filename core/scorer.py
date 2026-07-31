"""Combines per-category analysis into a single weighted ATS-friendliness report."""

from . import analyzer
from .extractor import ExtractionResult

# Category weights must sum to 1.0
WEIGHTS = {
    "format": 0.15,
    "contact_info": 0.10,
    "sections": 0.15,
    "content_quality": 0.20,
    "keywords": 0.15,
    "readability_length": 0.15,
    "formatting_consistency": 0.10,
}

CATEGORY_LABELS = {
    "format": "File & Format Compatibility",
    "contact_info": "Contact Information",
    "sections": "Standard Section Headings",
    "content_quality": "Content Quality (Action Verbs & Impact)",
    "keywords": "Keyword Optimization",
    "readability_length": "Readability & Length",
    "formatting_consistency": "Formatting Consistency",
}


def grade_for(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "F"


def analyze_resume(extraction: ExtractionResult, job_description: str = "") -> dict:
    text = extraction.text

    results = {
        "format": analyzer.check_format(extraction),
        "contact_info": analyzer.check_contact_info(text),
        "sections": analyzer.check_sections(text),
        "content_quality": analyzer.check_content_quality(text),
        "keywords": analyzer.check_keywords(text, job_description),
        "readability_length": analyzer.check_readability_length(text),
        "formatting_consistency": analyzer.check_formatting_consistency(text, extraction),
    }

    overall = sum(results[cat]["score"] * WEIGHTS[cat] for cat in WEIGHTS)
    overall = round(overall, 1)

    critical_issues = []
    warnings = []
    for cat, res in results.items():
        for f in res["findings"]:
            if f["level"] == "critical":
                critical_issues.append((CATEGORY_LABELS[cat], f["message"]))
            elif f["level"] == "warning":
                warnings.append((CATEGORY_LABELS[cat], f["message"]))

    return {
        "overall_score": overall,
        "grade": grade_for(overall),
        "categories": {
            cat: {
                "label": CATEGORY_LABELS[cat],
                "weight": WEIGHTS[cat],
                "score": results[cat]["score"],
                "findings": results[cat]["findings"],
            }
            for cat in WEIGHTS
        },
        "critical_issues": critical_issues,
        "warnings": warnings,
        "critical_count": len(critical_issues),
        "warning_count": len(warnings),
    }
