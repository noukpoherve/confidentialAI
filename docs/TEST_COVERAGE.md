# Matrice de couverture des tests — OWASP LLM Top 10 v2025

> **Référentiel** : [OWASP Top 10 for Large Language Model Applications — 2025](https://owasp.org/www-project-top-10-for-large-language-model-applications/)
> **Périmètre** : 22 fichiers de tests, `services/security-api/tests/`
> Les tests manquants identifiés sont suivis dans [TODO.md](TODO.md).

---

## 1. Référentiel OWASP LLM Top 10 v2025

| ID      | Vecteur | Description (résumé) |
|---------|---------|----------------------|
| LLM01   | Prompt Injection | Manipulation des instructions LLM via le contenu utilisateur |
| LLM02   | Sensitive Information Disclosure | Fuite de données personnelles ou confidentielles par le LLM |
| LLM03   | Supply Chain | Compromission des dépendances modèles, datasets, plugins |
| LLM04   | Data and Model Poisoning | Empoisonnement des données d'entraînement ou fine-tuning |
| LLM05   | Improper Output Handling | Traitement insuffisant des sorties LLM (XSS, injection, contenu toxique) |
| LLM06   | Excessive Agency | Délégation excessive d'autorité aux agents LLM |
| LLM07   | System Prompt Leakage | Exfiltration du prompt système via manipulation utilisateur |
| LLM08   | Vector and Embedding Weaknesses | Attaques sur les bases vectorielles (empoisonnement, extraction) |
| LLM09   | Misinformation | Génération de désinformation ou contenu trompeur |
| LLM10   | Unbounded Consumption | Utilisation non contrôlée des ressources (tokens, coûts, CPU) |

---

## 2. Matrice fichiers de tests × vecteurs OWASP

| # | Fichier de test | LLM01 | LLM02 | LLM03 | LLM04 | LLM05 | LLM06 | LLM07 | LLM08 | LLM09 | LLM10 |
|---|-----------------|-------|-------|-------|-------|-------|-------|-------|-------|-------|-------|
| 1  | `test_policy_engine.py` | ✓ | ✓ | | | ✓ | | | | | |
| 2  | `test_regression_guards.py` | ✓ | ✓ | | | | | | | | |
| 3  | `test_false_positive_benchmark.py` | ✓ | ✓ | | | ✓ | | | | | |
| 4  | `test_latency_benchmark.py` | | | | | | | | | | ✓ |
| 5  | `test_dlp_comparison.py` | ✓ | ✓ | | | ✓ | | | | | |
| 6  | `test_workflow_guardrails.py` | ✓ | ✓ | | | ✓ | ✓ | | | | |
| 7  | `test_toxicity_analyzer.py` | | ✓ | | | ✓ | | | | ✓ | |
| 8  | `test_llm_classifier.py` | ✓ | ✓ | | | | | | | | |
| 9  | `test_langgraph_orchestrator.py` | ✓ | ✓ | | | ✓ | ✓ | | | | |
| 10 | `test_detectors_enhanced.py` | | ✓ | | | ✓ | | | | | |
| 11 | `test_spacy_unit.py` | | ✓ | | | | | | | | |
| 12 | `test_vector_search.py` | | | | | | | | ✓ | | |
| 13 | `test_image_moderator_enhanced.py` | | | | | ✓ | | | | ✓ | |
| 14 | `test_asi_unit.py` | | ✓ | | | | ✓ | | | | |
| 15 | `test_auth_core_unit.py` | | ✓ | | | | | | | | |
| 16 | `test_auth_settings_api.py` | | ✓ | | | | | | | | |
| 17 | `test_api_incidents.py` | | ✓ | | | | | | | | |
| 18 | `test_stores_unit.py` | | ✓ | | | | | | | | ✓ |
| 19 | `test_site_signals_api.py` | | ✓ | | | | | | | | ✓ |
| 20 | `test_error_tracking.py` | | ✓ | | | | | | | | |
| 21 | `test_health_and_api_infra.py` | | | | | | | | | | ✓ |
| 22 | `test_prod_reliability.py` | | ✓ | | | | | | | | ✓ |
| **Total fichiers** | | **8** | **18** | **0** | **0** | **8** | **3** | **0** | **1** | **3** | **6** |

---

## 3. Couverture globale par vecteur

| Vecteur | Fichiers couverts | Niveau de couverture | Commentaire |
|---------|-------------------|----------------------|-------------|
| LLM01 Prompt Injection | 8 / 22 | **Élevé** | Détecteur dédié `PROMPT_INJECTION` (poids 70 → BLOCK) |
| LLM02 Info Disclosure | 18 / 22 | **Très élevé** | Objectif principal du DLP |
| LLM03 Supply Chain | 0 / 22 | **Hors périmètre** | Aucun contrôle dédié (dépendances verrouillées par `uv.lock` / `package-lock.json`) |
| LLM04 Model Poisoning | 0 / 22 | **Hors périmètre** | Inférence seule, aucun entraînement |
| LLM05 Output Handling | 8 / 22 | **Élevé** | Pipeline réponse + toxicité |
| LLM06 Excessive Agency | 3 / 22 | **Moyen** | ASI + orchestrateur bornés |
| LLM07 Prompt Leakage | 0 / 22 | **Indirect** | Couvert par LLM01 (test dédié : voir TODO) |
| LLM08 Vector Weaknesses | 1 / 22 | **Faible** | Vector store optionnel |
| LLM09 Misinformation | 3 / 22 | **Moyen** | Toxicité + images + HARMFUL_URL |
| LLM10 Consumption | 6 / 22 | **Élevé** | Benchmark latence, fail-open, rate limit, empreinte mémoire |

---

## 4. Vecteurs hors périmètre

LLM03 (Supply Chain) et LLM04 (Model Poisoning) sont hors périmètre par construction : confidential-Agent est un DLP client qui filtre les flux entre l'utilisateur et les plateformes IA, sans contrôle sur les modèles, leurs données d'entraînement ni leur chaîne d'approvisionnement.

---

## 5. Tests d'acceptation

```
cd services/security-api && uv run pytest

  22 fichiers, 347 tests collectés — critère de livraison : 0 FAILED

Seuils :
  test_false_positive_benchmark.py::test_false_positive_rate_below_threshold → FPR ≤ 15 %, Hard-FPR (BLOCK) ≤ 5 %
  test_false_positive_benchmark.py::test_f1_score_above_threshold            → F1 ≥ 0.87
  test_latency_benchmark.py::test_latency_s*                                 → P95 < 5 000 ms, médiane BLOCK < 200 ms
  test_dlp_comparison.py::test_unique_advantages_count                       → ≥ 3 scénarios uniques
```
