def evaluate_record(row: dict) -> dict:
    po=float(row.get('total_amount',0) or 0); invoice=float(row.get('invoiced_amount',0) or 0)
    ordered=int(row.get('quantity_ordered',0) or 0); received=row.get('quantity_received')
    amount_variance=invoice-po; quantity_variance=None
    amount_pct=round(amount_variance/po*100,2) if po else 0; quantity_pct=None
    status=row.get('invoice_status','')
    if abs(amount_pct)>10: exception_type='PRICE_VARIANCE'; risk='HIGH'; decision='ESCALATE'; next_step='Escalate to procurement review: price variance exceeds the 10% policy threshold.'
    elif row.get('receipt_id') is None: exception_type='MISSING_RECEIPT'; risk='HIGH'; decision='HUMAN_REVIEW'; next_step='Obtain or investigate the missing goods receipt.'
    elif row.get('invoice_id') is None or status=='pending': exception_type='PENDING_INVOICE'; risk='MEDIUM'; decision='REVIEW'; next_step='Review the pending or missing invoice before reconciliation close.'
    elif status=='unmatched': exception_type='UNMATCHED_RECEIPT'; risk='MEDIUM'; decision='REVIEW'; next_step='Match the receipt and invoice to the purchase order.'
    else: exception_type='MATCHED'; risk='LOW'; decision='NO_ACTION'; next_step='No action required.'
    return {**row,'quantity_variance':quantity_variance,'amount_variance':amount_variance,'amount_variance_percent':amount_pct,'quantity_variance_percent':quantity_pct,'exception_type':exception_type,'risk_level':risk,'policy_evaluation':{'rule':'price_variance_escalation','threshold':10,'actual':abs(amount_pct),'decision':decision},'recommended_next_step':next_step}
