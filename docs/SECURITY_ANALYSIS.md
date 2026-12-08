# Analyse de Sécurité — STRIDE

> **Référentiel** : STRIDE + OWASP LLM Top 10 v2025  
> **Périmètre** : extension Chrome MV3 + FastAPI + LangGraph + MongoDB  
> **Mis à jour** : 2026-12-08  
> Les mitigations prévues mais non implémentées sont suivies dans [`TODO.md`](../TODO.md#sécurité).

## 1. Modèle de menaces

```
[Utilisateur] ──► [Extension Chrome MV3] ──HTTPS/JWT──► [FastAPI + LangGraph] ──► [MongoDB]
                                                              │
                                                              ├──HTTPS/API Key──► [API LLM]
                                                              └──HTTPS/Bot Token─► [Telegram Bot]
```

## 2. Menaces et mitigations

| STRIDE | Menace | Mitigations en place | Risque résiduel |
|--------|--------|----------------------|-----------------|
| **S** — Spoofing | Un attaquant en position MITM usurpe l'API et renvoie un faux `ALLOW` à l'extension. | TLS obligatoire ; JWT HS256 vérifié à chaque requête (`app/core/auth.py:verify_token()`). | **Faible** |
| **T** — Tampering | Altération du corps JSON de la requête ou de la décision en transit. | TLS ; validation Pydantic stricte (`app/schemas/analyze.py`, HTTP 422). | **Faible** |
| **R** — Repudiation | Si MongoDB est indisponible, les incidents restent en mémoire et sont perdus au redémarrage. | `graphTrace` stocké avec chaque décision ; fallback in-memory (`app/core/incident_store.py`). | **Moyen** |
| **I** — Information disclosure | Fragments PII dans la réponse `/v1/analyze` ; prompts dans les logs ; PII non détecté envoyé au LLM. | Fragments tronqués à 24 caractères (`policy_engine.py:_build_detections()`) ; le classifieur LLM reçoit le prompt anonymisé (`orchestrator.py:_prompt_llm_classifier_node()`). | **Faible** |
| **D** — Denial of service | Flood de `/v1/analyze`, prompts très longs, indisponibilité du fournisseur LLM. | Rate limiting 60 req/min `/analyze`, 20 req/min `/analyze-image` (`app/core/rate_limiter.py`) ; timeout LLM 2,5 s ; troncature à 1 500 caractères (`toxicity_analyzer.py`) ; fail-open si le LLM échoue. | **Faible** |
| **E** — Elevation of privilege | Prompt injection visant les agents LLM ; vol ou falsification de JWT ; XSS via le content script. | Détecteur `PROMPT_INJECTION` (poids 70, BLOCK) dans `detectors.py` ; prompt anonymisé envoyé au LLM ; JWT avec expiration 24 h ; isolation MV3 du content script. | **Moyen** |

**Hors périmètre** : les fuites côté infrastructure des plateformes IA (stockage, indexation). Un DLP client protège le transit utilisateur → LLM, pas le stockage du fournisseur.

## 3. Tests de sécurité

| Test | Fichier | STRIDE |
|------|---------|--------|
| `test_block_prompt_injection_in_response`, `test_block_disregard_injection_variant` | `test_policy_engine.py` | E |
| `test_confidential_agent_uniquely_catches_injection` | `test_dlp_comparison.py` | E |
| `test_workflow_guardrails.py` | (plusieurs) | E |
| `test_api_key_in_prompt_is_always_blocked` | `test_regression_guards.py` | I |
| `test_latency_s1_allow` à `s6` | `test_latency_benchmark.py` | D |
| `test_false_positive_rate_below_threshold` | `test_false_positive_benchmark.py` | D |
