"""
Real NLP engine: spaCy-based POS tagging, dependency parsing, and Named
Entity Recognition. This replaces the earlier pure-regex/word-list
heuristics with actual linguistic analysis.

Requires:
    pip install spacy
    python -m spacy download en_core_web_sm
"""

import spacy

_NLP = None


def get_nlp():
    """Lazily load the spaCy pipeline (loaded once, reused everywhere)."""
    global _NLP
    if _NLP is None:
        try:
            _NLP = spacy.load("en_core_web_sm")
        except OSError as e:
            raise RuntimeError(
                "spaCy language model 'en_core_web_sm' is not installed.\n"
                "Run this once in your terminal:\n"
                "    python -m spacy download en_core_web_sm"
            ) from e
    return _NLP


_EMBEDDER = None


def get_embedder():
    """
    Lazily loads a Sentence-BERT model (all-MiniLM-L6-v2) for semantic
    sentence embeddings. This is a separate, heavier dependency
    (sentence-transformers + torch) from spaCy, so it's only imported
    here — if it's not installed, callers should catch ImportError and
    fall back to the lighter TF-IDF similarity method.
    """
    global _EMBEDDER
    if _EMBEDDER is None:
        from sentence_transformers import SentenceTransformer
        _EMBEDDER = SentenceTransformer("all-MiniLM-L6-v2")
    return _EMBEDDER


def semantic_match(resume_text: str, job_description: str) -> dict:
    """
    Sentence-level SEMANTIC similarity (not just word overlap) between a
    resume and a job description, using Sentence-BERT embeddings.

    Both texts are split into sentences (via spaCy), each sentence is
    embedded, and for every job-description sentence we find its best
    semantic match anywhere in the resume via cosine similarity. This
    means "Led a cross-functional team" will score as a strong match for
    a JD line like "Experience managing collaborative projects" even
    though they share almost no words — something TF-IDF/keyword overlap
    cannot do.

    Returns:
        {
            "overall_pct": float 0-100,   # mean of each JD sentence's best match
            "weak_jd_sentences": [str, ...]  # JD requirements with no strong match
        }
    """
    from sentence_transformers import util

    nlp = get_nlp()
    embedder = get_embedder()

    resume_sents = [s.text.strip() for s in nlp(resume_text).sents if len(s.text.split()) >= 4]
    jd_sents = [s.text.strip() for s in nlp(job_description).sents if len(s.text.split()) >= 4]

    if not resume_sents or not jd_sents:
        return {"overall_pct": 0.0, "weak_jd_sentences": []}

    resume_emb = embedder.encode(resume_sents, convert_to_tensor=True)
    jd_emb = embedder.encode(jd_sents, convert_to_tensor=True)

    sim_matrix = util.cos_sim(jd_emb, resume_emb)  # shape: [n_jd, n_resume]
    best_per_jd = sim_matrix.max(dim=1).values

    overall_pct = round(max(0.0, min(100.0, float(best_per_jd.mean()) * 100)), 1)
    weak_jd_sentences = [
        jd_sents[i] for i in range(len(jd_sents)) if float(best_per_jd[i]) < 0.35
    ][:5]

    return {"overall_pct": overall_pct, "weak_jd_sentences": weak_jd_sentences}


# Entity labels that indicate a quantifiable achievement (numbers, %, $, etc.)
METRIC_ENTITY_LABELS = {"PERCENT", "MONEY", "CARDINAL", "QUANTITY", "ORDINAL"}

# Passive-voice dependency tags: a passive nominal subject or passive
# auxiliary anywhere in the sentence signals passive voice.
PASSIVE_DEPS = {"nsubjpass", "auxpass"}


def analyze_bullets(bullets: list[str]) -> list[dict]:
    """
    Run each bullet point through spaCy's full pipeline (tokenizer,
    tagger, parser, NER) and return linguistic features for each:

        - starts_with_action_verb: True if the first token is tagged
          as a base-form verb (VB) — i.e. an imperative like "Led",
          "Built", "Managed" rather than a noun phrase.
        - is_passive: True if the dependency parse contains a passive
          nominal subject or passive auxiliary (e.g. "was responsible").
        - has_metric_entity: True if NER found a PERCENT / MONEY /
          CARDINAL / QUANTITY entity in the sentence.
        - verb_lemma: the lemma of the first verb token, if any
          (useful for matching against an action-verb lexicon without
          worrying about tense).
    """
    nlp = get_nlp()
    results = []
    for doc in nlp.pipe(bullets):
        tokens = [t for t in doc if not t.is_space and not t.is_punct]
        first = tokens[0] if tokens else None

        starts_with_verb = bool(
            first is not None
            and first.pos_ == "VERB"
            and first.tag_ in ("VB", "VBD", "VBP", "VBZ")
        )
        is_passive = any(t.dep_ in PASSIVE_DEPS for t in doc)
        has_metric_entity = any(ent.label_ in METRIC_ENTITY_LABELS for ent in doc.ents)
        verb_lemma = first.lemma_.lower() if (first is not None and first.pos_ == "VERB") else None

        results.append({
            "text": doc.text,
            "starts_with_action_verb": starts_with_verb,
            "is_passive": is_passive,
            "has_metric_entity": has_metric_entity,
            "verb_lemma": verb_lemma,
            "entities": [(ent.text, ent.label_) for ent in doc.ents],
        })
    return results


def extract_skill_like_tokens(text: str) -> set[str]:
    """
    Lemmatized, stopword-filtered, noun/proper-noun tokens — used as the
    'vocabulary' for keyword comparisons instead of raw regex word
    splitting. Multi-word technical terms (e.g. "machine learning") are
    partially captured via noun chunks.
    """
    nlp = get_nlp()
    doc = nlp(text)
    tokens = set()

    for tok in doc:
        if tok.is_stop or tok.is_punct or tok.is_space:
            continue
        if tok.pos_ in ("NOUN", "PROPN") and len(tok.lemma_) > 2:
            tokens.add(tok.lemma_.lower())

    for chunk in doc.noun_chunks:
        cleaned = chunk.lemma_.lower().strip()
        if 1 < len(cleaned.split()) <= 3:
            tokens.add(cleaned)

    return tokens
