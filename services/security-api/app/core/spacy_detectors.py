"""
Optional spaCy PhraseMatcher for LEGAL_HR: plurals and phrasing variants that are
tedious to cover exhaustively with regex alone. Complements DETECTOR_PATTERNS in
detectors.py — same hit_type and policy weights apply.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from spacy.language import Language
    from spacy.matcher import PhraseMatcher

logger = logging.getLogger(__name__)

SPACY_LEGAL_HR_PHRASES: tuple[str, ...] = (
    "arrêts maladie",
    "arrêts de travail",
    "médecins du travail",
    "médecines du travail",
    "congés maternité",
    "congés paternité",
    "dossiers médicaux",
    "données de santé",
    "donnée de santé",
    "visites médicales",
    "indemnités journalières",
    "invalidités professionnelles",
    "actes de naissance",
    "pensions alimentaires",
    "autorités parentales",
    "sick leaves",
    "parental leaves",
    "medical records",
    "occupational health physician",
    "workers compensation",
    "family medical leave",
    "disability accommodations",
)

# Pipeline components the app never reads (only tokens + entities are used).
# Excluding them divides the model's memory by ~2.6 (229 MB -> 87 MB for
# fr_core_news_sm), which keeps the API inside a 512 MB instance.
_UNUSED_COMPONENTS = ("morphologizer", "parser", "attribute_ruler", "lemmatizer")

_nlp: Language | None = None
_matcher: PhraseMatcher | None = None
_load_error: str | None = None


def get_nlp() -> Language | None:
    """
    The single shared spaCy pipeline (tokenizer + NER), loaded once per process.

    Every spaCy consumer must go through here: loading the model twice doubled
    memory and got the production instance OOM-killed.
    """
    global _nlp, _load_error
    if not settings.spacy_enabled or _load_error is not None:
        return None
    if _nlp is not None:
        return _nlp
    try:
        import spacy

        _nlp = spacy.load(settings.spacy_model, exclude=list(_UNUSED_COMPONENTS))
        return _nlp
    except Exception as e:
        _load_error = str(e)
        logger.warning(
            "spaCy disabled (%s). Model %s is a pyproject dependency: run uv sync.",
            e,
            settings.spacy_model,
        )
        return None


def _ensure_matcher() -> tuple[Language | None, PhraseMatcher | None]:
    global _matcher
    nlp = get_nlp()
    if nlp is None:
        return None, None
    if _matcher is not None:
        return nlp, _matcher
    from spacy.matcher import PhraseMatcher as PM

    matcher = PM(nlp.vocab, attr="LOWER")
    # make_doc = tokenizer only: phrase patterns need no model inference.
    matcher.add("LEGAL_HR", [nlp.make_doc(p) for p in SPACY_LEGAL_HR_PHRASES])
    _matcher = matcher
    return nlp, _matcher


def is_spacy_legal_hr_ready() -> bool:
    _, matcher = _ensure_matcher()
    return matcher is not None


def collect_spacy_legal_hr_spans(
    text: str,
    existing_legal_spans: list[tuple[int, int]],
) -> list[tuple[str, int, int]]:
    nlp, matcher = _ensure_matcher()
    if nlp is None or matcher is None or not text.strip():
        return []

    # Matching on LOWER only needs tokens: skip NER inference here.
    doc = nlp.make_doc(text)
    used: list[tuple[int, int]] = list(existing_legal_spans)

    def overlaps_any(start: int, end: int) -> bool:
        for s, e in used:
            if not (end <= s or e <= start):
                return True
        return False

    out: list[tuple[str, int, int]] = []
    for _match_id, start_tok, end_tok in matcher(doc):
        span = doc[start_tok:end_tok]
        s_char, e_char = span.start_char, span.end_char
        if overlaps_any(s_char, e_char):
            continue
        raw = span.text.strip()
        if len(raw) < 3:
            continue
        out.append((raw, s_char, e_char))
        used.append((s_char, e_char))

    return out
