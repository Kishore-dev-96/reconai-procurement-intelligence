import csv
import io
from datetime import date
from decimal import Decimal
from urllib.parse import urlparse
from urllib.request import urlopen
from .database import connection

REQUIRED = {'po_number','vendor','item','quantity_ordered','unit_price','total_amount','order_date','receipt_id','quantity_received','invoiced_amount','receipt_date','invoice_status'}

def import_google_csv(url: str) -> dict:
    """Imports one combined PO/receipt CSV only from a public Google HTTPS export."""
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.hostname or not (parsed.hostname.endswith('google.com') or parsed.hostname.endswith('googleusercontent.com')):
        raise ValueError('Only public HTTPS Google Sheets CSV export URLs are allowed.')
    with urlopen(url, timeout=15) as response:
        content = response.read().decode('utf-8-sig')
    rows = list(csv.DictReader(io.StringIO(content)))
    if not rows or not REQUIRED.issubset(set(rows[0])):
        missing = ', '.join(sorted(REQUIRED - set(rows[0] if rows else [])))
        raise ValueError(f'CSV must be a combined reconciliation export. Missing columns: {missing}')
    pos, receipts = {}, {}
    for r in rows:
        status = r['invoice_status'].lower()
        if status not in {'matched','unmatched','pending'}: raise ValueError('invoice_status must be matched, unmatched, or pending.')
        pos[r['po_number']] = (r['po_number'],r['vendor'],r['item'],int(r['quantity_ordered']),Decimal(r['unit_price']),Decimal(r['total_amount']),date.fromisoformat(r['order_date']))
        receipts[r['receipt_id']] = (r['receipt_id'],r['po_number'],int(r['quantity_received']),Decimal(r['invoiced_amount']),date.fromisoformat(r['receipt_date']),status)
    con = connection()
    try:
        con.execute('BEGIN TRANSACTION')
        con.execute('DELETE FROM receipts_invoices'); con.execute('DELETE FROM purchase_orders')
        con.executemany('INSERT INTO purchase_orders VALUES (?,?,?,?,?,?,?)', list(pos.values()))
        con.executemany('INSERT INTO receipts_invoices VALUES (?,?,?,?,?,?)', list(receipts.values()))
        con.execute('COMMIT')
    except Exception:
        con.execute('ROLLBACK'); raise
    finally: con.close()
    return {'purchase_orders':len(pos),'receipts_invoices':len(receipts),'source':'Public Google Sheets CSV export'}
