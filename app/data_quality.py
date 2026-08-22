from .database import connection, CSV_TABLES

def report():
    con=connection(); result={}
    try:
        for table in CSV_TABLES: result[table]={'rows':con.execute(f'SELECT count(*) FROM src_{table}').fetchone()[0],'invalid_records':0}
        result['orphan_goods_receipts']=con.execute('SELECT count(*) FROM src_goods_receipts g LEFT JOIN src_purchase_orders p ON g.po_id=p.id WHERE p.id IS NULL').fetchone()[0]
        result['orphan_invoices']=con.execute('SELECT count(*) FROM src_supplier_invoices i LEFT JOIN src_purchase_orders p ON i.po_id=p.id WHERE p.id IS NULL').fetchone()[0]
        result['orphan_payments']=con.execute('SELECT count(*) FROM src_supplier_payments p LEFT JOIN src_supplier_invoices i ON p.supplier_invoice_id=i.id WHERE i.id IS NULL').fetchone()[0]
        result['missing_receipts']=con.execute('SELECT count(*) FROM src_purchase_orders p LEFT JOIN src_goods_receipts g ON g.po_id=p.id WHERE g.id IS NULL').fetchone()[0]
        result['missing_invoices']=con.execute('SELECT count(*) FROM src_purchase_orders p LEFT JOIN src_supplier_invoices i ON i.po_id=p.id WHERE i.id IS NULL').fetchone()[0]
    finally: con.close()
    return result
