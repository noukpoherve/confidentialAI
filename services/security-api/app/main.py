import logging
import logging.config
import logging.handlers
import threading
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes_analyze import router as analyze_router
from app.api.routes_auth import router as auth_router
from app.api.routes_site_signals import router as site_signals_router
from app.api.routes_user_settings import router as user_settings_router
from app.core.config import DEV_ENVS, MIN_SECRET_LENGTH, settings
from app.core.rate_limiter import limiter
from app.core.spacy_detectors import is_spacy_legal_hr_ready

# ── Environment flags ─────────────────────────────────────────────────────────
_IS_LOCAL = settings.app_env in {"dev", "development", "local"}
_IS_PROD = settings.app_env == "production"

# ── Logging ───────────────────────────────────────────────────────────────────
# Local : readable console (dev formatter) + rotating file logs/dev.log
# Prod  : JSON console only (GlitchTip captures errors via SDK)


def _build_logging_config() -> dict:
    handlers: dict = {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "dev" if _IS_LOCAL else "json",
        }
    }
    root_handlers = ["console"]

    if _IS_LOCAL:
        Path("logs").mkdir(exist_ok=True)
        handlers["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": "logs/dev.log",
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 3,
            "formatter": "json",
            "encoding": "utf-8",
        }
        root_handlers.append("file")

    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "json": {
                "format": '{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s}',
                "datefmt": "%Y-%m-%dT%H:%M:%SZ",
            },
            "dev": {
                "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                "datefmt": "%H:%M:%S",
            },
        },
        "handlers": handlers,
        "root": {"level": "INFO", "handlers": root_handlers},
        "loggers": {
            "httpx": {"level": "WARNING"},
            "pymongo": {"level": "WARNING"},
            "uvicorn.access": {"level": "WARNING"},
        },
    }


logging.config.dictConfig(_build_logging_config())
logger = logging.getLogger(__name__)

# ── Error tracking (GlitchTip via Sentry SDK) ─────────────────────────────────
# Active ONLY in production. Never in local to avoid noise.
if _IS_PROD and settings.glitchtip_dsn:
    from app.core.error_tracking import init_sentry

    init_sentry(
        dsn=settings.glitchtip_dsn,
        environment=settings.app_env,
        release=settings.app_version,
    )
elif _IS_LOCAL:
    logger.info(
        '"Error tracking DISABLED in local mode — errors logged to logs/dev.log"'
    )
else:
    logger.warning('"GLITCHTIP_DSN not set — error tracking disabled"')

app = FastAPI(title=settings.api_name, version=settings.api_version)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

# ── Rate limiting error handler ───────────────────────────────────────────────
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.include_router(analyze_router)
app.include_router(auth_router)
app.include_router(user_settings_router)
app.include_router(site_signals_router)


def _check_llm_model_available() -> None:
    """
    Ask the provider whether the configured chat model still exists.

    A decommissioned model answers 404 on every request, which silently degrades
    the pipeline to regex-only. Surfacing it at boot makes the cause obvious.
    """
    if not (settings.llm_classifier_enabled and settings.llm_classifier_api_key):
        return
    url = f"{settings.llm_classifier_api_base.rstrip('/')}/models"
    try:
        resp = httpx.get(
            url,
            headers={"Authorization": f"Bearer {settings.llm_classifier_api_key}"},
            timeout=5.0,
        )
    except Exception as exc:
        logger.warning('"LLM model check failed: %s"', exc)
        return
    if not resp.is_success:
        logger.error(
            '"LLM model check HTTP %d on %s — check LLM_CLASSIFIER_API_BASE and key"',
            resp.status_code,
            url,
        )
        return
    available = {m.get("id") for m in resp.json().get("data", [])}
    if settings.llm_classifier_model not in available:
        logger.error(
            '"LLM model %s is not available on %s (retired?). '
            'Set LLM_CLASSIFIER_MODEL to a current model."',
            settings.llm_classifier_model,
            urlparse(url).netloc,
        )
    else:
        logger.info('"LLM model %s available"', settings.llm_classifier_model)


def _degraded_features() -> list[str]:
    """Features running in fail-open / disabled mode, for /health and boot logs."""
    degraded: list[str] = []
    if not (settings.llm_classifier_enabled and settings.llm_classifier_api_key):
        degraded.append("llm_classifier")
    if not settings.openai_api_key:
        degraded.append("image_moderation")
        if settings.vector_search_enabled:
            degraded.append("vector_search")
    if settings.spacy_enabled and not is_spacy_legal_hr_ready():
        degraded.append("spacy")
    return degraded


@app.on_event("startup")
def _startup_checks() -> None:
    """Validate critical configuration on boot; block non-dev start with insecure secrets."""
    is_dev = settings.app_env in DEV_ENVS
    if settings.auth_secret_ephemeral:
        if not is_dev:
            logger.critical(
                '"AUTH_SECRET_KEY missing or placeholder — refusing to start. '
                'Set AUTH_SECRET_KEY to a random 32+ character secret."'
            )
            raise RuntimeError("AUTH_SECRET_KEY must be set outside development.")
        logger.warning(
            '"AUTH_SECRET_KEY not set — using a random per-process secret '
            '(tokens are invalidated on restart). Local dev only."'
        )
    elif len(settings.auth_secret_key) < MIN_SECRET_LENGTH and not is_dev:
        raise RuntimeError(
            f"AUTH_SECRET_KEY must be at least {MIN_SECRET_LENGTH} characters."
        )

    if not is_dev:
        if not settings.llm_classifier_api_key:
            logger.warning(
                '"LLM_CLASSIFIER_API_KEY not set — LLM classifier and toxicity disabled."'
            )
        if not settings.openai_api_key:
            logger.warning(
                '"No usable OPENAI_API_KEY — embeddings and image moderation disabled."'
            )
        # Off the boot path: a slow provider must not delay readiness.
        threading.Thread(target=_check_llm_model_available, daemon=True).start()

    logger.info(
        '"API started env=%s llm_enabled=%s llm_model=%s vector_search=%s '
        'spacy=%s degraded=%s"',
        settings.app_env,
        settings.llm_classifier_enabled,
        settings.llm_classifier_model,
        settings.vector_search_enabled,
        settings.spacy_enabled,
        ",".join(_degraded_features()) or "none",
    )


@app.get("/health")
def health() -> dict:
    """
    Liveness + non-secret config so you can see what this process actually uses.
    `degraded` lists features running in fail-open mode; status stays "ok" because
    the regex layer still protects users (the deploy health check must not flap).
    """
    base = settings.llm_classifier_api_base
    host = urlparse(base).netloc or base
    return {
        "status": "ok",
        "env": settings.app_env,
        "llmClassifierEnabled": settings.llm_classifier_enabled,
        "llmKeyConfigured": bool(settings.llm_classifier_api_key),
        "llmApiHost": host,
        "llmModel": settings.llm_classifier_model,
        "openaiKeyConfigured": bool(settings.openai_api_key),
        "spacyReady": settings.spacy_enabled and is_spacy_legal_hr_ready(),
        "degraded": _degraded_features(),
    }
