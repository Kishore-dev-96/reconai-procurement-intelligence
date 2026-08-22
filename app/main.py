from contextlib import asynccontextmanager
from pathlib import Path
import csv, io, os, re
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from .database import initialize, connection
from .models import ChatRequest, ChatResponse
from .models import CsvImportRequest
from .importer import import_google_csv
from .data_quality import report as data_quality_report
from .database import CSV_TABLES
from .services import ask
from .metrics import get_dashboard_metrics
from .policy import policies
from .reconciliation import evaluate_record
from .investigations import queue, detail, intelligence, policy_simulation, data_boundary
from .data_workspace import stage_csvs, verify as verify_workspace, stage_policies, approve_policies, use_data, reset_data, active_workspace

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB

@asynccontextmanager
async def lifespan(app):
    initialize(); yield
app=FastAPI(title='ReconAI', lifespan=lifespan)
ROOT=Path(__file__).resolve().parents[1]
app.mount('/static',StaticFiles(directory=ROOT/'frontend'),name='static')

# ── Homepage (new) ──────────────────────────────────────────────────────────
@app.get('/')
def home(): return FileResponse(ROOT/'frontend'/'home.html')

# ── Existing dashboard preserved at /dashboard ──────────────────────────────
@app.get('/dashboard')
def dashboard(): return FileResponse(ROOT/'frontend'/'index.html')

@app.get('/data')
def data_workspace_page(): return FileResponse(ROOT/'frontend'/'data.html')

# ── Upload: CSV data source (validation only — NOT auto-trusted) ─────────────
@app.post('/api/upload/csv')
async def upload_csv(file: UploadFile = File(...)):
    # Validate extension
    if not (file.filename or '').lower().endswith('.csv'):
        raise HTTPException(400, 'Only CSV files are accepted.')
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, f'File exceeds {MAX_UPLOAD_BYTES // 1024 // 1024} MB limit.')
    # Attempt to decode
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise HTTPException(400, 'File encoding is not UTF-8. Please export as UTF-8 CSV.')
    try:
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    except Exception as exc:
        raise HTTPException(400, f'CSV parse error: {exc}')
    if not rows:
        raise HTTPException(400, 'CSV is empty or has no data rows.')
    headers = list(rows[0].keys())
    # Heuristic role detection
    def detect_role(col):
        c = col.lower()
        if re.search(r'(^id$|_id$|_number$|_no$)', c): return 'Identifier'
        if re.search(r'(supplier|vendor)', c): return 'Relationship'
        if re.search(r'(date|_at$)', c): return 'Date'
        if re.search(r'(amount|price|value|total|paid)', c): return 'Financial'
        if re.search(r'(quantity|qty)', c): return 'Quantity'
        if re.search(r'(status|type|kind)', c): return 'Status'
        return 'Attribute'
    # Type inference
    def infer_type(col, sample_values):
        vals = [v for v in sample_values if v]
        if not vals: return 'TEXT'
        if re.search(r'(date|_at$)', col.lower()):
            return 'DATE'
        if all(re.match(r'^-?\d+(\.\d+)?$', v) for v in vals[:5]):
            return 'NUMERIC'
        return 'TEXT'
    schema = []
    nulls = 0
    for col in headers:
        sample_vals = [r.get(col, '') for r in rows[:10]]
        null_count = sum(1 for r in rows if not r.get(col, '').strip())
        nulls += null_count
        schema.append({
            'name': col,
            'type': infer_type(col, sample_vals),
            'nullable': null_count > 0,
            'example': next((v for v in sample_vals if v), '—'),
            'role': detect_role(col),
            'null_count': null_count,
        })
    # Duplicate detection (first column as key)
    key_col = headers[0] if headers else None
    ids = [r.get(key_col, '') for r in rows] if key_col else []
    duplicates = len(ids) - len(set(ids))
    warnings = []
    known_quantity_cols = {'received_quantity', 'invoiced_quantity', 'quantity_received', 'quantity_invoiced'}
    for qc in known_quantity_cols:
        if qc not in {h.lower() for h in headers}:
            warnings.append(f'{qc} not present — quantity reconciliation will not be supported.')
    return {
        'status': 'PENDING_APPROVAL',
        'filename': file.filename,
        'rows': len(rows),
        'columns': len(headers),
        'duplicates': duplicates,
        'nulls': nulls,
        'schema': schema,
        'warnings': warnings,
        'message': 'File validated. Schema and quality review required before this source can be activated.',
        'approval_required': True,
    }

# ── Upload: Policy document (validation only — NOT auto-approved) ────────────
@app.post('/api/upload/policy')
async def upload_policy(file: UploadFile = File(...)):
    allowed_exts = {'.txt', '.md'}
    ext = os.path.splitext(file.filename or '')[-1].lower()
    if ext not in allowed_exts:
        raise HTTPException(400, f'Supported formats: {", ".join(allowed_exts)}. PDF parsing is not available in this build.')
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, f'File exceeds {MAX_UPLOAD_BYTES // 1024 // 1024} MB limit.')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise HTTPException(400, 'File encoding is not UTF-8.')
    if not text.strip():
        raise HTTPException(400, 'Policy document is empty.')
    # Rule heuristics — look for lines that read like decision rules
    rule_patterns = [
        r'[<>≤≥]\s*\d+\s*%',          # percentage thresholds
        r'\b(escalat|review|approv|reject|accept|block)\b',  # action words
        r'if\s+.{3,}\s+then',         # if-then
        r'rule\s*\d*\s*:',            # rule: prefix
        r'•\s+\w+',                    # bullet
        r'^\s*[-*]\s+.+',             # markdown list
    ]
    lines = text.splitlines()
    detected_rules = []
    for line in lines:
        for pat in rule_patterns:
            if re.search(pat, line, re.IGNORECASE):
                stripped = line.strip().lstrip('-*• ')
                if stripped and stripped not in detected_rules:
                    detected_rules.append(stripped)
                break
    # Version detection
    version_match = re.search(r'v(\d+\.\d+)', text, re.IGNORECASE)
    version = version_match.group(0) if version_match else 'v1.0'
    name = os.path.splitext(file.filename or 'Policy')[0].replace('_', ' ').replace('-', ' ').title()
    return {
        'status': 'PENDING_REVIEW',
        'filename': file.filename,
        'name': name,
        'version': version,
        'char_count': len(text),
        'line_count': len(lines),
        'detected_rules': detected_rules[:20],
        'rules_count': len(detected_rules),
        'approval_required': True,
        'message': 'Policy validated and parsed. Human review required before this policy can influence any decision.',
    }

@app.get('/api/dashboard')
def get_dashboard(): return {**get_dashboard_metrics(), 'data_workspace':active_workspace()}
@app.get('/api/data-workspace/current')
def current_data_workspace(): return active_workspace()
@app.post('/api/data-workspace/files')
async def upload_workspace_files(files: list[UploadFile] = File(...), workspace_id: str | None = Form(None)):
    try: return stage_csvs(workspace_id, files)
    except ValueError as exc: raise HTTPException(400, str(exc))
@app.post('/api/data-workspace/{workspace_id}/verify')
def verify_data_workspace(workspace_id: str):
    try: return verify_workspace(workspace_id)
    except ValueError as exc: raise HTTPException(404, str(exc))
@app.post('/api/data-workspace/{workspace_id}/policies')
async def upload_workspace_policies(workspace_id: str, files: list[UploadFile] = File(...)):
    try: return stage_policies(workspace_id, files)
    except ValueError as exc: raise HTTPException(400, str(exc))
@app.post('/api/data-workspace/{workspace_id}/policies/approve')
def review_workspace_policies(workspace_id: str):
    try: return approve_policies(workspace_id)
    except ValueError as exc: raise HTTPException(404, str(exc))
@app.post('/api/data-workspace/{workspace_id}/use')
def activate_data_workspace(workspace_id: str):
    try: return use_data(workspace_id)
    except ValueError as exc: raise HTTPException(400, str(exc))
@app.post('/api/data-workspace/reset')
def reset_data_workspace(): return reset_data()
@app.get('/api/investigations')
def investigations(): return queue()
@app.get('/api/investigations/intelligence')
def investigation_intelligence(): return intelligence()
@app.get('/api/investigations/{po_number}')
def investigation_detail(po_number: str):
    result=detail(po_number)
    if not result: raise HTTPException(404,'Investigation not found')
    return result
@app.get('/api/policy-simulation')
def simulate_policy(threshold: float = 15):
    if threshold < 0 or threshold > 100: raise HTTPException(400,'Threshold must be between 0 and 100.')
    return policy_simulation(threshold)
@app.get('/api/data-boundary')
def knowledge_boundary(): return data_boundary()
@app.post('/api/chat',response_model=ChatResponse)
def chat(request:ChatRequest): return ask(request.question,request.clarification)
@app.get('/api/policies')
def get_policies(): return policies()
@app.get('/api/data-sources')
def sources():
    q=data_quality_report(); labels={'purchase_orders':'Purchase Orders','purchase_order_lines':'Purchase Order Lines','goods_receipts':'Goods Receipts','supplier_invoices':'Supplier Invoices','suppliers':'Suppliers','supplier_payments':'Supplier Payments'}
    workspace=active_workspace(); origin='Verified user data workspace' if workspace['mode']=='USER DATA' else 'Supplied procurement CSV'
    sources=[{'name':labels[t],'status':'Connected','records':q[t]['rows'],'source':origin} for t in CSV_TABLES if t in labels]
    sources += [{'name':'Policy Knowledge Base','status':'Indexed','records':len(policies()),'source':workspace['policy_mode']},{'name':'DuckDB','status':'Healthy','records':sum(q[t]['rows'] for t in CSV_TABLES),'source':workspace['mode']}]
    return {'sources':sources}
@app.get('/api/data-quality')
def data_quality(): return data_quality_report()
@app.get('/api/data-sources/{table_name}/schema')
def source_schema(table_name: str):
    if table_name not in CSV_TABLES: raise HTTPException(404, 'Unknown source table')
    con=connection()
    try:
        columns=con.execute(f"DESCRIBE src_{table_name}").fetchall()
        sample=con.execute(f"SELECT * FROM src_{table_name} LIMIT 3").fetchall()
        names=[c[0] for c in columns]
        return {'table':table_name,'row_count':con.execute(f'SELECT count(*) FROM src_{table_name}').fetchone()[0], 'columns':[{'name':c[0],'type':c[1],'nullable':c[2]} for c in columns], 'sample_rows':[dict(zip(names,row)) for row in sample]}
    finally: con.close()
@app.post('/api/import/google-csv')
def import_csv(request: CsvImportRequest):
    try: return {'status':'success', **import_google_csv(request.url)}
    except ValueError as exc: raise HTTPException(400, str(exc))
    except Exception: raise HTTPException(502, 'Google CSV could not be imported. Confirm it is publicly shared as CSV.')
@app.get('/api/exceptions')
def exceptions():
    con=connection(); cur=con.execute("SELECT * FROM reconciliation_records WHERE receipt_id IS NULL OR invoice_id IS NULL OR abs(coalesce(invoiced_amount,total_amount)-total_amount)>total_amount*.02 ORDER BY coalesce(invoiced_amount,total_amount) DESC LIMIT 50"); cols=[d[0] for d in cur.description]; rows=[evaluate_record(dict(zip(cols,x))) for x in cur.fetchall()]; con.close()
    for row in rows:
        row['type']=row['exception_type']; row['severity']=row['risk_level']; row['financial_impact']=abs(float((row.get('invoiced_amount') or row['total_amount'])-row['total_amount'])); row['why_it_matters']=f"Invoice variance is {abs(row['amount_variance_percent']):.1f}% against the 2% acceptable tolerance." if row['invoice_id'] else 'Missing invoice or receipt requires human review.'
    return rows
@app.get('/api/po/{po_number}')
def po_detail(po_number:str):
    con=connection(); q='SELECT * FROM reconciliation_records WHERE po_number=?'; cur=con.execute(q,[po_number]); cols=[d[0] for d in cur.description]; rows=[evaluate_record(dict(zip(cols,r))) for r in cur.fetchall()]
    if not rows: raise HTTPException(404,'PO not found')
    return rows
