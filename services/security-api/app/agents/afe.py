from __future__ import annotations

import logging
import re
from functools import lru_cache

from app.core.config import settings
from app.core.detectors import (
    DetectorHit,
    build_redactions,
    build_url_protection_patterns,
    detect_sensitive_content,
)
from app.core.policy_engine import (
    PolicyDecision,
    _build_detections,
    _decide_action,
    _score_hits,
    analyze_prompt,
)
from app.core.spacy_detectors import get_nlp
from app.core.user_store import get_user_store

logger = logging.getLogger(__name__)


def _dev_debug_enabled() -> bool:
    return settings.app_env in {"dev", "development", "local"}


def _debug_person_filter(reason: str, text: str, label: str | None = None) -> None:
    if not _dev_debug_enabled():
        return
    if label:
        logger.debug(
            "[spaCy PERSON filter] %s | label=%s | text=%r", reason, label, text
        )
    else:
        logger.debug("[spaCy PERSON filter] %s | text=%r", reason, text)


ENGLISH_VERBS = frozenset(
    {
        "generate",
        "create",
        "update",
        "delete",
        "get",
        "post",
        "put",
        "send",
        "receive",
        "process",
        "analyze",
        "check",
        "validate",
        "run",
        "execute",
        "show",
        "display",
        "find",
        "search",
        "list",
        "add",
        "remove",
        "set",
        "reset",
        "load",
        "save",
        "import",
        "export",
        "fetch",
        "build",
        "deploy",
    }
)

FRENCH_VERBS = frozenset(
    {
        "générer",
        "créer",
        "mettre",
        "supprimer",
        "obtenir",
        "envoyer",
        "recevoir",
        "traiter",
        "analyser",
        "vérifier",
        "valider",
        "exécuter",
        "afficher",
        "trouver",
        "chercher",
        "ajouter",
        "retirer",
        "définir",
        "charger",
        "sauvegarder",
    }
)

# Tokens commonly found in insults/profanity that must never be interpreted as person names.
PROFANITY_TOKENS = frozenset(
    {
        "fuck",
        "fucking",
        "shit",
        "bitch",
        "asshole",
        "bastard",
        "foutre",
        "merde",
        "con",
        "connard",
        "salope",
        "pute",
    }
)


def _nlp_for_ner():
    """Shared spaCy pipeline (one model in memory for the whole process)."""
    return get_nlp()


def _map_spacy_label(label: str) -> str:
    u = label.upper()
    if u in ("PER", "PERSON"):
        return "PERSONNE"
    if u in ("LOC", "GPE"):
        return "LIEU"
    if u == "ORG":
        return "ORGANISATION"
    if u == "DATE":
        return "DATE"
    if u == "TIME":
        return "HORAIRE"
    if u == "MONEY":
        return "INFORMATION_FINANCIÈRE"
    if u == "MISC":
        return "INFORMATION_PERSONNELLE"
    return "INFORMATION_PERSONNELLE"


def _entity_overlaps_regex(ent_text: str, originals: set[str]) -> bool:
    """True if this span is already covered by a regex redaction (exact or substring)."""
    t = ent_text.strip()
    if not t:
        return True
    if t in originals:
        return True
    for o in originals:
        if len(o) >= len(t) and t in o:
            return True
    return False


def _reject_per_person_entity(ent, prompt: str) -> bool:
    """True → skip this PER / PERSON entity (false positive heuristics)."""
    text = ent.text.strip()
    tl = text.lower()
    words = [w for w in re.split(r"\s+", text) if w]
    if tl in ENGLISH_VERBS | FRENCH_VERBS:
        _debug_person_filter(
            "reject: verb-like token", text, getattr(ent, "label_", None)
        )
        return True
    if any(w.lower() in PROFANITY_TOKENS for w in words):
        _debug_person_filter(
            "reject: profanity token", text, getattr(ent, "label_", None)
        )
        return True
    # PERSON entities are expected to contain at least one capitalized token.
    # Lowercase chunks such as "fuck you" should be rejected as false positives.
    if not any((w[:1].isupper() and any(c.isalpha() for c in w)) for w in words):
        _debug_person_filter(
            "reject: no capitalized token", text, getattr(ent, "label_", None)
        )
        return True
    if len(text.split()) < 2:
        if ent.start == 0:
            _debug_person_filter(
                "reject: single token at sentence start",
                text,
                getattr(ent, "label_", None),
            )
            return True
        if ent.start_char >= 2 and prompt[ent.start_char - 2] in ".!?\n":
            _debug_person_filter(
                "reject: single token after punctuation",
                text,
                getattr(ent, "label_", None),
            )
            return True
    if text.isupper():
        _debug_person_filter(
            "reject: all uppercase", text, getattr(ent, "label_", None)
        )
        return True
    if "_" in text or "-" in text:
        _debug_person_filter(
            "reject: contains underscore/hyphen", text, getattr(ent, "label_", None)
        )
        return True
    _debug_person_filter("accept", text, getattr(ent, "label_", None))
    return False


def spacy_detect(doc, prompt: str):
    """
    Yield named entities from a spaCy doc, applying PER/PERSON filters and a minimum length.
    """
    for ent in doc.ents:
        text = ent.text.strip()
        if len(text) < 4:
            continue
        if ent.label_ in ("PER", "PERSON"):
            if _reject_per_person_entity(ent, prompt):
                continue
        yield ent


_PERSON_LABELS = frozenset({"PER", "PERSON"})


# Lowercase particles allowed inside a full name (Jean de La Fontaine, Van der Berg).
_NAME_PARTICLES = frozenset(
    {
        "de",
        "du",
        "des",
        "la",
        "le",
        "d'",
        "van",
        "von",
        "der",
        "den",
        "da",
        "di",
        "del",
        "bin",
        "ben",
        "al",
        "el",
    }
)
_NON_NAME_CHARS = re.compile(r"[\d()\[\]{}=;:<>/\\@#$%*+|\"]")


def _looks_like_full_name(text: str) -> bool:
    """
    2+ capitalised words, optional particles, no digits or code symbols.

    The French model applied to English or code yields spans like "Help me write"
    or "price DECIMAL(10,2": these are not names.
    """
    words = text.split()
    if len(words) < 2 or _NON_NAME_CHARS.search(text):
        return False
    capitalised = 0
    for w in words:
        core = w.strip("'’.,")
        if not core:
            return False
        if core.lower() in _NAME_PARTICLES:
            continue
        if core.lower().startswith(("d'", "d’")):
            core = core[2:]  # d'Arc, d'Alembert
        if not core[:1].isupper():
            return False
        capitalised += 1
    return capitalised >= 2


def _is_identified_person(ent) -> bool:
    """A full name: a lone first name or capitalised word is not identifying."""
    return ent.label_ in _PERSON_LABELS and _looks_like_full_name(ent.text.strip())


def select_sensitive_entities(ents: list) -> list:
    """
    Keep only entities that are sensitive in context.

    Places, organisations and MISC entities are public knowledge on their own
    ("capitale de la France", "iPhone", "Révolution française"): fr_core_news_sm
    tags them in nearly every prompt. They become quasi-identifiers only next to
    an identified person ("Jean Dupont habite à Lyon"), so they are reported only
    when such a person is present.
    """
    if not any(_is_identified_person(e) for e in ents):
        return []
    return [
        e
        for e in ents
        if _is_identified_person(e)
        or (e.label_ not in _PERSON_LABELS and not _is_sentence_initial_word(e))
    ]


def _is_sentence_initial_word(ent) -> bool:
    """Single word opening a sentence: usually a capitalised verb ("Parle-moi", "Résume")."""
    if len(ent.text.split()) > 1:
        return False
    if ent.start_char == 0:
        return True
    before = ent.doc.text[: ent.start_char].rstrip()
    return not before or before[-1] in ".!?\n:"


def _apply_spacy_ner(decision: PolicyDecision, prompt: str) -> PolicyDecision:
    try:
        nlp = _nlp_for_ner()
        if nlp is None:
            return decision
        doc = nlp(prompt)
    except Exception:
        return decision

    already_covered: set[str] = {
        str(r.get("original", "")) for r in decision.redactions if r.get("original")
    }
    seen_span: set[tuple[int, int]] = set()
    added = 0

    for ent in select_sensitive_entities(list(spacy_detect(doc, prompt))):
        key = (ent.start_char, ent.end_char)
        if key in seen_span:
            continue
        seen_span.add(key)

        text = ent.text.strip()
        if _entity_overlaps_regex(text, already_covered):
            continue

        semantic = _map_spacy_label(ent.label_)
        preview = (text[:21] + "...") if len(text) > 24 else text
        decision.detections.append(
            {
                "type": semantic,
                "valuePreview": preview,
                "confidence": 0.75,
            }
        )
        decision.redactions.append(
            {
                "original": text,
                "replacement": f"[{semantic}]",
                "reason": f"spaCy NER ({ent.label_}): {semantic}",
            }
        )
        already_covered.add(text)
        added += 1

    if added > 0 and decision.action == "ALLOW":
        decision.action = "WARN"
        if decision.risk_score < 40:
            decision.risk_score = 40
        decision.reasons.append("Named entities detected (spaCy NER).")

    return decision


# ── GLiNER: transformer-based zero-shot NER (optional, fully local) ───────────
# More accurate than spaCy for person names, addresses, and custom PII types.
# Install: pip install gliner
# Model:   urchade/gliner_multi-v2.1  (multilingual, ~300 MB, runs on CPU)
# Enable:  GLINER_ENABLED=true in your .env

# Entity labels sent to GLiNER — use natural-language strings (zero-shot protocol).
_GLINER_LABELS: list[str] = [
    "person name",
    "location",
    "organization",
    "phone number",
    "email address",
    "date of birth",
    "credit card number",
    "social security number",
    "passport number",
    "national identity number",
    "bank account number",
    "postal address",
    "ip address",
    "salary or financial figure",
    "medical record or diagnosis",
]

_GLINER_LABEL_TO_SEMANTIC: dict[str, str] = {
    "person name": "PERSONNE",
    "location": "LIEU",
    "organization": "ORGANISATION",
    "phone number": "PHONE",
    "email address": "EMAIL",
    "date of birth": "DATE_OF_BIRTH",
    "credit card number": "CREDIT_CARD",
    "social security number": "SSN",
    "passport number": "PASSPORT",
    "national identity number": "NATIONAL_ID",
    "bank account number": "BANK_ACCOUNT",
    "postal address": "ADDRESS",
    "ip address": "IP_ADDRESS",
    "salary or financial figure": "FINANCIAL_DATA",
    "medical record or diagnosis": "MEDICAL_DATA",
}

_GLINER_THRESHOLD = 0.45  # Below this score → skip (reduces false positives)
_GLINER_MAX_CHARS = 4000  # Truncate to keep inference fast


@lru_cache(maxsize=1)
def _load_gliner_model():
    """Load and cache the GLiNER model. Returns None if not installed/available."""
    try:
        from gliner import GLiNER  # type: ignore[import]

        model = GLiNER.from_pretrained(settings.gliner_model)
        logger.info("GLiNER model loaded: %s", settings.gliner_model)
        return model
    except ImportError:
        logger.warning(
            "GLiNER not installed — stronger local NER disabled. "
            "Install: pip install gliner"
        )
        return None
    except Exception as exc:
        logger.warning(
            "GLiNER model load failed (%s) — falling back to spaCy only.", exc
        )
        return None


def _apply_gliner_ner(decision: PolicyDecision, prompt: str) -> PolicyDecision:
    """
    Optional GLiNER NER pass — runs after spaCy, catches entities spaCy missed.

    GLiNER is a DeBERTa-based zero-shot NER model that understands natural-language
    entity descriptions (e.g. "credit card number", "date of birth"). It runs fully
    locally with no external API calls and is significantly more accurate than spaCy
    for PII types outside the standard NER taxonomy (PERSON/ORG/LOC/DATE).

    Fail-open: any error returns the decision unchanged.
    """
    if not settings.gliner_enabled:
        return decision

    model = _load_gliner_model()
    if model is None:
        return decision

    try:
        truncated = prompt[:_GLINER_MAX_CHARS]
        entities = model.predict_entities(
            truncated, _GLINER_LABELS, threshold=_GLINER_THRESHOLD
        )
    except Exception as exc:
        logger.debug("GLiNER inference failed: %s", exc)
        return decision

    already_covered: set[str] = {
        str(r.get("original", "")) for r in decision.redactions if r.get("original")
    }
    added = 0

    for ent in entities:
        text = str(ent.get("text", "")).strip()
        label = str(ent.get("label", "")).lower()
        score = float(ent.get("score", 0.0))

        if not text or len(text) < 3:
            continue
        if _entity_overlaps_regex(text, already_covered):
            continue

        semantic = _GLINER_LABEL_TO_SEMANTIC.get(label, "INFORMATION_PERSONNELLE")
        preview = (text[:21] + "...") if len(text) > 24 else text

        decision.detections.append(
            {
                "type": semantic,
                "valuePreview": preview,
                "confidence": round(score, 3),
            }
        )
        decision.redactions.append(
            {
                "original": text,
                "replacement": f"[{semantic}]",
                "reason": f"GLiNER NER ({label}): {semantic}",
            }
        )
        already_covered.add(text)
        added += 1

    if added > 0 and decision.action == "ALLOW":
        decision.action = "WARN"
        if decision.risk_score < 40:
            decision.risk_score = 40
        decision.reasons.append("Named entities detected (GLiNER NER).")

    return decision


def run_afe(
    prompt: str, user_consent: bool | None, user_id: str | None = None
) -> PolicyDecision:
    """
    AFE (Input Filtering Agent) for prompt-level risk analysis.

    Pipeline:
    1. Deterministic regex detection (detectors.py).
    2. User-configured protected URL matching (optional, requires user_id).
    3. spaCy NER — local multilingual model for PERSON/LOC/ORG/DATE entities.
    4. GLiNER NER — optional transformer-based zero-shot NER for finer PII
       (credit cards, SSN, dates of birth, addresses, etc.) — see GLINER_ENABLED.

    All NER layers are fail-open: a missing model or inference error returns the
    decision from the previous layer unchanged.
    """
    decision = analyze_prompt(prompt=prompt, user_consent=user_consent)

    url_hits: list[DetectorHit] = []
    if user_id:
        try:
            user_settings = get_user_store().get_user_settings(user_id)
            protected_urls = list(user_settings.get("protected_urls") or [])
            for label, compiled in build_url_protection_patterns(protected_urls):
                for m in compiled.finditer(prompt):
                    url_hits.append(
                        DetectorHit(
                            hit_type=label,
                            raw_value=m.group(0),
                            confidence=0.9,
                            span_start=m.start(),
                            span_end=m.end(),
                        )
                    )
        except Exception:
            logger.exception("Protected URL scan failed")

    if url_hits:
        base_hits = detect_sensitive_content(prompt)
        all_hits = base_hits + url_hits
        hit_types_list = [h.hit_type for h in all_hits]
        risk_score = _score_hits(hit_types_list)
        action, reasons = _decide_action(risk_score, set(hit_types_list), user_consent)
        redactions = (
            build_redactions(all_hits)
            if action in {"ANONYMIZE", "WARN", "BLOCK"}
            else []
        )
        decision = PolicyDecision(
            action=action,
            risk_score=risk_score,
            reasons=reasons,
            detections=_build_detections(all_hits),
            redactions=redactions,
            created_at=decision.created_at,
            suggestions=decision.suggestions,
        )

    # Layer 3 — spaCy NER (skipped when SPACY_ENABLED=false or the model is missing)
    try:
        decision = _apply_spacy_ner(decision, prompt)
    except Exception:
        pass

    # Layer 4 — GLiNER NER (only when gliner_enabled=true)
    try:
        decision = _apply_gliner_ner(decision, prompt)
    except Exception:
        pass

    return decision
