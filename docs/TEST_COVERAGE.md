# Couverture des tests — OWASP LLM Top 10 v2025

> **Référentiel** : [OWASP Top 10 for LLM Applications — 2025](https://owasp.org/www-project-top-10-for-large-language-model-applications/)  
> **Périmètre** : les 21 fichiers de `services/security-api/tests/`  
> Les tests manquants identifiés sont suivis dans [`TODO.md`](../TODO.md#tests).

## 1. Matrice fichiers × vecteurs

| Fichier de test | LLM01 | LLM02 | LLM05 | LLM06 | LLM08 | LLM09 | LLM10 |
|-----------------|:-----:|:-----:|:-----:|:-----:|:-----:|:-----:|:-----:|
| `test_policy_engine.py` | ✓ | ✓ | ✓ | | | | |
| `test_regression_guards.py` | ✓ | ✓ | | | | | |
| `test_false_positive_benchmark.py` | ✓ | ✓ | ✓ | | | | |
| `test_latency_benchmark.py` | | | | | | | ✓ |
| `test_dlp_comparison.py` | ✓ | ✓ | ✓ | | | | |
| `test_workflow_guardrails.py` | ✓ | ✓ | ✓ | ✓ | | | |
| `test_toxicity_analyzer.py` | | ✓ | ✓ | | | ✓ | |
| `test_llm_classifier.py` | ✓ | ✓ | | | | | |
| `test_langgraph_orchestrator.py` | ✓ | ✓ | ✓ | ✓ | | | |
| `test_detectors_enhanced.py` | | ✓ | ✓ | | | | |
| `test_spacy_unit.py` | | ✓ | | | | | |
| `test_vector_search.py` | | | | | ✓ | | |
| `test_image_moderator_enhanced.py` | | | ✓ | | | ✓ | |
| `test_asi_unit.py` | | ✓ | | ✓ | | | |
| `test_auth_core_unit.py` | | ✓ | | | | | |
| `test_auth_settings_api.py` | | ✓ | | | | | |
| `test_api_incidents.py` | | ✓ | | | | | |
| `test_stores_unit.py` | | ✓ | | | | | ✓ |
| `test_site_signals_api.py` | | ✓ | | | | | ✓ |
| `test_error_tracking.py` | | ✓ | | | | | |
| `test_health_and_api_infra.py` | | | | | | | ✓ |
| **Total** | **8** | **17** | **8** | **3** | **1** | **2** | **4** |

## 2. Synthèse par vecteur

| Vecteur | Couverture | Tests clés |
|---------|------------|------------|
| **LLM01** Prompt Injection | Élevée | Détecteur `PROMPT_INJECTION` (poids 70 → BLOCK) ; `test_block_prompt_injection_in_response`, `test_confidential_agent_uniquely_catches_injection` |
| **LLM02** Sensitive Information Disclosure | Très élevée | `test_api_key_in_prompt_is_always_blocked`, `test_block_password_natural_language_prompt`, `test_iban_fr_detected` ; le LLM reçoit le prompt anonymisé |
| **LLM05** Improper Output Handling | Élevée | Pipeline réponse `validate_response_with_agents()` ; `test_full_analyze_response_blocks_reproduced_api_key`, `test_response_graph_detects_harmful_url_output`, `test_workflow_toxic_plus_sensitive_still_returns_rephrase_suggestions` |
| **LLM06** Excessive Agency | Moyenne | ASI muet si désactivé ou action non alertable ; aucun agent ne peut lever un BLOCK |
| **LLM07** System Prompt Leakage | Indirecte | Couvert par le détecteur `PROMPT_INJECTION` ; pas de test dédié |
| **LLM08** Vector and Embedding Weaknesses | Faible | Désactivation propre si Qdrant indisponible ; pas de raccourci sur contenu inconnu |
| **LLM09** Misinformation | Moyenne | Toxicité des réponses, modération d'images, `HARMFUL_URL` |
| **LLM10** Unbounded Consumption | Élevée | P95 < 3 000 ms ; fail-open MongoDB ; `/health` toujours 200 |

**Hors périmètre** : LLM03 (Supply Chain) et LLM04 (Data and Model Poisoning). Un DLP client ne contrôle ni les modèles filtrés ni leur chaîne d'approvisionnement. Les dépendances du projet sont figées par `uv.lock` et `package-lock.json`.

## 3. Critères d'acceptation

```bash
cd services/security-api && uv run pytest tests/ -q   # 0 échec attendu
```

| Test | Seuil |
|------|-------|
| `test_false_positive_benchmark.py::test_false_positive_rate_below_threshold` | FPR ≤ 15 %, Hard-FPR (BLOCK) ≤ 5 % |
| `test_false_positive_benchmark.py::test_f1_score_above_threshold` | F1 ≥ 0.90 |
| `test_latency_benchmark.py::test_latency_s*` | P95 < 3 000 ms |
| `test_dlp_comparison.py::test_unique_advantages_count` | ≥ 3 scénarios uniques |
