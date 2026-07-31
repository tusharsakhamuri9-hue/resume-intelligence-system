# Resume Intelligence System — ATS Friendliness Checker

An NLP-powered tool that analyzes a resume (`.pdf` or `.docx`) and scores how
well it will survive an Applicant Tracking System (ATS), plus a full written
report of what to fix. Comes with both a **command-line tool** and a
**Streamlit web app**, built on the same analysis engine.

No resume data leaves your machine — everything runs locally with
lightweight, rule-based NLP (no external API calls, no heavy ML models).

## What it checks

| Category | Weight | What it looks at |
|---|---|---|
| File & Format Compatibility | 15% | Tables, images, headers/footers, scanned/image-based PDFs, multi-column layouts, font variety |
| Contact Information | 10% | Email, phone number, LinkedIn URL |
| Standard Section Headings | 15% | Summary, Experience, Education, Skills, Projects, Certifications |
| Content Quality | 20% | Strong action verbs, quantifiable achievements, passive voice, bullet length |
| Keyword Optimization | 15% | Overused clichés, keyword stuffing, and (if you paste a job description) keyword match rate |
| Readability & Length | 15% | Word count and Flesch Reading Ease score |
| Formatting Consistency | 10% | Consistent date formats, font-size variety |

Each category returns a 0–100 score plus specific, actionable findings
(✅ good / ⚠️ warning / ❌ critical). The overall score is a weighted average,
mapped to a letter grade (A–F).

## Project structure

```
resume_intelligence/
├── core/
│   ├── data.py        # curated word lists, section-heading synonyms, regex patterns
│   ├── extractor.py   # reads text + structural signals from .pdf / .docx
│   ├── nlp_engine.py  # spaCy (POS/dependency/NER) + Sentence-BERT semantic matching
│   ├── analyzer.py    # the 7 check functions, combining NLP + lexicon rules
│   └── scorer.py      # combines checks into a weighted final report
├── cli.py              # command-line interface
├── app.py              # Streamlit web app
├── requirements.txt
└── README.md
```

## Setup

```bash
pip install -r requirements.txt
```

## Usage

### Command line

```bash
python cli.py resume.pdf
python cli.py resume.docx --jd job_description.txt
python cli.py resume.pdf --jd job_description.txt --json report.json
```

Options:
- `--jd <file>` — path to a plain-text job description; enables a keyword-match score against it
- `--json <file>` — also write the full structured report as JSON

### Streamlit web app

```bash
streamlit run app.py
```

Then open the local URL Streamlit prints (usually `http://localhost:8501`),
upload a resume in the sidebar, optionally paste a job description, and click
**Analyze Resume**.

## NLP techniques used

This is a genuine NLP project — not just regex. The pipeline layers three levels of NLP, each doing what it's actually good at:

| Technique | Library | Used for |
|---|---|---|
| **POS tagging** | spaCy | Detecting whether a bullet point opens with a real verb (imperative "Led", "Built") vs. a noun phrase or weak opener |
| **Dependency parsing** | spaCy | Detecting passive-voice constructions (`nsubjpass`/`auxpass` in the parse tree) |
| **Named Entity Recognition (NER)** | spaCy | Detecting quantifiable achievements (`PERCENT`, `MONEY`, `CARDINAL`, `QUANTITY` entities) |
| **Sentence segmentation** | spaCy | Splitting resume/job-description text into sentences for analysis |
| **TF-IDF vectorization + cosine similarity** | scikit-learn | Resume-to-job-description keyword relevance scoring |
| **Sentence embeddings (Sentence-BERT)** | sentence-transformers *(optional)* | **Semantic** resume-to-job-description similarity — matches meaning, not just shared words (e.g. "led a team" ↔ "supervised staff") |
| **Lexicon/rule-based matching** | Regex + curated word lists | Contact info extraction, section-heading detection, buzzword/cliché detection, date-format consistency |

**Setup:**
```bash
pip install -r requirements.txt
python -m spacy download en_core_web_sm
```

**Optional (recommended) — deeper semantic matching:**
```bash
pip install sentence-transformers
```
This downloads a small (~90MB) Sentence-BERT model (`all-MiniLM-L6-v2`) the first time it runs. If you skip this, the app automatically falls back to TF-IDF similarity for job-description matching — the rest of the app (POS tagging, NER, dependency parsing) is unaffected either way, since those only need spaCy.

**Graceful degradation:** if spaCy or its model isn't installed, `check_content_quality` automatically falls back to a lighter word-list/regex method rather than crashing, and clearly labels the report as using the fallback so you know to install spaCy for full accuracy.

## Extending it

- Add more entries to `core/data.py` (action verbs, buzzwords, section
  synonyms, generic keywords) to broaden coverage for specific industries.
- Add new checks by writing a `check_xxx()` function in `core/analyzer.py`
  returning `{"score": ..., "findings": [...]}`, then register it (with a
  weight) in `core/scorer.py`.
- Swap `en_core_web_sm` for `en_core_web_trf` (transformer-based spaCy
  pipeline) in `core/nlp_engine.py` for higher-accuracy POS tagging/NER at
  the cost of speed.
- Swap `all-MiniLM-L6-v2` for a larger Sentence-BERT model (e.g.
  `all-mpnet-base-v2`) in `nlp_engine.get_embedder()` for higher-quality
  semantic matching at the cost of speed/memory.

## Limitations

- Section and heading detection relies on common English heading phrasing;
  highly unconventional resume formats may be under-detected.
- NER-based metric detection and dependency-based passive-voice detection
  are strong but not perfect — spaCy's statistical models can miss edge
  cases, especially with unusual formatting or sentence fragments (common
  in resume bullets, which aren't full grammatical sentences).
- Semantic similarity (Sentence-BERT) captures meaning well but isn't
  infallible — it can occasionally rate loosely related sentences as
  similar if they share domain vocabulary.
- `en_core_web_sm` is spaCy's smallest English model, chosen for a fast,
  lightweight setup; swap in a larger model (see above) for higher accuracy.
