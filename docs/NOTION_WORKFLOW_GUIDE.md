# Confidential-Agent Workflow Guide (Notion Ready)

This document explains how the current multi-agent backend works, where LangGraph is used, and how to test each workflow.
You can paste it directly into Notion as a technical reference page.

## 1) Product workflow at a glance

```mermaid
flowchart LR
    U[User on AI platform] --> E[Chrome Extension]
    E -->|Prompt before send| API[security-api FastAPI]
    API --> LG[LangGraph Orchestrator]
    LG --> D[Decision: ALLOW / ANONYMIZE / WARN / BLOCK]
    D --> E
    API --> I[Incident Store]
    I --> M[(MongoDB or In-Memory Fallback)]
    API --> Q[(Optional Qdrant)]
    API --> T[Telegram Alert Hook]
    E -->|Optional response check| API
```

## 2) LangGraph usage in this system

LangGraph is used in `services/security-api/app/agents/orchestrator.py`.

Two state graphs are compiled:

1. Prompt graph
   - `afe` node: input filtering analysis
   - `vector_search` node (optional): Qdrant similarity vs past BLOCK/WARN prompts; may skip `llm_classifier` on strong match
   - `llm_classifier` node: optional OpenAI-compatible sensitive-text classifier (fail-open)
   - `ac` node: arbitration
   - trace example (vector search on, no shortcut): `["afe", "vector_search", "llm_classifier", "ac"]`
   - trace example (vector shortcut): `["afe", "vector_search", "ac"]`

2. Response graph
   - `avs` node: AI response validation
   - `llm_classifier` node: same optional classifier on response text
   - `ac` node: arbitration
   - trace example: `["avs", "llm_classifier", "ac"]`

The execution order is stored as `graphTrace` on incidents only (never returned to the extension) so each decision stays auditable.

## 3) Endpoint workflows

### A) Prompt analysis workflow

Endpoint: `POST /v1/analyze`

```mermaid
flowchart TD
    A[Request: prompt] --> B[LangGraph Prompt Graph]
    B --> C[AFE node]
    C --> VS[vector_search optional]
    VS --> D[LLM classifier optional]
    D --> E[AC node]
    E --> F[AnalyzeResponse (no graphTrace)]
    F --> G[Persist incident]
    G --> H[Optional Telegram alert]
    G --> I[Optional Qdrant index on BLOCK/WARN]
```

### B) Response validation workflow

Endpoint: `POST /v1/validate-response`

```mermaid
flowchart TD
    A[Request: responseText] --> B[LangGraph Response Graph]
    B --> C[AVS node]
    C --> D[LLM classifier node optional]
    D --> E[AC node]
    E --> F[ValidateResponseResponse (no graphTrace)]
    F --> G[Persist incident]
    G --> H[Optional Telegram alert]
```

### C) Incident retrieval workflow

Endpoint: `GET /v1/incidents`

- reads incidents from MongoDB if reachable
- otherwise uses in-memory fallback
- returns incident list and `total`

## 4) Agent responsibilities

- `AFE` (Input Filtering Agent): prompt-level risk decision
- `vector_search` (optional): Qdrant + embeddings; may escalate from similarity to past incidents and skip `llm_classifier` (see `docs/NOTION_QDRANT_VECTOR_SEARCH.md`)
- `AVS` (AI Validation Sentinel): response-level risk decision
- `llm_classifier`: optional second opinion via chat-completions API (see `LLM_CLASSIFIER_*` env vars in `services/security-api/README.md`)
- `AC` (Arbitration Controller): confirms/adjusts ambiguous decisions
- `ASI` (Alerting and Surveillance Intelligence): sends critical notifications (Telegram hook)

## 5) Runtime observability

The following fields are now available for tracing:

- API responses: no `graphTrace` (internal only)
- stored incidents: `graphTrace`, `incidentType`, `contentPreview`

This provides a minimal but concrete explanation of what the LangGraph pipeline executed.

## 6) How to test at this stage

From `services/security-api`:

```bash
uv run pytest -q
```

Run only orchestrator tests:

```bash
uv run pytest -q tests/test_langgraph_orchestrator.py
```

Run only API incident tests:

```bash
uv run pytest -q tests/test_api_incidents.py
```

Run only LLM classifier unit tests:

```bash
uv run pytest -q tests/test_llm_classifier.py
```

Run vector search / Qdrant-related unit tests:

```bash
uv run pytest -q tests/test_vector_search.py
```

Manual API checks (after starting server):

- `GET /health`
- `POST /v1/analyze`
- `POST /v1/validate-response`
- `GET /v1/incidents`

Expected:

- stored incident `graphTrace` for analyze starts with `["afe", "vector_search", "llm_classifier", "ac"]` (or `["afe", "vector_search", "ac"]` if the LLM classifier was skipped after a vector match)
- stored incident `graphTrace` for validate-response: ["avs", "llm_classifier", "ac"]` (response pipeline has no `vector_search` node)
- incidents include `incidentType` and `graphTrace`

## 7) Current limits and next increment

`AFE` / `AVS` still use deterministic policy logic; the optional `vector_search` layer can skip the `llm_classifier` when Qdrant finds a close match to a prior BLOCK/WARN prompt; the optional `llm_classifier` adds further model-assisted escalation in fail-open mode.

Next increment ideas:

- richer policies per tenant
- stronger UX in the extension for WARN/BLOCK on responses

While preserving:

- test coverage
- graph traceability
- fail-open resilience for persistence/alerting and for the LLM node
