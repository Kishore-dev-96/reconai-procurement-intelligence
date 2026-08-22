"""Single source for every dashboard and reconciliation metric."""
from .database import connection

def get_dashboard_metrics():
    con=connection()
    try:
        po=con.execute('select count(distinct po_id) from reconciliation_records').fetchone()[0]
        receipts=con.execute('select count(*) from src_goods_receipts').fetchone()[0]
        total,matched,unmatched,pending=con.execute("select count(*), count(*) filter(where invoice_status='matched'), count(*) filter(where invoice_status='unmatched'), count(*) filter(where invoice_status='pending') from receipts_invoices").fetchone()
        exception_count, exception_value=con.execute("select count(*),coalesce(sum(abs(coalesce(invoiced_amount,total_amount)-total_amount)),0) from reconciliation_records where receipt_id is null or invoice_id is null or abs(coalesce(invoiced_amount,total_amount)-total_amount)>total_amount*.02").fetchone()
        vendors=con.execute("select vendor,count(*) exception_count,sum(abs(coalesce(invoiced_amount,total_amount)-total_amount)) exception_value from reconciliation_records where receipt_id is null or invoice_id is null or abs(coalesce(invoiced_amount,total_amount)-total_amount)>total_amount*.02 group by vendor order by exception_value desc limit 3").fetchall()
    finally: con.close()
    rate=round(matched/total*100,1) if total else 0
    health='Healthy' if rate>=95 else ('Attention' if rate>=80 else 'Critical')
    return {'purchase_orders':po,'receipts':receipts,'reconciliation_records':total,'matched':matched,'unmatched':unmatched,'pending':pending,'exception_count':exception_count,'reconciliation_rate':rate,'reconciliation_health':health,'exception_value':float(exception_value),'top_risk_vendors':[{'vendor':v,'exception_count':c,'exception_value':float(x)} for v,c,x in vendors]}
