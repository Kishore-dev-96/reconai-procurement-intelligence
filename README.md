# ReconAI — Procurement Intelligence Platform

ReconAI is a FastAPI + DuckDB application that brings SAP-style **three-way matching** and procurement reconciliation into a clean, chat-driven interface. Ask plain-English questions about purchase orders, goods receipts, supplier invoices, and payments — ReconAI queries its analytical database, applies configurable policy rules, and returns grounded, evidence-backed answers with a full SQL audit trace.
Live Link -- https://reconai-1qw3.onrender.com/
> **No LLM hallucination for transactional data.** Gemini classifies the question intent. DuckDB answers it. Policy documents are retrieved separately and never used to invent transactional facts.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Folder Structure](#folder-structure)
- [Prerequisites](#prerequisites)
- [Quick Start (Local)](#quick-start-local)
- [Environment Variables](#environment-variables)
- [Running Tests](#running-tests)
- [Evaluation Benchmark](#evaluation-benchmark)
- [Deploy to Render](#deploy-to-render)
- [Loaded Dataset](#loaded-dataset)
- [Design Decisions](#design-decisions)
- [Limitations](#limitations)

---

## Features

| Capability | Detail |
|---|---|
| **Chat interface** | Ask questions like *"Show me all overdue POs"* or *"Which invoices exceed the tolerance threshold?"* |
| **Three-way matching** | Automatically reconciles PO → Goods Receipt → Supplier Invoice |
| **Policy engine** | Evaluates configurable tolerance, escalation, delivery, and approval policies |
| **Evidence & audit trace** | Every answer shows the SQL query, matched rows, and policy source |
| **Add Data workspace** | Upload your own CSVs; ReconAI validates, stages, and isolates them from default data |
| **User policy uploads** | Add custom `.txt`/`.md` policy files that are reviewed before use |
| **Investigations** | Queue, detail views, and policy simulation for any reconciliation record |
| **Dashboard metrics** | Live counts of open, matched, escalated, and flagged records |
| **Render-ready** | Includes `render.yaml` for one-click cloud deployment |

---

## Architecture

```
Browser
  │
  ▼
FastAPI  (app/main.py)
  │
  ├── Question classifier / query planner  (app/planner.py + app/services.py)
  │       └── Gemini API  (intent classification only)
  │
  ├── SQL safety validator  (app/sql_safety.py)
  │       └── Allowlist: read-only SELECT, approved schema only
  │
  ├── DuckDB  (app/database.py)
  │       └── Executes validated SQL → returns grounded facts
  │
  ├── Policy retrieval  (app/policy.py)
  │       └── Keyword-matched local .txt policy files (knowledge/policies/)
  │
  └── Grounded formatter  (app/services.py)
          └── Merges DB results + policy context → answer + evidence
```

**Key guarantee:** The LLM never sees raw transactional data and never writes SQL that bypasses the validator. Every SQL statement is validated against an allowlist before DuckDB executes it.

---

## Folder Structure

```
reconai-procurement-intelligence/
│
├── app/                          # Backend — FastAPI application
│   ├── main.py                   # API routes (/, /dashboard, /data, /ask, ...)
│   ├── services.py               # Core question → answer orchestration
│   ├── database.py               # DuckDB initialization & connection
│   ├── models.py                 # Pydantic request/response models
│   ├── planner.py                # Query planning & intent routing
│   ├── policy.py                 # Policy file loading & keyword retrieval
│   ├── reconciliation.py         # Three-way match evaluation logic
│   ├── investigations.py         # Investigation queue, detail, simulation
│   ├── data_workspace.py         # User CSV upload & workspace isolation
│   ├── data_quality.py           # CSV validation (nulls, types, duplicates)
│   ├── importer.py               # Google Sheets CSV import helper
│   ├── metrics.py                # Dashboard KPI calculations
│   ├── sql_safety.py             # SQL allowlist validator (fail-closed)
│   └── config.py                 # Environment config (API key, model)
│
├── frontend/                     # Browser UI — plain HTML + CSS + JS (no build step)
│   ├── home.html                 # Landing page  →  served at  /
│   ├── index.html                # Investigation dashboard  →  /dashboard
│   ├── data.html                 # Add Data workspace  →  /data
│   ├── app.js                    # Dashboard logic & chat handler
│   ├── data.js                   # Data workspace logic
│   ├── style.css                 # Dashboard styles
│   ├── home.css                  # Landing page styles
│   ├── data.css                  # Data workspace styles
│   └── architecture.css          # Architecture diagram styles
│
├── data/
│   └── procurement/              # Bundled synthetic procurement CSVs
│       ├── purchase_orders.csv
│       ├── purchase_order_lines.csv
│       ├── goods_receipts.csv
│       ├── supplier_invoices.csv
│       ├── supplier_payments.csv
│       ├── suppliers.csv
│       └── companies.csv
│
├── knowledge/
│   ├── policies/                 # Structured policy documents (used by policy engine)
│   │   ├── 01_three_way_matching_policy.txt
│   │   ├── 02_tolerance_policy.txt
│   │   ├── 03_escalation_and_approval_policy.txt
│   │   ├── 04_receipt_and_delivery_policy.txt
│   │   ├── 05_reconciliation_definitions.txt
│   │   └── 06_ai_grounding_and_trust_policy.txt
│   ├── tolerance_policy.txt
│   ├── delivery_policy.txt
│   ├── escalation_rules.txt
│   └── reconciliation_definitions.txt
│
├── evaluation/                   # Automated evaluation benchmark
│   ├── scenarios/scenarios.csv   # Test question → expected answer pairs
│   ├── expected/                 # Reference outputs
│   ├── results/                  # Latest benchmark run output
│   ├── scripts/
│   │   ├── run.py                # Run evaluation against live API
│   │   ├── generate.py           # Generate scenario inputs
│   │   └── report.py            # Summarise results as a report
│   └── README.md
│
├── tests/
│   └── test_reconai.py           # Pytest unit & integration tests
│
├── .env.example                  # Template — copy to .env and fill in your key
├── .gitignore                    # Excludes .env, runtime dirs, __pycache__, etc.
├── pytest.ini                    # Pytest configuration
├── render.yaml                   # Render.com deployment config
└── requirements.txt              # Python dependencies
```

---

## Prerequisites

| Tool | Minimum version | Notes |
|---|---|---|
| Python | 3.11+ | |
| pip | any recent | Included with Python |
| Git | any | For cloning |
| Gemini API key | — | Free tier works — get one at [aistudio.google.com](https://aistudio.google.com/apikey) |

No Docker, no Node.js, no database server required. DuckDB runs entirely in-process.

---

## Quick Start (Local)

### 1 — Clone the repository

```bash
git clone https://github.com/Kishore-dev-96/reconai-procurement-intelligence.git
cd reconai-procurement-intelligence
```

### 2 — Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3 — Install dependencies

```bash
pip install -r requirements.txt
```

### 4 — Configure environment variables

```bash
# Copy the example file
copy .env.example .env        # Windows
cp .env.example .env          # macOS / Linux
```

Open `.env` and fill in your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.0-flash
```

> **Never commit `.env`** — it is already listed in `.gitignore`.

### 5 — Start the server

```bash
uvicorn app.main:app --reload
```

You will see output similar to:

```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     ReconAI: loading procurement CSVs into DuckDB...
INFO:     ReconAI: ready
```

### 6 — Open the application

| Page | URL |
|---|---|
| Landing page | http://127.0.0.1:8000 |
| Investigation dashboard | http://127.0.0.1:8000/dashboard |
| Add Data workspace | http://127.0.0.1:8000/data |

On first start, ReconAI automatically loads the bundled procurement CSVs into DuckDB — no manual import needed.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key for question classification |
| `GEMINI_MODEL` | No | `gemini-2.0-flash` | Gemini model name |
| `GOOGLE_CSV_URL` | No | — | Optional Google Sheets public CSV export URL |

---

## Running Tests

Make sure your virtual environment is active, then:

```bash
pytest -q
```

The test suite in `tests/test_reconai.py` covers:

- API route responses (`/`, `/dashboard`, `/data`, `/ask`)
- SQL safety validator (allowlist enforcement — blocks writes, comments, unknown tables)
- Database initialization and CSV loading
- Reconciliation evaluation logic

---

## Evaluation Benchmark

The `evaluation/` directory contains a scenario-based benchmark that measures answer quality against expected outputs.

```bash
# The server must already be running on port 8000
python -m evaluation.scripts.run
```

Results are written to `evaluation/results/`. Generate a summary report with:

```bash
python -m evaluation.scripts.report
```

---

## Deploy to Render

ReconAI ships with a `render.yaml` for zero-config deployment on [Render.com](https://render.com).

**Steps:**

1. Push this repository to GitHub.
2. Go to [dashboard.render.com](https://dashboard.render.com) → **New** → **Blueprint**.
3. Connect your GitHub repository — Render detects `render.yaml` automatically.
4. Under **Environment**, add a secret environment variable:
   - Key: `GEMINI_API_KEY` → Value: your real API key
5. Click **Deploy**.

The start command configured in `render.yaml` is:

```
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

> **Note:** Render's local filesystem is ephemeral. For production use, replace DuckDB with a managed PostgreSQL instance and use object storage (e.g., S3) for user-uploaded CSVs.

---

## Loaded Dataset

The bundled synthetic procurement dataset is loaded automatically on first start:

| Table | Rows | Description |
|---|---|---|
| `purchase_orders` | ~807 | PO headers (supplier, date, amount, status) |
| `purchase_order_lines` | ~807 | Line items linked to POs |
| `goods_receipts` | ~791 | Delivery receipt records |
| `supplier_invoices` | ~791 | Invoices from suppliers |
| `supplier_payments` | ~762 | Payment records |
| `suppliers` | 8 | Supplier master data |
| `companies` | 2 | Buying-company entities |

All data is synthetic. No real financial records are included.

---

## Design Decisions

| Decision | Rationale |
|---|---|
| **DuckDB** | Lightweight in-process analytical SQL — no server to manage, fast on tabular CSV data |
| **SQL for transactions** | PO amounts, dates, and statuses require exact deterministic retrieval, not semantic search |
| **Fail-closed SQL validator** | All LLM/planner-generated SQL is untrusted. Only a vetted `SELECT` against the approved schema is allowed; writes, comments, and external functions are blocked |
| **Policy separation** | Policy `.txt` files are keyword-matched and used only to interpret DB-backed facts — never to supply transactional data |
| **No autonomous writes** | Reconciliation investigation is intentionally read-only |
| **Workspace isolation** | User-uploaded CSVs get their own DuckDB instance and never mix with the default dataset |

---

## Limitations

- This is a **synthetic-data prototype**, not a real SAP integration or production financial system.
- The deterministic planner covers the included demo question patterns. Arbitrary language requires implementing the `LLMProvider` protocol against a configured provider.
- No user authentication is included — add an auth layer (e.g., OAuth2 via FastAPI) before any production deployment.
- Render's ephemeral filesystem means user-uploaded data is not persisted across deployments without object storage.

---

## License

MIT
