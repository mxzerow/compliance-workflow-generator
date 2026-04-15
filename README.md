# Compliance Workflow Generator

Ingest a labor law regulation (PDF, plain text, or web URL) and produce:

- A **platform-agnostic, agent-executable task specification** with typed HR operations, evals, output gates, and execution owner recommendations per step
- A **human-readable SOP** for HR sign-off (PDF + DOCX)
- An **execution log template** for consuming agents to track step-by-step execution state
- Every step cited back to the source document (page, section, excerpt)

## Quickstart

**Prerequisites:** Docker + Docker Compose, an LLM API key (Anthropic, OpenAI, or Google).

```bash
git clone https://github.com/your-org/compliance-workflow-generator
cd compliance-workflow-generator
./scripts/generate-dev-env.sh
# Open .env and set LLM_PROVIDER and LLM_API_KEY
docker-compose up --build
```

Open **http://localhost:5173**

## Architecture

| Service | Stack | Port | Responsibility |
|---|---|---|---|
| frontend | React + Vite | 5173 | Submit, Progress, Results views |
| backend | Node.js + Express | 3001 | Job management, file handling, output adapters |
| agents | Python + FastAPI + LangGraph | 8000 | Scanner → Interpreter → Clarification → Risk → Reviewer → Citation Verifier |

All services start with a single `docker-compose up`. Node.js and agents share a `/data` Docker volume for file transfer (path-passing pattern — no HTTP multipart). See `.env.example` for all configuration options.

## Configuration

See [`.env.example`](.env.example) for all supported environment variables.

Key variables:

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic`, `openai`, or `google` |
| `LLM_API_KEY` | *(required)* | API key for selected provider |
| `INTERNAL_CALLBACK_SECRET` | *(auto-generated in dev)* | Shared secret for internal callbacks |
| `PERSISTENCE_ENABLED` | `false` | Enable SQLite + Kuzu persistence + job history |
| `MAX_UPLOAD_SIZE_MB` | `50` | Max file upload size |

## Output Artifacts

| Artifact | Format | Description |
|---|---|---|
| Task Specification | JSON | Canonical, platform-agnostic. Includes evals, output gates, agent instructions, execution owner per step |
| Execution Log Template | JSON | Empty template; consumed and populated by executing HCM agents |
| Human-readable SOP | PDF + DOCX | For HR sign-off; derived from task spec |
| Workday Agent Format | JSON | Optional platform adapter |
| ADP Agent Format | JSON | Optional platform adapter |

## Implementation Status

- [x] Phase 1 — Project scaffold
- [ ] Phase 2 — Document ingestion (PDF, plain text, URL scraping)
- [ ] Phase 3 — LLM adapter layer (Anthropic / OpenAI / Google)
- [ ] Phase 4 — Core agent pipeline (Scanner → Clarification → Risk → Reviewer)
- [ ] Phase 5 — Graph database (Kuzu + ChromaDB)
- [ ] Phase 6 — Output adapters + Citation Verifier + Cross-Reference agents
- [ ] Phase 7 — Frontend core views (Progress, Results, three-panel layout)
- [ ] Phase 8 — Query & revision system
- [ ] Phase 9 — Optional persistence (SQLite + Kuzu)
- [ ] Phase 10 — Polish & launch

## Contributing

See `CONTRIBUTING.md` (added in Phase 10) for ontology contribution guidelines and dependency update cadence.

> **Cost note:** Parallel sub-agents multiply LLM API token consumption proportionally. A job with multiple HCM platform adapters selected runs mapping and risk sub-agents concurrently. See `.env.example` for `MAX_CONCURRENT_JOBS` configuration.
