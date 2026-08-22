from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / 'data' / 'reconai.duckdb'
SOURCE_DIR = ROOT / 'data' / 'procurement'
CSV_TABLES = ('companies','suppliers','purchase_orders','purchase_order_lines','goods_receipts','supplier_invoices','supplier_payments')
_ACTIVE_DB_PATH = DB_PATH
_ACTIVE_MODE = 'DEFAULT DATA'
_ACTIVE_SESSION: dict = {}

def connection(): return duckdb.connect(str(_ACTIVE_DB_PATH))

def active_context() -> dict:
    """The currently selected database is process-local and never merges sources."""
    return {'mode': _ACTIVE_MODE, 'session': dict(_ACTIVE_SESSION), 'database': str(_ACTIVE_DB_PATH)}

def activate_default() -> None:
    global _ACTIVE_DB_PATH, _ACTIVE_MODE, _ACTIVE_SESSION
    _ACTIVE_DB_PATH, _ACTIVE_MODE, _ACTIVE_SESSION = DB_PATH, 'DEFAULT DATA', {}

def activate_user_session(session: dict) -> None:
    global _ACTIVE_DB_PATH, _ACTIVE_MODE, _ACTIVE_SESSION
    _ACTIVE_DB_PATH = Path(session['database_path'])
    _ACTIVE_MODE, _ACTIVE_SESSION = 'USER DATA', dict(session)

def _build_reconciliation_layer(con):
    """Build only from the active database's own raw source tables."""
    con.execute('''CREATE TABLE reconciliation_records AS SELECT po.id po_id,po.po_number,s.name vendor,l.description item,l.quantity quantity_ordered,l.unit_cost unit_price,po.total_amount,po.order_date,po.expected_date,po.status po_status,gr.id receipt_id,gr.receipt_date,si.id invoice_id,si.invoice_number,si.invoice_date,si.total_amount invoiced_amount,si.amount_paid,si.status invoice_status,sp.id payment_id,sp.payment_date,sp.amount payment_amount FROM src_purchase_orders po JOIN src_suppliers s ON s.id=po.supplier_id LEFT JOIN src_purchase_order_lines l ON l.order_id=po.id LEFT JOIN src_goods_receipts gr ON gr.po_id=po.id LEFT JOIN src_supplier_invoices si ON si.po_id=po.id LEFT JOIN src_supplier_payments sp ON sp.supplier_invoice_id=si.id''')
    con.execute('''CREATE TABLE receipts_invoices AS SELECT receipt_id,po_number,CAST(NULL AS INTEGER) quantity_received,invoiced_amount,receipt_date,CASE WHEN receipt_id IS NULL THEN 'unmatched' WHEN invoice_id IS NULL THEN 'pending' WHEN invoice_status='paid' AND abs(invoiced_amount-total_amount) <= total_amount*.02 THEN 'matched' ELSE 'pending' END invoice_status FROM reconciliation_records''')
    con.execute('''CREATE TABLE purchase_orders AS SELECT po_number,vendor,item,quantity_ordered,unit_price,total_amount,order_date FROM reconciliation_records''')

def initialize():
    missing=[name for name in CSV_TABLES if not (SOURCE_DIR/f'{name}.csv').exists()]
    if missing: raise RuntimeError(f'ReconAI source files missing: {", ".join(missing)}')
    con=connection()
    try:
        exists=con.execute("select count(*) from information_schema.tables where table_name='ingestion_metadata'").fetchone()[0]
        if exists and con.execute("select count(*) from ingestion_metadata where dataset='supplied_procurement_csv_v1'").fetchone()[0]: return
        for name in ('reconciliation_records','receipts_invoices','purchase_orders',*[f'src_{x}' for x in CSV_TABLES],'ingestion_metadata'): con.execute(f'DROP TABLE IF EXISTS {name}')
        for name in CSV_TABLES:
            path=(SOURCE_DIR/f'{name}.csv').as_posix().replace("'", "''")
            con.execute(f"CREATE TABLE src_{name} AS SELECT * FROM read_csv_auto('{path}', header=true)")
        _build_reconciliation_layer(con)
        con.execute('CREATE TABLE ingestion_metadata(dataset TEXT, loaded_at TIMESTAMP, note TEXT)')
        con.execute("INSERT INTO ingestion_metadata VALUES ('supplied_procurement_csv_v1', current_timestamp, 'User-provided procurement CSVs')")
    finally: con.close()
