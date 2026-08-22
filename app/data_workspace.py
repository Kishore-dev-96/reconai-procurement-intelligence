"""Controlled, local-only user data workspaces.

Uploaded content is staged as untrusted files.  Only verified, explicitly-used
workspaces receive their own DuckDB database.  The permanent supplied database
is never modified or queried together with a user workspace.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .database import CSV_TABLES, ROOT, _build_reconciliation_layer, activate_default, activate_user_session

WORK_ROOT = ROOT / 'work' / 'data_sessions'
MAX_FILES = 10
MAX_BYTES = 20 * 1024 * 1024

# Canonical requirements and tolerant aliases make role detection semantic rather
# than filename-based.  Unknown fields are reported but never used as SQL.
SCHEMAS = {
    'suppliers': {'label': 'Suppliers', 'required': {'id': ('id', 'supplier_id', 'vendor_id'), 'name': ('name', 'supplier_name', 'vendor', 'vendor_name')}},
    'purchase_orders': {'label': 'Purchase Orders', 'required': {'id': ('id', 'order_id', 'po_id'), 'po_number': ('po_number', 'purchase_order_number', 'order_number'), 'supplier_id': ('supplier_id', 'vendor_id'), 'total_amount': ('total_amount', 'order_amount', 'po_amount', 'amount'), 'order_date': ('order_date', 'po_date', 'purchase_order_date')}},
    'purchase_order_lines': {'label': 'Purchase Order Lines', 'required': {'id': ('id', 'line_id'), 'order_id': ('order_id', 'po_id', 'purchase_order_id'), 'description': ('description', 'item', 'item_description'), 'quantity': ('quantity', 'ordered_quantity', 'qty'), 'unit_cost': ('unit_cost', 'unit_price', 'price')}},
    'goods_receipts': {'label': 'Goods Receipts', 'required': {'id': ('id', 'receipt_id', 'goods_receipt_id'), 'po_id': ('po_id', 'order_id', 'purchase_order_id'), 'receipt_date': ('receipt_date', 'received_date', 'goods_receipt_date')}},
    'supplier_invoices': {'label': 'Supplier Invoices', 'required': {'id': ('id', 'invoice_id'), 'po_id': ('po_id', 'order_id', 'purchase_order_id'), 'invoice_number': ('invoice_number', 'invoice_no', 'number'), 'invoice_date': ('invoice_date', 'date'), 'total_amount': ('total_amount', 'invoice_amount', 'amount'), 'status': ('status', 'invoice_status')}},
    'supplier_payments': {'label': 'Supplier Payments', 'required': {'id': ('id', 'payment_id'), 'supplier_invoice_id': ('supplier_invoice_id', 'invoice_id'), 'payment_date': ('payment_date', 'paid_date', 'date'), 'amount': ('amount', 'payment_amount', 'paid_amount')}},
}

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _slug(value: str) -> str:
    return re.sub(r'[^a-z0-9_]+', '_', value.strip().lower().replace(' ', '_')).strip('_')

def _workspace_path(workspace_id: str) -> Path:
    if not re.fullmatch(r'[a-f0-9-]{36}', workspace_id):
        raise ValueError('Invalid workspace identifier.')
    return WORK_ROOT / workspace_id

def _manifest_path(workspace_id: str) -> Path:
    return _workspace_path(workspace_id) / 'manifest.json'

def _load(workspace_id: str) -> dict:
    path = _manifest_path(workspace_id)
    if not path.exists():
        raise ValueError('Data workspace not found.')
    return json.loads(path.read_text(encoding='utf-8'))

def _save(manifest: dict) -> None:
    path = _manifest_path(manifest['id']); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')

def create_workspace() -> dict:
    workspace_id = str(uuid.uuid4()); (_workspace_path(workspace_id) / 'files').mkdir(parents=True, exist_ok=True)
    manifest = {'id': workspace_id, 'created_at': _now(), 'files': [], 'policies': [], 'verified': False, 'policy_reviewed': False, 'active': False}
    _save(manifest); return manifest

def stage_csvs(workspace_id: str | None, uploads) -> dict:
    manifest = _load(workspace_id) if workspace_id else create_workspace()
    if len(manifest['files']) + len(uploads) > MAX_FILES:
        raise ValueError('Maximum 10 CSV files per workspace.')
    staged = []
    for upload in uploads:
        name = Path(upload.filename or '').name
        if not name.lower().endswith('.csv'):
            raise ValueError(f'{name or "File"}: only CSV files are accepted.')
        raw = upload.file.read()
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError(f'{name}: file is empty or exceeds 20 MB.')
        try: raw.decode('utf-8-sig')
        except UnicodeDecodeError: raise ValueError(f'{name}: UTF-8 CSV encoding is required.')
        stored = f'{uuid.uuid4().hex}_{name}'
        (_workspace_path(manifest['id']) / 'files' / stored).write_bytes(raw)
        record = {'filename': name, 'stored_name': stored, 'size': len(raw), 'status': 'UPLOADED'}
        manifest['files'].append(record); staged.append(record)
    manifest['verified'] = False; _save(manifest)
    return {'workspace_id': manifest['id'], 'files': staged, 'file_count': len(manifest['files']), 'maximum_files': MAX_FILES}

def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    text = path.read_text(encoding='utf-8-sig')
    reader = csv.DictReader(text.splitlines())
    if not reader.fieldnames: raise ValueError('CSV header is missing.')
    rows = list(reader)
    if not rows: raise ValueError('CSV has no data rows.')
    return list(reader.fieldnames), rows

def _detect(headers: list[str]) -> tuple[str | None, dict, list[str]]:
    normalized = {_slug(h): h for h in headers}; matches = []
    for role, spec in SCHEMAS.items():
        mapping = {}
        for canonical, aliases in spec['required'].items():
            actual = next((normalized[a] for a in aliases if a in normalized), None)
            if actual: mapping[canonical] = actual
        matches.append((len(mapping), role, mapping))
    score, role, mapping = max(matches, key=lambda item: item[0])
    missing = [key for key in SCHEMAS[role]['required'] if key not in mapping]
    # A role must have all required semantic fields; close matches remain blocked.
    return (role if not missing else None), mapping, missing

def _is_numeric(value: str) -> bool:
    try: float(value.replace(',', '').replace('$', '')); return True
    except (ValueError, AttributeError): return False

def _verify_file(workspace_id: str, record: dict) -> dict:
    path = _workspace_path(workspace_id) / 'files' / record['stored_name']
    try: headers, rows = _read_csv(path)
    except ValueError as exc:
        return {**record, 'detected_type': 'Unknown', 'rows': 0, 'columns': 0, 'schema_status': 'BLOCKED', 'relationship_status': 'Not assessed', 'warnings': [], 'errors': [str(exc)], 'status': 'BLOCKED'}
    role, mapping, missing = _detect(headers)
    errors, warnings = [], []
    if not role:
        errors.append('Required procurement fields not detected.')
        status, detected, relationship = 'BLOCKED', 'Unknown', 'Not assessed'
    else:
        detected = SCHEMAS[role]['label']; status = 'READY'
        relationships = {'purchase_orders': 'Supplier relationship detected', 'purchase_order_lines': 'Purchase-order relationship detected', 'goods_receipts': 'Purchase-order relationship detected', 'supplier_invoices': 'Purchase-order relationship detected', 'supplier_payments': 'Invoice relationship detected', 'suppliers': 'Supplier identifier detected'}
        relationship = relationships[role]
        id_col = mapping.get('id'); ids = [str(r.get(id_col, '')).strip() for r in rows]
        if len(ids) != len(set(ids)):
            errors.append('Duplicate identifiers detected.'); status = 'BLOCKED'
        for canonical in ('total_amount', 'amount', 'unit_cost', 'quantity'):
            if canonical in mapping and any(v and not _is_numeric(v) for v in (r.get(mapping[canonical], '') for r in rows)):
                errors.append(f'{canonical} contains invalid numeric values.'); status = 'BLOCKED'
        for canonical in ('order_date', 'receipt_date', 'invoice_date', 'payment_date'):
            if canonical in mapping and any(v and not re.match(r'^\d{4}-\d{2}-\d{2}', v.strip()) for v in (r.get(mapping[canonical], '') for r in rows) if v):
                warnings.append(f'{canonical} includes non-ISO date values.')
        nulls = sum(1 for r in rows for h in headers if not str(r.get(h, '')).strip())
        if nulls: warnings.append(f'{nulls} null or blank values detected.')
        unknown = [h for h in headers if h not in mapping.values()]
        if unknown: warnings.append(f'{len(unknown)} additional column(s) retained as unsupported metadata.')
    return {**record, 'detected_type': detected, 'role': role, 'mapping': mapping, 'rows': len(rows), 'columns': len(headers), 'schema_status': 'Compatible' if status == 'READY' else 'Blocked', 'relationship_status': relationship, 'warnings': warnings, 'errors': errors, 'status': status}

def verify(workspace_id: str) -> dict:
    manifest = _load(workspace_id); verified = [_verify_file(workspace_id, item) for item in manifest['files']]
    roles = [x.get('role') for x in verified if x['status'] == 'READY']
    relationship_count = sum(1 for x in verified if x['status'] == 'READY' and x['role'] != 'suppliers')
    manifest['files'] = verified; manifest['verified'] = any(x['status'] == 'READY' for x in verified); _save(manifest)
    return {'workspace_id': workspace_id, 'files': verified, 'summary': {'files_uploaded': len(verified), 'valid_sources': sum(x['status'] == 'READY' for x in verified), 'warnings': sum(len(x['warnings']) for x in verified), 'blocked_files': sum(x['status'] == 'BLOCKED' for x in verified), 'relationships_detected': relationship_count, 'roles': roles}}

def stage_policies(workspace_id: str, uploads) -> dict:
    manifest = _load(workspace_id); policy_dir = _workspace_path(workspace_id) / 'policies'; policy_dir.mkdir(exist_ok=True)
    result=[]
    for upload in uploads:
        name=Path(upload.filename or '').name; ext=Path(name).suffix.lower()
        if ext not in {'.txt', '.md'}: raise ValueError(f'{name}: supported policy formats are .txt and .md.')
        raw=upload.file.read()
        if not raw or len(raw)>MAX_BYTES: raise ValueError(f'{name}: file is empty or exceeds 20 MB.')
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError: raise ValueError(f'{name}: UTF-8 encoding is required.')
        policy_id=(re.search(r'(?:policy\s*id|id)\s*[:#]\s*([^\n]+)',text,re.I) or [None, 'Not detected'])[1].strip()
        version=(re.search(r'\bv?\d+(?:\.\d+)+\b',text,re.I) or [None, 'Not detected'])[0]
        rules=[line.strip('-*• ').strip() for line in text.splitlines() if re.search(r'\b(escalat|review|approv|reject|must|shall|if)\b|[<>]=?\s*\d+\s*%',line,re.I)]
        stored=f'{uuid.uuid4().hex}_{name}'; (policy_dir/stored).write_text(text,encoding='utf-8')
        item={'filename':name,'stored_name':stored,'name':Path(name).stem.replace('_',' ').title(),'policy_id':policy_id,'version':version,'rules_detected':rules[:20],'status':'PENDING REVIEW','source':'User policy upload'}
        manifest['policies'].append(item); result.append(item)
    manifest['policy_reviewed']=False; _save(manifest); return {'workspace_id':workspace_id,'policies':result}

def approve_policies(workspace_id: str) -> dict:
    manifest=_load(workspace_id)
    for policy in manifest['policies']: policy['status']='APPROVED'
    manifest['policy_reviewed']=True; _save(manifest); return {'workspace_id':workspace_id,'policies':manifest['policies']}

def _empty_from_default(con, table: str) -> None:
    default = (ROOT / 'data' / 'reconai.duckdb').as_posix().replace("'", "''")
    con.execute(f"ATTACH '{default}' AS supplied (READ_ONLY)")
    try: con.execute(f'CREATE TABLE src_{table} AS SELECT * FROM supplied.src_{table} WHERE FALSE')
    finally: con.execute('DETACH supplied')

def use_data(workspace_id: str) -> dict:
    manifest=_load(workspace_id)
    if not manifest.get('verified'): raise ValueError('Verify at least one compatible source before using this data.')
    session_dir=_workspace_path(workspace_id); db_path=session_dir/'workspace.duckdb'
    if db_path.exists(): db_path.unlink()
    con=duckdb.connect(str(db_path))
    try:
        ready=[item for item in manifest['files'] if item.get('status')=='READY']
        for table in CSV_TABLES:
            item=next((x for x in ready if x.get('role')==table),None)
            if not item:
                _empty_from_default(con,table); continue
            file_path=(session_dir/'files'/item['stored_name']).as_posix().replace("'", "''")
            # Map semantic aliases to the canonical raw-table shape; additional
            # fields deliberately stay out of queryable tables.
            default=(ROOT/'data'/'reconai.duckdb').as_posix().replace("'", "''")
            con.execute(f"ATTACH '{default}' AS supplied (READ_ONLY)")
            try:
                columns=[r[0] for r in con.execute(f'DESCRIBE supplied.src_{table}').fetchall()]
                src_columns={_slug(h): h for h in csv.DictReader((session_dir/'files'/item['stored_name']).read_text(encoding='utf-8-sig').splitlines()).fieldnames or []}
                select=[]
                for col in columns:
                    incoming=item['mapping'].get(col) or src_columns.get(col)
                    if incoming: select.append(f'raw."{incoming.replace(chr(34), chr(34)*2)}" AS "{col}"')
                    else: select.append(f'CAST(NULL AS {"VARCHAR"}) AS "{col}"')
                con.execute(f"CREATE TABLE src_{table} AS SELECT {', '.join(select)} FROM read_csv_auto('{file_path}', header=true) raw")
            finally: con.execute('DETACH supplied')
        _build_reconciliation_layer(con)
        con.execute('CREATE TABLE ingestion_metadata(dataset TEXT, loaded_at TIMESTAMP, note TEXT)')
        con.execute("INSERT INTO ingestion_metadata VALUES (?, current_timestamp, ?)",[f'user_session_{workspace_id}', 'Verified user-provided CSV workspace'])
    finally: con.close()
    manifest.update({'active':True,'database_path':str(db_path),'activated_at':_now(),'data_mode':'USER DATA'})
    _save(manifest); activate_user_session(manifest)
    return active_workspace()

def active_workspace() -> dict:
    # Database mode is authoritative.  Only approved user policies are added.
    from .database import active_context
    ctx=active_context(); session=ctx['session']
    return {'mode':ctx['mode'],'session_id':session.get('id'),'files':len([x for x in session.get('files',[]) if x.get('status')=='READY']),'records':sum(x.get('rows',0) for x in session.get('files',[]) if x.get('status')=='READY'),'policy_mode':'System + User Policies' if session.get('policies') else 'System Policies','user_policies':[p for p in session.get('policies',[]) if p.get('status')=='APPROVED']}

def reset_data() -> dict:
    activate_default(); return active_workspace()

def user_policies() -> list[dict]:
    return active_workspace()['user_policies']
