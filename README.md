# ReconAI — Enterprise reconciliation, explained.

ReconAI is a working FastAPI and DuckDB prototype for SAP-style purchase-order, goods-receipt, and invoice reconciliation. It treats the database as the source of truth: question interpretation selects a vetted query template, a SQL validator validates it, DuckDB executes it, and the UI shows the answer alongside evidence and a query trace.

Policy documents are retrieved separately and are used only to interpret database-backed results. They never supply transactional facts.

## Run

```powershell
& 'C:\Users\middi\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m pip install --target .deps -r requirements.txt
$env:PYTHONPATH = "$PWD\.deps"
& 'C:\Users\middi\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. The landing page links to the investigation dashboard and the controlled **Add Data** workspace at `/data`. On first start, ReconAI loads the supplied procurement CSVs: 807 purchase orders and purchase-order lines, 791 goods receipts and supplier invoices, 762 supplier payments, 8 suppliers, and 2 companies.

## Supplied procurement data

The source CSVs are stored in `data/procurement/` and loaded into DuckDB as raw `src_*` tables. ReconAI creates a reconciliation record layer by joining the IDs supplied in the files. The provided receipts do not include received quantities and invoices do not include invoiced quantities, so the system does not present quantity-reconciliation facts it cannot verify. It does calculate PO/invoice amount variance, receipt/invoice existence, dates, supplier, payment linkage, and policy decisions from those facts.

The six supplied ReconAI synthetic policies are stored in `knowledge/policies/`; they are separate from transactional data and used only for interpretation and deterministic rule evaluation.

## Gemini and real CSV data

Copy `.env.example` to `.env`, then set `GEMINI_API_KEY` locally. Gemini is used only to classify the question; it is never given authority to provide transactional facts or execute SQL. Answers remain grounded in DuckDB query results.

## User data workspace

`/data` supports up to 10 UTF-8 CSV files per workspace. Files are staged as untrusted, then checked for semantic table role, identifiers, duplicates, nulls, numeric/date formats and supported relationships. Filenames are not authoritative: a compatible `my_purchase_orders.csv` can map to the Purchase Orders role.

Only a verified workspace can be used. When activated, ReconAI creates an isolated DuckDB database for that workspace; it never mixes user records with the supplied default dataset. The dashboard displays **DEFAULT DATA** or **USER DATA** plus the active policy scope. Reset returns immediately to the bundled CSVs and never deletes them.

User policy uploads are additional `.txt`/`.md` policies. They require explicit approval and remain visible as USER POLICY sources; bundled system policies are never overwritten. Local Saved Data stores only workspace metadata in IndexedDB, not CSV content in localStorage. Render's local filesystem is not persistent storage: production deployments should use object storage and a managed database.

## Architecture

`Browser → FastAPI → classifier/query planner → SQL validator → DuckDB → grounded formatter → answer/evidence/query trace`

`Policy question → local policy retrieval → policy context` runs in parallel conceptually, and is deliberately not used for PO/receipt facts.

The `LLMProvider` protocol provides a seam for an environment-configured provider. The prototype ships with a deterministic provider so the assessment flow works without external services; every emitted SQL query remains validated before execution.

## Design decisions

- **DuckDB:** a lightweight analytical SQL engine appropriate for a synthetic tabular assessment dataset.
- **SQL for transactions:** PO amounts, quantities, dates, and statuses need exact deterministic retrieval—not semantic retrieval.
- **Local policy retrieval:** policies are unstructured; their source, relevance, and synthetic-policy version are visible in the UI.
- **Fail-closed validator:** LLM/planner SQL is untrusted. ReconAI permits one approved, read-only `SELECT` only and blocks comments, writes, external functions, and unknown schema references.
- **No autonomous writes:** reconciliation investigation is intentionally read-only.

## Limitations

This is a synthetic-data prototype, not a real SAP integration or a production financial-decision system. It has no authentication, uses a local policy index, and its offline deterministic planner supports the included demo patterns; a production LLM integration would still retain the planner, policy separation, SQL validation, evidence mapping, and audit trace.

## Tests

```powershell
$env:PYTHONPATH = "$PWD\.deps"
& 'C:\Users\middi\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m pytest -q
```

Run the evaluation benchmark with:

```powershell
$env:PYTHONPATH = "$PWD\.deps"
& 'C:\Users\middi\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' -m evaluation.scripts.run
```

## Render deployment

`render.yaml` starts FastAPI with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set `GEMINI_API_KEY` only in Render's secret environment configuration. Copy `.env.example` to `.env` for local use; it intentionally contains no secret value.

## Limitations

The offline deterministic planner covers the supplied demo questions and common variations, rather than arbitrary language. A production deployment would implement the `LLMProvider` against a configured provider, retain the same SQL allowlist, and add authentication/audit storage.
