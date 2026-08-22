"""Planner owns workflow selection; answer formatting never chooses data sources."""
from dataclasses import asdict, dataclass
from typing import Literal

Intent = Literal['DATA_QUERY', 'POLICY_QUERY', 'DATA_PLUS_POLICY', 'AMBIGUOUS', 'UNANSWERABLE']

@dataclass(frozen=True)
class QueryPlan:
    intent: Intent
    entities: list[str]
    requires_sql: bool
    requires_policy: bool
    ambiguity: bool
    data_requirements: list[str]
    policy_requirements: list[str]
    operations: list[str]

    def payload(self): return asdict(self)

def build_plan(question: str, classification: Intent) -> QueryPlan:
    transactional = ['po_number', 'vendor', 'quantity_ordered', 'total_amount', 'invoiced_amount', 'invoice_status', 'receipt_id', 'invoice_id']
    policies = ['tolerance_policy', 'escalation_rules'] if classification == 'DATA_PLUS_POLICY' else []
    return QueryPlan(
        intent=classification,
        entities=['purchase_orders', 'receipts_invoices'] if classification in ('DATA_QUERY','DATA_PLUS_POLICY') else [],
        requires_sql=classification in ('DATA_QUERY','DATA_PLUS_POLICY'),
        requires_policy=classification in ('POLICY_QUERY','DATA_PLUS_POLICY'),
        ambiguity=classification == 'AMBIGUOUS',
        data_requirements=transactional if classification in ('DATA_QUERY','DATA_PLUS_POLICY') else [],
        policy_requirements=policies or (['reconciliation_policy'] if classification == 'POLICY_QUERY' else []),
        operations=(['analyze_question','build_execution_plan'] + (['generate_sql','validate_sql','execute_sql'] if classification in ('DATA_QUERY','DATA_PLUS_POLICY') else []) + (['retrieve_policy'] if classification in ('POLICY_QUERY','DATA_PLUS_POLICY') else []) + ['generate_grounded_answer'])
    )
