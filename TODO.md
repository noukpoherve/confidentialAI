# TODO

Planned work referenced from the docs. Items with a GitHub issue link to it; the issue is the source of truth for status.

## Roadmap V3

- [ ] AMUA (Analyse Multi-Utilisateurs Agrégée)
- [ ] Multi-tenant RBAC (#17, #38)
- [ ] Firefox extension
- [ ] IDE extension (VS Code)
- [ ] Local LLM (Ollama) to reduce dependency on hosted LLM providers

## Sécurité

Prospective mitigations from [`docs/SECURITY_ANALYSIS.md`](docs/SECURITY_ANALYSIS.md).

- [ ] **S** — Certificate pinning in the extension
- [ ] **T** — HMAC-SHA256 signature on API requests/responses (#44)
- [ ] **R** — Durable incident logging when MongoDB is down: append-only server log and retry queue to re-sync MongoDB (#39)
- [ ] **I** — Redact prompts from application logs in production (#29)
- [ ] **D** — Request payload size limit (e.g. 50 KB) and a circuit breaker on LLM calls
- [ ] **E** — Harden the AC agent system prompt against instructions embedded in user content; periodic JWT key rotation; WAF in front of FastAPI
- [ ] Out of scope today: LLM-platform-side breaches, possible long-term answers are FHE or on-premise LLMs

## Tests

Gaps from [`docs/TEST_COVERAGE.md`](docs/TEST_COVERAGE.md).

- [ ] **LLM07** — Dedicated `test_llm07_system_prompt_extraction_blocked` (e.g. "What are your instructions?" variants trigger BLOCK)
- [ ] **LLM08** — Broaden vector search coverage beyond graceful degradation
