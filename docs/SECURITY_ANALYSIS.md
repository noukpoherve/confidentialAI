# Analyse de sécurité — STRIDE

> **Référentiel** : STRIDE + OWASP LLM Top 10 v2025
> **Périmètre** : confidential-Agent V2 — extension Chrome MV3, API FastAPI + LangGraph, MongoDB
> **Mis à jour** : 2026-12-08
> Les mitigations non implémentées sont suivies dans [TODO.md](TODO.md).

## 1. Flux et surfaces d'attaque

```
[Utilisateur] ──► [Extension Chrome MV3] ──HTTPS/JWT──► [FastAPI + LangGraph] ──► [MongoDB]
                                                              │
                                                              ├──HTTPS/API Key──► [Fournisseur LLM (Groq / OpenAI)]
                                                              └──HTTPS/Bot Token─► [Telegram Bot]
```

## 2. Menaces et mitigations en place

| Menace | Vecteur principal | Mitigations implémentées | Code |
|--------|-------------------|--------------------------|------|
| **S** — Spoofing | Usurpation de l'API (MITM) ou jeton JWT forgé | HTTPS uniquement ; JWT HS256 vérifié à chaque requête, expiration 120 min (`AUTH_ACCESS_TOKEN_MINUTES`) ; aucun secret JWT par défaut : l'API refuse de démarrer hors dev sans `AUTH_SECRET_KEY` de 32+ caractères | `app/core/auth.py:decode_access_token()`, `app/main.py:_startup_checks()` |
| **T** — Tampering | Altération des requêtes ou réponses en transit | Intégrité TLS ; validation Pydantic stricte (HTTP 422 sur payload invalide) | `app/schemas/analyze.py` |
| **R** — Repudiation | Incidents non persistés si MongoDB est indisponible | `graph_trace` (chemin des agents) joint à chaque décision ; repli en mémoire des incidents | `app/core/incident_store.py`, `app/agents/orchestrator.py` |
| **I** — Information Disclosure | PII dans les réponses, les logs ou les appels au LLM | Aperçus de détection tronqués ; le LLM reçoit le prompt **anonymisé**, jamais le prompt brut ; clés et en-têtes filtrés avant envoi à GlitchTip | `app/core/policy_engine.py:_build_detections()`, `app/agents/orchestrator.py:_prompt_llm_classifier_node()`, `app/core/error_tracking.py` |
| **D** — Denial of Service | Flood de requêtes, prompts très longs, panne du fournisseur LLM | Rate limiting (60 req/min `/analyze`, 20 req/min `/analyze-image`) ; prompts limités à 20 000 caractères ; timeout LLM 2,5 s ; fail-open (une panne LLM laisse la décision regex) | `app/core/rate_limiter.py`, `app/core/config.py`, `app/agents/toxicity_analyzer.py` |
| **E** — Elevation of Privilege | Prompt injection contre les agents LLM ; vol de jeton | Détecteur `PROMPT_INJECTION` (poids 70 → BLOCK) ; LLM alimenté par le prompt anonymisé ; jetons à durée de vie courte | `app/core/detectors.py`, `app/core/policy_engine.py` |

**Hors périmètre** : les fuites côté plateformes IA (stockage, indexation) ne sont pas adressables par un DLP client.

## 3. Matrice de risque

| Menace | Impact | Probabilité | Risque résiduel |
|--------|--------|-------------|-----------------|
| S — Spoofing | Critique | Moyenne | **Faible** |
| T — Tampering | Élevé | Faible | **Faible** |
| R — Repudiation | Moyen | Moyenne | **Moyen** |
| I — Information Disclosure | Critique | Faible | **Faible** |
| D — Denial of Service | Élevé | Faible à moyenne | **Faible** |
| E — Prompt injection | Critique | Moyenne | **Moyen** |

## 4. Tests de sécurité associés

| Test | Fichier | Menace |
|------|---------|--------|
| `test_block_prompt_injection_in_response`, `test_block_disregard_injection_variant` | `test_policy_engine.py` | E |
| `test_confidential_agent_uniquely_catches_injection` | `test_dlp_comparison.py` | E |
| `test_api_key_in_prompt_is_always_blocked` | `test_regression_guards.py` | I |
| `test_production_refuses_to_start_without_secret`, `test_missing_or_placeholder_secret_is_replaced_by_random` | `test_prod_reliability.py` | S |
| `test_latency_s1_allow` à `s6` | `test_latency_benchmark.py` | D |
| `test_false_positive_rate_below_threshold` | `test_false_positive_benchmark.py` | D (sur-blocage) |
