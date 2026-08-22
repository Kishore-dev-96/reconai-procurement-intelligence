import re

ALLOWED_TABLES = {'purchase_orders','receipts_invoices','reconciliation_records'}
ALLOWED_COLUMNS = {'po_number','vendor','item','quantity_ordered','unit_price','total_amount','order_date','receipt_id','receipt_date','invoice_id','invoice_number','invoice_date','invoiced_amount','invoice_status','amount_paid','payment_id','payment_date','amount_variance','discrepancy','purchase_order_value','record_count','total_unmatched_value'}
FORBIDDEN = r'\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|copy|attach|pragma)\b'
DANGEROUS_FUNCTIONS = r'\b(read_csv|read_parquet|read_json|read_blob|httpfs|http_get|load_extension|install|pg_sleep|generate_series|glob)\s*\('

def validate_sql(sql: str) -> tuple[bool,str]:
    normalized = sql.strip().lower()
    if not normalized.startswith('select'): return False, 'Only SELECT queries are permitted.'
    if ';' in normalized.rstrip(';') or '--' in normalized or '/*' in normalized: return False, 'Multiple statements or comments are not permitted.'
    if re.search(FORBIDDEN, normalized): return False, 'Write operations are not permitted.'
    if re.search(DANGEROUS_FUNCTIONS, normalized): return False, 'External access or dangerous functions are not permitted.'
    if re.search(r'\b[a-z_]+\.[a-z_]+\.[a-z_]+\b', normalized): return False, 'External schemas are not permitted.'
    tables = re.findall(r'\b(?:from|join)\s+([a-z_]+)', normalized)
    if any(t not in ALLOWED_TABLES for t in tables): return False, 'Query references an unapproved table.'
    # Strip literal values first; all remaining identifiers must be known SQL words,
    # table aliases, or schema columns. This prevents an LLM from probing columns.
    identifiers = re.sub(r"'[^']*'", "", normalized)
    for token in re.findall(r'\b([a-z_]+)\b', identifiers):
        if token in {'select','from','join','on','where','and','or','as','case','when','then','else','end','is','null','not','in','between','desc','asc','order','by','group','having','limit','sum','avg','count','max','min','abs','coalesce','cast','decimal','like','interval','current_date','true','false'}: continue
        if token in ALLOWED_TABLES or token in ALLOWED_COLUMNS or token in {'p','r'}: continue
        if token.isdigit(): continue
        return False, f'Query references an unapproved column or identifier: {token}.'
    return True, 'Read-only query validated.'
