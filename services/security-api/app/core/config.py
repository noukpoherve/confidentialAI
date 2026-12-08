import logging
import os
import secrets
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel

# Load .env file if present — allows running the server without manually
# exporting environment variables in the shell.
# Shell-level exports always take precedence over .env values.
load_dotenv()

# Resolve the LLM API key before building the settings instance so that
# llm_classifier_enabled can default to True whenever a key is present.
# This avoids the common mistake of setting a key but forgetting the flag.
_llm_api_key: str = os.getenv("LLM_CLASSIFIER_API_KEY", os.getenv("OPENAI_API_KEY", ""))
_llm_enabled_default: str = "true" if _llm_api_key else "false"

_logger = logging.getLogger(__name__)

DEV_ENVS: frozenset[str] = frozenset({"dev", "development", "local", "test"})

# Placeholder secrets shipped in code or docs. They are public, so a token signed
# with any of them can be forged by anyone: they are treated as "not set".
KNOWN_PLACEHOLDER_SECRETS: frozenset[str] = frozenset(
    {
        "change-me-for-production-with-at-least-32-chars",
        "change-me-for-production-with-at-least-32-random-chars",
    }
)
MIN_SECRET_LENGTH = 32

_app_env: str = os.getenv("APP_ENV", os.getenv("ENV", "development")).lower()


def _resolve_auth_secret() -> tuple[str, bool]:
    """
    Return (secret, is_ephemeral).

    There is deliberately no fixed fallback secret: when AUTH_SECRET_KEY is missing
    or a known placeholder, a random per-process secret is generated. Tokens then
    cannot be forged, they simply stop being valid after a restart. Production
    startup refuses this situation explicitly (see app.main._startup_checks).
    """
    raw = os.getenv("AUTH_SECRET_KEY", "").strip()
    if raw and raw not in KNOWN_PLACEHOLDER_SECRETS:
        return raw, False
    return secrets.token_urlsafe(48), True


_auth_secret, _auth_secret_ephemeral = _resolve_auth_secret()


def _normalize_api_base(base: str) -> str:
    """
    Fix common OpenAI-compatible base URL mistakes.

    Groq serves its OpenAI-compatible API under /openai/v1; https://api.groq.com/v1
    answers 404 on every endpoint, which silently disables the LLM layer.
    """
    base = base.strip().rstrip("/")
    parsed = urlparse(base)
    if parsed.netloc == "api.groq.com" and not parsed.path.startswith("/openai"):
        fixed = "https://api.groq.com/openai/v1"
        _logger.warning(
            "LLM_CLASSIFIER_API_BASE=%s is not a valid Groq base URL, using %s",
            base,
            fixed,
        )
        return fixed
    return base


def _is_groq_key(key: str) -> bool:
    return key.startswith("gsk_")


_llm_api_base: str = _normalize_api_base(
    os.getenv("LLM_CLASSIFIER_API_BASE", "https://api.openai.com/v1")
)


def _resolve_openai_key() -> str:
    """
    Key for OpenAI-only endpoints (embeddings, image moderation).

    Groq exposes neither /embeddings nor /moderations, so these features need a
    real OpenAI key. A Groq key (gsk_...) found in OPENAI_API_KEY is rejected
    instead of producing 401/404 on every call.
    """
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key and urlparse(_llm_api_base).netloc == "api.openai.com":
        # Classifier already points at OpenAI: its key works for the other endpoints.
        key = _llm_api_key.strip()
    if _is_groq_key(key):
        _logger.warning(
            "OPENAI_API_KEY holds a Groq key (gsk_...). Embeddings and image "
            "moderation need a real OpenAI key and are disabled."
        )
        return ""
    return key


class Settings(BaseModel):
    """
    API configuration loaded from environment variables.
    Copy .env.example → .env and fill in your values.

    LLM Classifier activation rules:
    - If OPENAI_API_KEY (or LLM_CLASSIFIER_API_KEY) is set, the LLM classifier
      is enabled automatically — no need to also set LLM_CLASSIFIER_ENABLED.
    - Set LLM_CLASSIFIER_ENABLED=false to explicitly disable it even with a key.
    """

    api_name: str = "confidential-agent-security-api"
    api_version: str = "0.1.0"
    app_env: str = _app_env
    max_prompt_chars: int = 20_000
    enable_strict_block_on_secret: bool = True
    mongodb_uri: str = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    mongodb_db_name: str = os.getenv("MONGODB_DB_NAME", "confidential_agent")
    mongodb_incidents_collection: str = os.getenv(
        "MONGODB_INCIDENTS_COLLECTION", "incidents"
    )
    incidents_list_limit: int = int(os.getenv("INCIDENTS_LIST_LIMIT", "100"))
    telegram_alerts_enabled: bool = (
        os.getenv("TELEGRAM_ALERTS_ENABLED", "false").lower() == "true"
    )
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    telegram_alert_actions: list[str] = [
        action.strip().upper()
        for action in os.getenv("TELEGRAM_ALERT_ACTIONS", "BLOCK,WARN").split(",")
        if action.strip()
    ]
    # LLM Classifier — auto-enabled when a key is present.
    llm_classifier_enabled: bool = (
        os.getenv("LLM_CLASSIFIER_ENABLED", _llm_enabled_default).lower() == "true"
    )
    llm_classifier_api_base: str = _llm_api_base
    llm_classifier_model: str = os.getenv("LLM_CLASSIFIER_MODEL", "gpt-4.1-mini")
    llm_classifier_api_key: str = _llm_api_key
    llm_classifier_timeout_seconds: float = float(
        os.getenv("LLM_CLASSIFIER_TIMEOUT_SECONDS", "2.5")
    )
    # Image moderation calls OpenAI /v1/moderations.
    # 15s is aggressive enough to avoid blocking ASGI workers for long; set higher via env if needed.
    # In a future async refactor this should be a background task rather than blocking the request thread.
    image_moderation_timeout_seconds: float = float(
        os.getenv("IMAGE_MODERATION_TIMEOUT_SECONDS", "15")
    )
    auth_secret_key: str = _auth_secret
    # True when no usable AUTH_SECRET_KEY was provided and a random one was generated.
    auth_secret_ephemeral: bool = _auth_secret_ephemeral
    auth_algorithm: str = os.getenv("AUTH_ALGORITHM", "HS256")
    auth_access_token_minutes: int = int(os.getenv("AUTH_ACCESS_TOKEN_MINUTES", "120"))
    users_collection: str = os.getenv("MONGODB_USERS_COLLECTION", "users")
    user_settings_collection: str = os.getenv(
        "MONGODB_USER_SETTINGS_COLLECTION", "user_settings"
    )
    site_signals_collection: str = os.getenv(
        "MONGODB_SITE_SIGNALS_COLLECTION", "site_signals"
    )
    site_signals_list_limit: int = int(os.getenv("SITE_SIGNALS_LIST_LIMIT", "200"))
    # Safe mode: stricter image moderation — catches partial nudity (lingerie,
    # underwear) at lower confidence scores to protect younger audiences.
    safe_mode_enabled: bool = os.getenv("SAFE_MODE_ENABLED", "true").lower() == "true"
    # Minimum raw sexual-content score from the moderation API that triggers a
    # WARN in safe mode.  Default 0.06 (6 %) catches lingerie-level content.
    safe_mode_sexual_threshold: float = float(
        os.getenv("SAFE_MODE_SEXUAL_THRESHOLD", "0.06")
    )
    # Toxicity analyzer: LLM-based detection of vulgar / aggressive language
    # with 3-suggestion rephrasing to promote healthy communication.
    toxicity_analyzer_enabled: bool = (
        os.getenv("TOXICITY_ANALYZER_ENABLED", "true").lower() == "true"
    )
    # Qdrant + embeddings: skip LLM classifier when a prompt is semantically
    # similar to a past BLOCK/WARN incident (fail-open if Qdrant/embeddings fail).
    vector_search_enabled: bool = (
        os.getenv("VECTOR_SEARCH_ENABLED", "false").lower() == "true"
    )
    qdrant_url: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    # Qdrant Cloud (and secured clusters) require an API key; local Docker usually omits it.
    qdrant_api_key: str = os.getenv("QDRANT_API_KEY", "")
    qdrant_grpc_port: int = int(os.getenv("QDRANT_GRPC_PORT", "6334"))
    qdrant_prefer_grpc: bool = (
        os.getenv("QDRANT_PREFER_GRPC", "false").lower() == "true"
    )
    qdrant_collection: str = os.getenv(
        "QDRANT_COLLECTION", "confidential_agent_incidents"
    )
    # OpenAI-only endpoints (embeddings, image moderation). Kept separate from the
    # LLM classifier so the classifier can run on Groq while these stay on OpenAI.
    openai_api_base: str = _normalize_api_base(
        os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
    )
    openai_api_key: str = _resolve_openai_key()
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    embedding_dimensions: int = int(os.getenv("EMBEDDING_DIMENSIONS", "1536"))
    vector_match_min_score: float = float(os.getenv("VECTOR_MATCH_MIN_SCORE", "0.88"))
    vector_source_max_chars: int = int(os.getenv("VECTOR_SOURCE_MAX_CHARS", "4000"))
    spacy_enabled: bool = os.getenv("SPACY_ENABLED", "true").lower() == "true"
    spacy_model: str = os.getenv("SPACY_MODEL", "fr_core_news_sm")
    # GLiNER: optional transformer-based NER layer (more accurate than spaCy, fully local).
    # Install: pip install gliner  +  download model (see docs/ARCHITECTURE.md).
    gliner_enabled: bool = os.getenv("GLINER_ENABLED", "false").lower() == "true"
    gliner_model: str = os.getenv("GLINER_MODEL", "urchade/gliner_multi-v2.1")
    # CORS: comma-separated list of allowed origins for the dashboard / extension.
    # In development the dashboard runs on localhost:3000 by default.
    allowed_origins: list[str] = [
        o.strip()
        for o in os.getenv(
            "ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:3001"
        ).split(",")
        if o.strip()
    ]
    # Rate limits (slowapi format: "N/period", e.g. "60/minute").
    rate_limit_analyze: str = os.getenv("RATE_LIMIT_ANALYZE", "60/minute")
    rate_limit_validate_response: str = os.getenv(
        "RATE_LIMIT_VALIDATE_RESPONSE", "60/minute"
    )
    rate_limit_analyze_image: str = os.getenv("RATE_LIMIT_ANALYZE_IMAGE", "20/minute")
    # ── Error tracking (GlitchTip via Sentry SDK) ─────────────────────────────
    # Active only if APP_ENV=production AND this variable is set.
    # In local/dev: logs go to logs/dev.log, no network sends.
    glitchtip_dsn: str = os.getenv("GLITCHTIP_DSN", "")
    app_version: str = os.getenv("APP_VERSION", "0.1.0")


settings = Settings()
