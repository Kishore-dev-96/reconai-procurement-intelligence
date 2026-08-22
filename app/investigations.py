"""Deterministic investigation artefacts derived from supplied data and policy."""
from .database import connection
from .reconciliation import evaluate_record

TOLERANCE_SOURCE='02_tolerance_policy.txt'
TOLERANCE_POLICY={'id':'POL-TOL-001','name':'Price and Quantity Tolerance Policy','version':'1.0','source':TOLERANCE_SOURCE,
                  'price_rule':'Over 10% price variance: escalation required. Over 2% to 10%: manual review. Up to 2%: acceptable.'}

def _rows(sql, params=()):
    con=connection()
    try:
        cur=con.execute(sql, params); cols=[d[0] for d in cur.description]
        return [evaluate_record(dict(zip(cols,row))) for row in cur.fetchall()]
    finally: con.close()

def _impact(row): return abs(float((row.get('invoiced_amount') or row.get('total_amount') or 0)-float(row.get('total_amount') or 0)))

def queue(limit=25):
    records=_rows("""SELECT * FROM reconciliation_records
        WHERE receipt_id IS NULL OR invoice_id IS NULL OR abs(coalesce(invoiced_amount,total_amount)-total_amount)>total_amount*.02
        ORDER BY CASE WHEN receipt_id IS NULL OR abs(coalesce(invoiced_amount,total_amount)-total_amount)>total_amount*.10 THEN 1 ELSE 0 END DESC,
                 abs(coalesce(invoiced_amount,total_amount)-total_amount) DESC, total_amount DESC LIMIT ?""", [limit])
    out=[]
    for r in records:
        impact=_impact(r); policy_status=('ESCALATION REQUIRED' if r['policy_evaluation']['decision']=='ESCALATE' else
                    'HUMAN REVIEW' if r['exception_type']!='MATCHED' else 'NO ACTION')
        reason=('Price variance exceeds the 10% escalation threshold.' if r['exception_type']=='PRICE_VARIANCE' else
                'No corresponding goods receipt is linked to this purchase order.' if r['exception_type']=='MISSING_RECEIPT' else
                'The invoice or receipt relationship needs human review.')
        out.append({**r,'financial_impact':impact,'priority':r['risk_level'],'policy_status':policy_status,'reason':reason,
                    'risk_explanation':reason,'policy':TOLERANCE_POLICY if r['exception_type']=='PRICE_VARIANCE' else None})
    return out

def detail(po_number):
    records=_rows('SELECT * FROM reconciliation_records WHERE po_number=?',[po_number])
    if not records: return None
    r=records[0]; impact=_impact(r); actual=abs(float(r['amount_variance_percent']))
    if r['exception_type']=='PRICE_VARIANCE': rule='Price variance above 10% requires escalation.'
    elif r['exception_type']=='MISSING_RECEIPT': rule='A missing goods receipt is a critical exception when three-way match is required.'
    else: rule='The transaction relationship requires human review.'
    graph=[
        {'kind':'PURCHASE ORDER','source':'DuckDB: purchase_orders','identifier':r['po_number'],'value':f"PO amount ${float(r['total_amount']):,.2f}"},
        {'kind':'INVOICE','source':'DuckDB: supplier_invoices','identifier':r.get('invoice_number') or 'No linked invoice','value':f"Invoice amount ${float(r.get('invoiced_amount') or 0):,.2f}" if r.get('invoice_id') else 'No linked invoice'},
        {'kind':'RECEIPT','source':'DuckDB: goods_receipts','identifier':r.get('receipt_id') or 'No linked receipt','value':'Receipt relationship present' if r.get('receipt_id') else 'No linked goods receipt'},
        {'kind':'POLICY','source':TOLERANCE_SOURCE,'identifier':TOLERANCE_POLICY['id'],'value':rule},
        {'kind':'DECISION','source':'Deterministic reconciliation engine','identifier':r['policy_evaluation']['decision'],'value':r['recommended_next_step']},
    ]
    return {**r,'financial_impact':impact,'why_this_is_an_exception':{'invoice_amount':r.get('invoiced_amount'),'po_amount':r.get('total_amount'),'calculated_price_variance_percent':actual,
            'policy':TOLERANCE_POLICY,'rule':rule,'decision':r['policy_evaluation']['decision'],'evidence':graph,'risk_explanation':r['recommended_next_step']},'evidence_graph':graph}

def intelligence():
    items=queue(1000)
    high=[x for x in items if x['priority']=='HIGH']; amounts=[x['financial_impact'] for x in items]
    by_type={}
    by_vendor={}
    for x in items:
        by_type[x['exception_type']]=by_type.get(x['exception_type'],0)+1
        v=by_vendor.setdefault(x['vendor'],{'supplier':x['vendor'],'exception_count':0,'affected_value':0.0})
        v['exception_count']+=1; v['affected_value']+=x['financial_impact']
    return {'total_exceptions':len(items),'affected_financial_value':sum(amounts),'high_risk_exceptions':len(high),
            'exception_types':[{'type':k,'count':v} for k,v in sorted(by_type.items())],
            'top_suppliers':sorted(by_vendor.values(),key=lambda x:(x['affected_value'],x['exception_count']),reverse=True)[:5],
            'largest_exception':max(items,key=lambda x:x['financial_impact']) if items else None,
            'largest_supported_price_variance_percent':max((abs(x['amount_variance_percent']) for x in items if x.get('invoice_id')),default=None),
            'quantity_metrics_supported':False}

def policy_simulation(threshold):
    threshold=float(threshold)
    con=connection()
    try:
        current=con.execute("SELECT count(*) FROM reconciliation_records WHERE invoice_id IS NOT NULL AND total_amount<>0 AND abs(invoiced_amount-total_amount)/total_amount > .10").fetchone()[0]
        proposed=con.execute("SELECT count(*) FROM reconciliation_records WHERE invoice_id IS NOT NULL AND total_amount<>0 AND abs(invoiced_amount-total_amount)/total_amount > ?",[threshold/100]).fetchone()[0]
    finally: con.close()
    return {'demo':True,'current_threshold_percent':10,'proposed_threshold_percent':threshold,'current_escalations':current,'proposed_escalations':proposed,
            'moved_to_manual_review':max(current-proposed,0),'note':'Read-only simulation against supplied data. It does not modify the active policy.'}

def data_boundary():
    return {'known':['PO amount','Invoice amount','Supplier','Receipt existence','Payment relationship','Purchase-order line quantity'],
            'cannot_verify':['Received quantity','Invoiced quantity'],
            'message':'ReconAI will not infer received quantity or invoiced quantity because those fields are absent from the supplied sources.'}
