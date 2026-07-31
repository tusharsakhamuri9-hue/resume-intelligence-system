"""
Core NLP-lite analysis. Every function returns a dict:
    {
        "score": float 0-100,
        "findings": [ {"level": "good"|"warning"|"critical", "message": str}, ... ]
    }
so the scorer can combine them and the UI can render them uniformly.
"""

import re
from collections import Counter

from . import data
from .extractor import ExtractionResult

BULLET_SPLIT_RE = re.compile(r"[\u2022\u25CF\u25A0\-\*\u2013\u2014]\s+")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
WORD_RE = re.compile(r"[A-Za-z']+")


def _finding(level, message):
    return {"level": level, "message": message}


EXPLICIT_BULLET_RE = re.compile(r"^\s*[\u2022\u25CF\u25A0\u2013\u2014*\-]\s+")
CONTACT_LINE_RE = re.compile(
    r"@|linkedin\.com|github\.com|https?://|^\+?\d[\d\s().-]{7,}$"
)


def _looks_like_bullet_candidate(line: str) -> bool:
    """Filter out headings, contact lines, and skill/education one-liners
    that would otherwise be mis-scored as weak achievement bullets."""
    if CONTACT_LINE_RE.search(line):
        return False
    words = line.split()
    if len(words) < 4:
        return False
    if line.isupper():
        return False
    return True


def _split_into_bullets(text):
    """Best-effort split of resume body into bullet/line items.
    Prefers lines with an explicit bullet glyph; only falls back to a
    generic length heuristic if too few explicit bullets are found."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]

    explicit = []
    for line in lines:
        if EXPLICIT_BULLET_RE.match(line):
            cleaned = EXPLICIT_BULLET_RE.sub("", line, count=1).strip()
            if _looks_like_bullet_candidate(cleaned):
                explicit.append(cleaned)

    if len(explicit) >= 2:
        return explicit

    # Fallback: strip any leading bullet glyph from every line, then filter
    fallback = []
    for line in lines:
        cleaned = EXPLICIT_BULLET_RE.sub("", line, count=1).strip()
        if _looks_like_bullet_candidate(cleaned):
            fallback.append(cleaned)
    return fallback


# ---------------------------------------------------------------------------
# 1. File & Format Compatibility
# ---------------------------------------------------------------------------
def check_format(extraction: ExtractionResult) -> dict:
    findings = []
    score = 100

    if extraction.file_type == "pdf" and extraction.likely_scanned:
        findings.append(_finding(
            "critical",
            "This PDF appears to be scanned or image-based — ATS software "
            "likely cannot read any of its text. Export from Word/Google Docs "
            "as a native PDF instead of scanning a printout."
        ))
        score -= 60

    if extraction.file_type == "pdf" and extraction.likely_multi_column:
        findings.append(_finding(
            "warning",
            "This PDF looks like it uses a multi-column layout. Many ATS "
            "parsers read left-to-right line by line and will jumble "
            "multi-column content. A single-column layout is safest."
        ))
        score -= 20

    if extraction.file_type == "docx" and extraction.has_tables:
        findings.append(_finding(
            "warning",
            f"Found {extraction.table_count} table(s) in the document. "
            "Tables are frequently misread or skipped entirely by ATS "
            "parsers — use plain paragraphs and bullet lists instead."
        ))
        score -= 20

    if extraction.has_images:
        findings.append(_finding(
            "warning",
            f"Found {extraction.image_count} image/graphic element(s) "
            "(e.g. a headshot, icons, or logo). ATS systems ignore images, "
            "and any text inside them is invisible to the parser."
        ))
        score -= 10

    if extraction.file_type == "docx" and extraction.has_header_footer_content:
        findings.append(_finding(
            "critical",
            "Contact info or other content appears to be placed in a header "
            "or footer. Many ATS parsers skip headers/footers entirely — "
            "put your name and contact details in the main body instead."
        ))
        score -= 20

    if extraction.file_type == "docx" and len(extraction.distinct_fonts) > 3:
        findings.append(_finding(
            "warning",
            f"{len(extraction.distinct_fonts)} different fonts detected "
            f"({', '.join(extraction.distinct_fonts[:5])}...). Stick to one "
            "or two fonts for a cleaner, more parser-friendly document."
        ))
        score -= 10

    if not findings:
        findings.append(_finding(
            "good", "No major file-format or layout issues detected."
        ))

    return {"score": max(0, score), "findings": findings}


# ---------------------------------------------------------------------------
# 2. Contact Information
# ---------------------------------------------------------------------------
def check_contact_info(text: str) -> dict:
    findings = []
    score = 100
    head = "\n".join(text.split("\n")[:8])  # contact info is usually near the top

    has_email = bool(data.EMAIL_RE.search(text))
    has_phone = bool(data.PHONE_RE.search(head)) or bool(
        re.search(r"\d{3}[\s.-]?\d{3}[\s.-]?\d{4}", text)
    )
    has_linkedin = bool(data.LINKEDIN_RE.search(text))
    has_other_url = bool(data.URL_RE.search(text)) and not has_linkedin

    if has_email:
        findings.append(_finding("good", "Email address found."))
    else:
        findings.append(_finding("critical", "No email address detected — this is essential and must be present."))
        score -= 40

    if has_phone:
        findings.append(_finding("good", "Phone number found."))
    else:
        findings.append(_finding("warning", "No phone number clearly detected."))
        score -= 25

    if has_linkedin:
        findings.append(_finding("good", "LinkedIn profile link found."))
    else:
        findings.append(_finding(
            "warning",
            "No LinkedIn URL detected. Adding one is standard practice for "
            "most industries and gives recruiters an easy way to learn more."
        ))
        score -= 15

    if has_other_url:
        findings.append(_finding("good", "Portfolio/website link found."))

    return {"score": max(0, score), "findings": findings}


# ---------------------------------------------------------------------------
# 3. Standard Section Headings
# ---------------------------------------------------------------------------
def check_sections(text: str) -> dict:
    lower = text.lower()
    findings = []
    found_categories = []

    for category, synonyms in data.SECTION_SYNONYMS.items():
        if any(re.search(rf"(?m)^\s*{re.escape(s)}\s*:?\s*$", lower) or
               re.search(rf"(?m)^\s*{re.escape(s)}\s*:?\s*\n", lower)
               for s in synonyms):
            found_categories.append(category)
            continue
        # fallback: looser match anywhere on its own-ish line
        if any(s in lower for s in synonyms):
            found_categories.append(category)

    core_required = {"experience", "education", "skills"}
    missing_core = core_required - set(found_categories)

    score = 100
    for cat in sorted(found_categories):
        findings.append(_finding("good", f"Found a '{cat.title()}' section."))

    for cat in sorted(missing_core):
        findings.append(_finding(
            "critical",
            f"No clearly labeled '{cat.title()}' section found. Use a "
            f"standard heading (e.g. '{data.SECTION_SYNONYMS[cat][0].title()}') "
            "so ATS software can categorize your content correctly."
        ))
        score -= 25

    if "summary" not in found_categories:
        findings.append(_finding(
            "warning",
            "No Summary/Objective section found. A short summary at the top "
            "helps both ATS keyword matching and recruiter skimming."
        ))
        score -= 10

    return {"score": max(0, score), "findings": findings}


# ---------------------------------------------------------------------------
# 4. Content Quality: action verbs, achievements, passive voice, bullet length
# ---------------------------------------------------------------------------
def check_content_quality(text: str) -> dict:
    """
    Uses spaCy for real linguistic analysis instead of word-list/regex
    heuristics:
        - POS tagging to detect whether a bullet opens with a verb
        - Dependency parsing to detect passive-voice constructions
        - Named Entity Recognition (PERCENT/MONEY/CARDINAL/QUANTITY) to
          detect quantifiable achievements

    If spaCy or its model isn't installed, falls back to the lighter
    word-list/regex heuristics rather than crashing the whole report.
    """
    bullets = _split_into_bullets(text)
    findings = []
    score = 100

    if not bullets:
        findings.append(_finding(
            "critical",
            "Couldn't detect bullet points or substantial description lines. "
            "Use bullet points to describe your experience — they're far "
            "easier for both ATS systems and recruiters to scan."
        ))
        return {"score": 30, "findings": findings}

    try:
        from . import nlp_engine
        analyzed = nlp_engine.analyze_bullets(bullets)
        used_spacy = True
    except (ImportError, RuntimeError):
        analyzed = [_fallback_bullet_analysis(b) for b in bullets]
        used_spacy = False

    strong_start = 0
    weak_start = 0
    with_metrics = 0
    passive_count = 0
    overlong = 0

    for b, a in zip(bullets, analyzed):
        if a["starts_with_action_verb"]:
            strong_start += 1
        elif any(b.lower().startswith(w) for w in data.WEAK_OPENERS):
            weak_start += 1

        # NER-based metric detection, backed up by regex for numbers NER misses
        if a["has_metric_entity"] or data.METRIC_RE.search(b):
            with_metrics += 1

        if a["is_passive"]:
            passive_count += 1

        if len(b.split()) > 30:
            overlong += 1

    total = len(bullets)
    pct_strong = strong_start / total * 100
    pct_metrics = with_metrics / total * 100
    pct_passive = passive_count / total * 100
    pct_overlong = overlong / total * 100

    method_note = "based on POS tagging" if used_spacy else "based on a word-list heuristic (spaCy unavailable)"
    findings.append(_finding(
        "good" if pct_strong >= 70 else ("warning" if pct_strong >= 40 else "critical"),
        f"{pct_strong:.0f}% of bullet points start with a strong action verb "
        f"({strong_start}/{total}), {method_note}."
    ))
    if pct_strong < 70:
        score -= (70 - pct_strong) * 0.5

    metric_note = "detected via named entity recognition" if used_spacy else "detected via regex pattern matching"
    findings.append(_finding(
        "good" if pct_metrics >= 40 else ("warning" if pct_metrics >= 15 else "critical"),
        f"{pct_metrics:.0f}% of bullet points include a quantifiable metric "
        f"(numbers, %, $) ({with_metrics}/{total}), {metric_note}."
    ))
    if pct_metrics < 40:
        score -= (40 - pct_metrics) * 0.5

    passive_note = "detected via dependency parsing" if used_spacy else "detected via a be-verb heuristic"
    if pct_passive > 15:
        findings.append(_finding(
            "warning",
            f"~{pct_passive:.0f}% of bullet points use passive voice "
            f"({passive_note}). Rewriting in active voice "
            "('Led the team' vs. 'The team was led by me') reads stronger."
        ))
        score -= 10
    else:
        findings.append(_finding("good", "Passive voice usage is low."))

    if pct_overlong > 20:
        findings.append(_finding(
            "warning",
            f"{overlong} bullet point(s) are longer than 30 words. Keep "
            "bullets concise (1-2 lines) for readability."
        ))
        score -= 10

    if weak_start > 0:
        findings.append(_finding(
            "warning",
            f"{weak_start} bullet point(s) start with a weak phrase like "
            "'Responsible for' or 'Helped with' — lead with an action verb "
            "instead."
        ))
        score -= 5

    if not used_spacy:
        findings.append(_finding(
            "warning",
            "spaCy isn't installed (or its model isn't downloaded), so this "
            "section used a simpler fallback method. Run: pip install spacy "
            "&& python -m spacy download en_core_web_sm for more accurate "
            "results."
        ))

    return {"score": max(0, round(score)), "findings": findings}


def _fallback_bullet_analysis(bullet: str) -> dict:
    """Lightweight regex/word-list stand-in for nlp_engine.analyze_bullets,
    used only if spaCy isn't available."""
    words = bullet.split()
    first_word = re.match(r"[A-Za-z']+", bullet)
    first_word = first_word.group(0).lower() if first_word else ""
    starts_with_action_verb = first_word in data.ACTION_VERBS

    tokens = [w.lower().strip(".,;:") for w in words]
    is_passive = False
    for i, tok in enumerate(tokens[:-1]):
        if tok in data.BE_VERBS:
            nxt = tokens[i + 1]
            if nxt.endswith("ed") or nxt in data.IRREGULAR_PARTICIPLES:
                is_passive = True
                break

    has_metric_entity = bool(data.METRIC_RE.search(bullet))

    return {
        "starts_with_action_verb": starts_with_action_verb,
        "is_passive": is_passive,
        "has_metric_entity": has_metric_entity,
    }


# ---------------------------------------------------------------------------
# 5. Keyword Optimization
# ---------------------------------------------------------------------------
def check_keywords(text: str, job_description: str = "") -> dict:
    """
    Buzzword/stuffing checks stay lexicon-based (that's the right tool for
    spotting clichés). Job-description matching now uses TF-IDF
    vectorization + cosine similarity (scikit-learn) — a standard
    information-retrieval NLP technique — instead of raw word overlap, so
    it weighs terms by how distinctive they are rather than treating every
    word equally.
    """
    lower = text.lower()
    findings = []
    score = 100

    words = [w.lower() for w in WORD_RE.findall(text)]
    word_counts = Counter(w for w in words if w not in data.STOPWORDS and len(w) > 2)

    # Buzzword / cliché overuse
    buzz_hits = {b: lower.count(b) for b in data.BUZZWORDS if b in lower}
    if buzz_hits:
        top = sorted(buzz_hits.items(), key=lambda x: -x[1])[:5]
        findings.append(_finding(
            "warning",
            "Overused resume clichés detected: " +
            ", ".join(f"'{k}' ({v}x)" for k, v in top) +
            ". Replace with specific, evidence-backed accomplishments."
        ))
        score -= min(20, 5 * len(top))

    # Keyword stuffing: any single non-stopword repeated excessively
    stuffed = [w for w, c in word_counts.items() if c >= 8]
    if stuffed:
        findings.append(_finding(
            "warning",
            f"The word(s) {', '.join(stuffed[:5])} repeat very frequently, "
            "which can look like keyword stuffing to both ATS filters and "
            "human reviewers."
        ))
        score -= 10

    if job_description.strip():
        match_pct, extra_items, method = _match_against_jd(text, job_description)

        if method == "semantic":
            findings.append(_finding(
                "good" if match_pct >= 60 else ("warning" if match_pct >= 35 else "critical"),
                f"Resume-to-job-description semantic similarity: ~{match_pct:.0f}% "
                "(Sentence-BERT embeddings — measures meaning, not just shared words)."
            ))
            if extra_items:
                quoted = "; ".join(f'"{s}"' for s in extra_items)
                findings.append(_finding(
                    "warning",
                    "These job requirements don't have a strong match anywhere "
                    f"in the resume, even semantically: {quoted}"
                ))
        else:
            findings.append(_finding(
                "good" if match_pct >= 60 else ("warning" if match_pct >= 35 else "critical"),
                f"Resume-to-job-description similarity: ~{match_pct:.0f}% "
                "(TF-IDF cosine similarity). Install sentence-transformers for "
                "deeper semantic matching: pip install sentence-transformers"
            ))
            if extra_items:
                findings.append(_finding(
                    "warning",
                    "High-weight job-description terms missing from the resume: "
                    + ", ".join(extra_items) + ". Consider working these in "
                    "naturally if genuinely applicable."
                ))
        score = round(0.5 * score + 0.5 * match_pct)
    else:
        generic_hits = {kw for kw in data.GENERIC_KEYWORDS if kw in lower}
        findings.append(_finding(
            "good" if len(generic_hits) >= 5 else "warning",
            f"Detected {len(generic_hits)} common industry/technical "
            "keywords. Tip: paste a target job description for a precise "
            "TF-IDF similarity score."
        ))

    return {"score": max(0, min(100, score)), "findings": findings}


def _match_against_jd(resume_text: str, job_description: str):
    """
    Tries semantic similarity (Sentence-BERT) first, since it captures
    meaning rather than just shared words. Falls back to TF-IDF cosine
    similarity if sentence-transformers/torch aren't installed — TF-IDF
    is a much lighter dependency and still a legitimate NLP technique.

    Returns: (match_pct: float, extra_items: list[str], method: "semantic"|"tfidf")
    """
    try:
        from . import nlp_engine
        result = nlp_engine.semantic_match(resume_text, job_description)
        return result["overall_pct"], result["weak_jd_sentences"], "semantic"
    except ImportError:
        match_pct, missing_terms = _tfidf_similarity(resume_text, job_description)
        return match_pct, missing_terms, "tfidf"


def _tfidf_similarity(resume_text: str, job_description: str):
    """
    Vectorizes the resume and job description with TF-IDF (unigrams +
    bigrams), returns their cosine similarity as a 0-100 percentage, plus
    the highest-weighted job-description terms that don't appear at all
    in the resume.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1)
    tfidf_matrix = vectorizer.fit_transform([resume_text, job_description])
    similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
    match_pct = round(similarity * 100, 1)

    feature_names = vectorizer.get_feature_names_out()
    resume_vec = tfidf_matrix[0].toarray()[0]
    jd_vec = tfidf_matrix[1].toarray()[0]

    missing = [
        (feature_names[i], jd_vec[i])
        for i in range(len(feature_names))
        if jd_vec[i] > 0 and resume_vec[i] == 0
    ]
    missing.sort(key=lambda x: -x[1])
    missing_terms = [term for term, _ in missing[:8]]

    return match_pct, missing_terms


# ---------------------------------------------------------------------------
# 6. Readability & Length
# ---------------------------------------------------------------------------
def _count_syllables(word: str) -> int:
    word = word.lower().strip(".,;:!?")
    if not word:
        return 0
    vowels = "aeiouy"
    count = 0
    prev_is_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_is_vowel:
            count += 1
        prev_is_vowel = is_vowel
    if word.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def _flesch_reading_ease(text: str) -> float:
    sentences = [s for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    words = WORD_RE.findall(text)
    if not sentences or not words:
        return 0.0
    syllables = sum(_count_syllables(w) for w in words)
    n_words = len(words)
    n_sentences = len(sentences)
    score = (
        206.835
        - 1.015 * (n_words / n_sentences)
        - 84.6 * (syllables / n_words)
    )
    return round(score, 1)


def check_readability_length(text: str) -> dict:
    findings = []
    score = 100

    words = WORD_RE.findall(text)
    word_count = len(words)

    if word_count < 250:
        findings.append(_finding(
            "warning",
            f"Only ~{word_count} words detected. The resume may be too "
            "sparse — consider adding more detail on accomplishments."
        ))
        score -= 20
    elif word_count > 1000:
        findings.append(_finding(
            "warning",
            f"~{word_count} words detected. This likely runs beyond 2 pages "
            "— consider trimming to the most relevant, recent experience."
        ))
        score -= 15
    else:
        findings.append(_finding("good", f"Length looks reasonable (~{word_count} words)."))

    flesch = _flesch_reading_ease(text)
    if flesch >= 50:
        findings.append(_finding("good", f"Readability score: {flesch} (Flesch Reading Ease) — clear and easy to read."))
    elif flesch >= 30:
        findings.append(_finding("warning", f"Readability score: {flesch} (Flesch Reading Ease) — somewhat dense; consider shorter sentences."))
        score -= 10
    else:
        findings.append(_finding("warning", f"Readability score: {flesch} (Flesch Reading Ease) — quite dense/complex sentences."))
        score -= 15

    return {"score": max(0, score), "findings": findings}


# ---------------------------------------------------------------------------
# 7. Formatting Consistency
# ---------------------------------------------------------------------------
def check_formatting_consistency(text: str, extraction: ExtractionResult) -> dict:
    findings = []
    score = 100

    date_formats_used = set()
    for i, pattern in enumerate(data.DATE_RE_PATTERNS):
        if pattern.search(text):
            date_formats_used.add(i)

    if len(date_formats_used) > 1:
        findings.append(_finding(
            "warning",
            "Multiple different date formats appear to be used (e.g. "
            "'03/2020' vs 'March 2020' vs '2020-2022'). Pick one consistent "
            "format throughout."
        ))
        score -= 15
    elif date_formats_used:
        findings.append(_finding("good", "Date formatting looks consistent."))
    else:
        findings.append(_finding(
            "warning", "No clear dates detected for experience/education entries."
        ))
        score -= 10

    if extraction.file_type == "docx" and len(extraction.distinct_font_sizes) > 4:
        findings.append(_finding(
            "warning",
            f"{len(extraction.distinct_font_sizes)} different font sizes "
            "detected. Limit yourself to 2-3 sizes (e.g. name, headings, body)."
        ))
        score -= 10

    return {"score": max(0, score), "findings": findings}
