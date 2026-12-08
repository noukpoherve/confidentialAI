"""
Regression guards for the production reliability fixes:
- no forgeable JWT secret (placeholder / missing key never signs tokens),
- Groq base URL auto-fix (missing /openai prefix answered 404),
- Groq key in OPENAI_API_KEY is not used for OpenAI-only endpoints,
- gpt-oss request tweaks, /health degraded reporting, spaCy model shipped.
"""

import pytest

from app import main
from app.core import config
from app.core.llm_compat import chat_model_extra_params, error_snippet

# ── AUTH_SECRET_KEY ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("value", ["", *sorted(config.KNOWN_PLACEHOLDER_SECRETS)])
def test_missing_or_placeholder_secret_is_replaced_by_random(monkeypatch, value):
    monkeypatch.setenv("AUTH_SECRET_KEY", value)
    secret, ephemeral = config._resolve_auth_secret()
    assert ephemeral is True
    assert secret not in config.KNOWN_PLACEHOLDER_SECRETS
    assert len(secret) >= config.MIN_SECRET_LENGTH
    # Each process gets its own secret: nothing to guess.
    assert config._resolve_auth_secret()[0] != secret


def test_real_secret_is_kept(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET_KEY", "x" * 40)
    assert config._resolve_auth_secret() == ("x" * 40, False)


def test_production_refuses_to_start_without_secret(monkeypatch):
    monkeypatch.setattr(config.settings, "app_env", "production")
    monkeypatch.setattr(config.settings, "auth_secret_ephemeral", True)
    with pytest.raises(RuntimeError, match="AUTH_SECRET_KEY"):
        main._startup_checks()


def test_production_refuses_short_secret(monkeypatch):
    monkeypatch.setattr(config.settings, "app_env", "production")
    monkeypatch.setattr(config.settings, "auth_secret_ephemeral", False)
    monkeypatch.setattr(config.settings, "auth_secret_key", "too-short")
    with pytest.raises(RuntimeError, match="at least"):
        main._startup_checks()


def test_dev_starts_with_ephemeral_secret(monkeypatch):
    monkeypatch.setattr(config.settings, "app_env", "development")
    monkeypatch.setattr(config.settings, "auth_secret_ephemeral", True)
    main._startup_checks()


# ── LLM base URL / keys ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "base",
    ["https://api.groq.com/v1", "https://api.groq.com", "https://api.groq.com/v1/"],
)
def test_groq_base_without_openai_prefix_is_fixed(base):
    assert config._normalize_api_base(base) == "https://api.groq.com/openai/v1"


@pytest.mark.parametrize(
    "base",
    ["https://api.groq.com/openai/v1", "https://api.openai.com/v1"],
)
def test_valid_bases_are_untouched(base):
    assert config._normalize_api_base(base + "/") == base


def test_groq_key_in_openai_key_is_rejected(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "gsk_fake")
    assert config._resolve_openai_key() == ""


def test_openai_key_is_used(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake")
    assert config._resolve_openai_key() == "sk-fake"


def test_gpt_oss_gets_low_reasoning_effort():
    assert chat_model_extra_params("openai/gpt-oss-20b") == {"reasoning_effort": "low"}
    assert chat_model_extra_params("gpt-4.1-mini") == {}


def test_error_snippet_is_truncated_single_line():
    assert error_snippet("a\nb" * 500) == ("a b" * 100)[:300]
    assert error_snippet(None) == ""


# ── /health and spaCy ─────────────────────────────────────────────────────────


def test_health_reports_degraded_features(client, monkeypatch):
    monkeypatch.setattr(config.settings, "openai_api_key", "")
    monkeypatch.setattr(config.settings, "vector_search_enabled", True)
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert "image_moderation" in body["degraded"]
    assert "vector_search" in body["degraded"]
    assert body["openaiKeyConfigured"] is False


def test_spacy_model_is_installed():
    """fr_core_news_sm is a locked dependency: it must load in every environment."""
    import spacy

    nlp = spacy.load(config.settings.spacy_model)
    assert nlp.lang == "fr"


def test_spacy_is_loaded_once_and_lightweight(monkeypatch):
    """Two consumers, one pipeline without unused components (OOM regression)."""
    from app.agents import afe
    from app.core import spacy_detectors

    monkeypatch.setattr(config.settings, "spacy_enabled", True)
    nlp = spacy_detectors.get_nlp()
    assert nlp is not None
    assert afe._nlp_for_ner() is nlp
    assert spacy_detectors._ensure_matcher()[0] is nlp
    assert set(nlp.pipe_names).isdisjoint(spacy_detectors._UNUSED_COMPONENTS)
    assert "ner" in nlp.pipe_names


def test_spacy_disabled_skips_ner(monkeypatch):
    from app.agents import afe

    monkeypatch.setattr(config.settings, "spacy_enabled", False)
    assert afe._nlp_for_ner() is None


# ── spaCy NER false positives ─────────────────────────────────────────────────

_BENIGN_PROMPTS = [
    "Quelle est la capitale de la France ?",
    "Explique-moi la Révolution française.",
    "Comment fonctionne Python et Django ?",
    "Quel temps fait-il à Paris en hiver ?",
    "Résume la guerre de Cent Ans entre la France et l'Angleterre.",
    "Compare l'iPhone et le Samsung Galaxy.",
    "Écris un poème sur la Seine.",
]


@pytest.fixture
def real_spacy(monkeypatch):
    """Force the real NER model on, whatever SPACY_ENABLED says in this environment."""
    from app.core import spacy_detectors

    monkeypatch.setattr(config.settings, "spacy_enabled", True)
    monkeypatch.setattr(spacy_detectors, "_load_error", None)
    assert spacy_detectors.get_nlp() is not None


@pytest.mark.parametrize("prompt", _BENIGN_PROMPTS)
def test_public_entities_alone_are_not_flagged(real_spacy, prompt):
    """Places / brands / events without an identified person are not sensitive."""
    from app.agents.afe import run_afe

    types = {d["type"] for d in run_afe(prompt=prompt, user_consent=False).detections}
    assert not types & {"LIEU", "ORGANISATION", "PERSONNE", "INFORMATION_PERSONNELLE"}


def test_entities_next_to_a_person_are_flagged(real_spacy):
    from app.agents.afe import run_afe

    decision = run_afe(
        prompt="Jean Dupont habite à Lyon et travaille chez Renault.",
        user_consent=False,
    )
    types = {d["type"] for d in decision.detections}
    assert {"PERSONNE", "LIEU", "ORGANISATION"} <= types


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Jean Dupont", True),
        ("Jean de La Fontaine", True),
        ("Marie-Claire Durand", True),
        ("Ludwig van Beethoven", True),
        ("Jeanne d'Arc", True),
        ("Python", False),
        ("Help me write", False),
        ("price DECIMAL(10,2", False),
        ("Jean Dupont' and lived", False),
    ],
)
def test_full_name_shape(text, expected):
    """French NER on English/code yields non-name PER spans: reject them by shape."""
    from app.agents.afe import _looks_like_full_name

    assert _looks_like_full_name(text) is expected
