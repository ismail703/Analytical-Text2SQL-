# AskRx

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11">
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/Streamlit-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white" alt="Streamlit">
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL 16">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker Compose">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/LangChain-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white" alt="LangChain">
  <img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langgraph&logoColor=white" alt="LangGraph">
  <img src="https://img.shields.io/badge/Groq-F55036?style=for-the-badge" alt="Groq">
  <img src="https://img.shields.io/badge/Qdrant-DC244C?style=for-the-badge&logo=qdrant&logoColor=white" alt="Qdrant">
  <img src="https://img.shields.io/badge/Ollama-000000?style=for-the-badge&logo=ollama&logoColor=white" alt="Ollama">
  <img src="https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge&logo=pydantic&logoColor=white" alt="Pydantic">
  <img src="https://img.shields.io/badge/Langfuse-0A0A0A?style=for-the-badge" alt="Langfuse">
</p>

**Ask your pharmacy data in plain language.**

AskRx is a text-to-SQL analytics assistant for a 15-branch demo pharmacy network. Ask about sales, products, inventory, prescriptions, insurance or returns. The agent proposes a plain-language plan for your approval, generates a read-only SQL query, validates it with PostgreSQL and returns traceable results with charts.

> [!WARNING]
> **Demo data only.** All names, contact data, staff credentials and transactions are synthetic. Do not load real patient information without a separate privacy and security review. This is an analytics prototype, not a dispensing, diagnostic or treatment system: do not use its answers for clinical decisions.

## Table of contents

- [Features](#features)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Visualization](#visualization)
- [Observability](#observability)
- [Data and assets](#data-and-assets)
- [Development](#development)
- [Security](#security)
- [Troubleshooting](#troubleshooting)

## Features

- **Human-in-the-loop planning:** review, revise, approve or cancel a structured plan before any SQL is generated.
- **Self-correcting SQL:** schema retrieval, `EXPLAIN` validation, LLM review and up to 3 repair attempts.
- **Multi-query questions:** independent sub-tasks run in parallel; dependent tasks wait for their inputs.
- **Safe execution:** read-only role, single `SELECT` or `UNION` queries, statement timeout and row limit.
- **Visual results:** charts and KPI cards, with the underlying table always available.
- **Persistent chats:** conversation history and LangGraph checkpoints stored in PostgreSQL.
- **Model switcher:** discovers Groq models that support tool calling.
- **Optional tracing:** end-to-end Langfuse traces.

## Architecture

```mermaid
flowchart TD
    UI[Streamlit UI] -->|REST| API[FastAPI]
    API --> PLAN[Supervisor: build plan]
    PLAN --> REVIEW{User review}
    REVIEW -->|Feedback| PLAN
    REVIEW -->|Cancel| STOP([End])
    REVIEW -->|Approve| SCHED[Schedule ready tasks]
    SCHED --> RET[Retrieve context from Qdrant]
    RET --> GEN[Generate SQL]
    GEN --> CHECK{EXPLAIN and LLM review}
    CHECK -->|Repair, max 3| GEN
    CHECK -->|Pass| EXEC[Execute with read-only role]
    EXEC --> CHART[Select chart spec]
    CHART --> ANSWER[Compose response]
```

**How it works**

1. The supervisor builds a plan: goal, KPIs, exact dates, filters, sorting and limit, output format, assumptions, tasks and dependencies.
2. The graph pauses with LangGraph `interrupt()` and resumes on the same `thread_id` (the chat ID) with `Command(resume=...)`.
3. Feedback rewrites the plan using the original question, the previous plan and all feedback so far.
4. After approval, each SQL task runs in a reusable subgraph. SQL retries do not require re-approval while the plan is unchanged.
5. Task results are combined in Python into one response.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Streamlit, Altair |
| Backend | Python 3.11, FastAPI |
| Agent | LangChain, LangGraph with PostgreSQL checkpointer |
| LLM | Groq chat models |
| Retrieval | Qdrant; Ollama `qwen3-embedding:0.6b` |
| Database | PostgreSQL 16; psycopg2 (read-only queries), psycopg 3 (checkpoints) |
| Observability | Langfuse (optional) |
| Deployment | Docker Compose |

## Getting started

### Prerequisites

- Docker with Docker Compose
- A [Groq Cloud](https://console.groq.com) API key

### Installation

Run these commands from the project root.

1. Create your environment file, then set `GROQ_API_KEY` in it.

   ```sh
   cp .env.example .env
   ```

   You can change `POSTGRES_PASSWORD` before the first startup. The read-only demo role uses the password set in `postgres/init.sql`.

2. Build and start the services.

   ```sh
   docker compose up --build -d
   ```

   The first start takes several minutes: Compose pulls the embedding model and builds the Qdrant source assets, then the backend indexes them.

3. Seed the pharmacy database.

   ```sh
   docker compose --profile tools run --rm seed
   ```

4. Open the application.

   | Service | URL |
   |---|---|
   | Web app | <http://localhost:8501> |
   | API docs | <http://localhost:8000/docs> |
   | Health check | <http://localhost:8000/health> |

### Common commands

```sh
docker compose logs -f backend                                   # follow backend logs
docker compose exec postgres psql -U postgres -d pharmacy -c '\dt'  # list tables
docker compose down                                              # stop, keep data
```

### Reset data

> [!CAUTION]
> These commands permanently delete data.

```sh
# Reset and reseed the pharmacy database
docker compose --profile tools run --rm seed python scripts/seed_database.py --reset

# Delete all databases, chat history, the Qdrant index and the Ollama model cache
docker compose down -v
```

## Configuration

Settings are read from `.env`.

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | *(required)* | API key for chat and model discovery |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Default Groq chat model |
| `LLM_TEMPERATURE` | `0` | Model temperature |
| `QUERY_TIMEOUT_SECONDS` | `30` | PostgreSQL statement timeout |
| `QUERY_ROW_LIMIT` | `1000` | Maximum rows returned |
| `CHART_ROW_LIMIT` | `200` | Maximum rows drawn in a chart |
| `MAX_RETRIES` | `3` | Maximum SQL corrections |
| `REFERENCE_DATE` | `2026-12-23` | Date used for seeding and relative periods |
| `LANGFUSE_PUBLIC_KEY` | *(empty)* | Enables tracing when set with the secret key |
| `LANGFUSE_SECRET_KEY` | *(empty)* | Langfuse secret key |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` | Langfuse Cloud or self-hosted URL (`LANGFUSE_BASE_URL` is accepted as an alias) |
| `TRACE_SAMPLE_ROWS` | `3` | Maximum sample rows per execution span |

Docker Compose sets the Ollama, Qdrant and database URLs (`OLLAMA_BASE_URL=http://ollama:11434`). Never give the model or the query path PostgreSQL admin credentials.

## API reference

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `GET` | `/config` | Query limits and reference date |
| `GET` | `/models` | Groq models that pass a tool-call probe (cached 10 minutes) |
| `POST` | `/chats` | Create a chat |
| `GET` | `/chats` | List recent chats |
| `GET` | `/chats/{chat_id}` | Get messages, result details and any `pending_plan` |
| `POST` | `/chats/{chat_id}/messages` | Ask a question; returns a plan for approval |
| `POST` | `/chats/{chat_id}/plan` | Approve, revise or cancel the pending plan |

### Example

```sh
# 1. Create a chat and note the returned id
curl -X POST http://localhost:8000/chats \
  -H 'Content-Type: application/json' \
  -d '{"title":"Winter sales"}'

# 2. Ask a question (replace {chat_id})
curl -X POST http://localhost:8000/chats/{chat_id}/messages \
  -H 'Content-Type: application/json' \
  -d '{"content":"Which respiratory medicines sold most last winter?","model":"openai/gpt-oss-120b"}'

# 3. Review the plan, then respond
curl -X POST http://localhost:8000/chats/{chat_id}/plan \
  -H 'Content-Type: application/json' \
  -d '{"action":"approve"}'
```

Other plan actions are `{"action":"feedback","feedback":"..."}` and `{"action":"cancel"}`. While a plan is pending, a new question in the same chat returns HTTP `409`. Follow-up questions use the saved conversation and checkpoint.

## Visualization

The backend derives an expected chart type from the approved output format, or from the result shape:

| Result shape | Display |
|---|---|
| Trend over time | Line |
| Comparison across categories | Bar or horizontal bar |
| Share of total (6 or fewer non-negative categories) | Pie |
| Two numeric measures | Scatter |
| Single value | KPI card |
| Wide or detailed results | Table |

The LLM returns only a JSON spec (`type`, `x`, `y`, `series`, `title`), validated with Pydantic against the real columns and data. It never runs plotting code or changes rows. Invalid specs fall back to a table.

Each sub-query has its own visualization and a chart-type switcher. The UI notes truncated data and omitted null or non-numeric values. Empty results show a caption, and pie charts exclude negative values with a note.

## Observability

Set the Langfuse variables to enable tracing with the Python SDK v5 and the LangChain `CallbackHandler`. A self-hosted server must be compatible with that SDK (for example, 4.59.0 or later). Without keys, or if Langfuse is unreachable, the agent runs normally.

- **Traces:** one per question, grouped by chat (`session_id` = chat ID). Approval pauses and resumes stay in the same trace.
- **Spans:** `planning`, `approval_round`, `query_decomposition`, `qdrant_retrieval`, `sql_generation`, `explain`, `intent_check`, `execution`, `chart_selection`, `answer_composition`.
- **LLM calls:** model, prompts, responses, token usage and latency.
- **Privacy:** no API keys or connection strings; sensitive values are masked and row samples are limited.

## Data and assets

The seed is deterministic (random seed `20261223`) and covers January 2024 through the reference date, with winter respiratory peaks, spring allergy demand and growth over time.

| Entity | Count | Entity | Count |
|---|---|---|---|
| Branches | 15 | Patients | 5,000 |
| Employees | 120 | Prescriptions | 20,000 |
| Categories | 12 | Prescription items | 45,000 |
| Suppliers | 30 | Sales | 50,000 |
| Medications | 400 | Sale items | ~120,000 |
| Inventory lots | 2,400 | Return records | ~3,500 |

Sales totals are computed from sale lines, and returns never exceed the quantity sold. The seed command refuses to overwrite existing rows without `--reset`, and checks every few-shot example with plain `EXPLAIN`, rolling back on failure.

`python scripts/generate_assets.py` produces:

| File | Content |
|---|---|
| `assets/tables/<table>.md` | Columns and relationships per table, without authentication columns |
| `assets/unique_values.json` | Categorical values with table and column metadata |
| `assets/few_shot_examples.json` | 68 verified question and query pairs |

## Development

### Project structure

```text
.
├── app/                 # API, configuration, agent, retrieval, SQL safety, charts, tracing
├── assets/              # Generated table docs, unique values, few-shot examples
├── db/schema.sql        # 12-table schema and read-only grants
├── postgres/init.sql    # Chat database and analytics role
├── scripts/             # Database seeder and asset generator
├── tests/               # SQL safety, approval flow, chart and trace masking tests
├── .streamlit/          # Theme
├── frontend.py          # Streamlit app
├── Dockerfile           # Shared backend and frontend image
└── docker-compose.yml   # PostgreSQL, Qdrant, Ollama, API, UI and seed services
```

### Run without Docker (optional)

1. Start PostgreSQL, Qdrant and Ollama using the URLs and databases in `docker-compose.yml`, and make sure the read-only role exists.
2. Install dependencies and prepare the data.

   ```sh
   pip install -r requirements.txt
   cp .env.example .env
   ollama pull qwen3-embedding:0.6b
   python scripts/generate_assets.py
   python scripts/seed_database.py
   ```

3. Start the backend and frontend in separate terminals.

   ```sh
   uvicorn app.main:app --reload
   ```

   ```sh
   streamlit run frontend.py
   ```

### Tests

```sh
pytest
```

## Security

- The analytics connection uses the `pharmacy_readonly` role, and transactions are read-only.
- The SQL guard rejects wildcard projections, `SELECT INTO`, data-modifying statements (including in CTEs), selected session-control functions and access to password hashes.
- `password_hash` and patient contact details are excluded from Qdrant documentation, masked in traces and blocked in SQL where validation applies.
- Only plain `EXPLAIN` is used for validation, so queries are not executed during checks.

## Troubleshooting

**The backend reports `model not found`**

The backend waits up to 120 seconds for the embedding model. If the pull was interrupted, run it again and restart:

```sh
docker compose exec ollama ollama pull qwen3-embedding:0.6b
docker compose exec ollama ollama list
docker compose restart backend
```

If the error persists, recreate the Ollama containers:

```sh
docker compose down ollama ollama-init
docker compose up -d ollama
docker compose up ollama-init
docker compose restart backend
```