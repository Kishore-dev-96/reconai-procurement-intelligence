from typing import Any, Literal
from pydantic import BaseModel

class ChatRequest(BaseModel):
    question: str
    clarification: str | None = None

class CsvImportRequest(BaseModel):
    url: str

class ChatResponse(BaseModel):
    status: Literal['success', 'clarification', 'blocked', 'unanswerable', 'unsupported', 'error']
    answer: str
    classification: str
    sql: str | None = None
    rows: list[dict[str, Any]] = []
    total_rows: int = 0
    displayed_rows: int = 0
    sources: list[str] = []
    evidence: list[dict[str, Any]] = []
    policy_context: list[dict[str, Any]] = []
    execution_time_ms: int = 0
    grounded: bool = False
    trace: dict[str, Any] = {}
    clarification_options: list[str] = []
    explainability: dict[str, Any] = {}

    # ── Explainable Investigation Console fields ──────────────────────────────
    # Structured evidence cards: [{source, record_id, value, relationship}]
    evidence_items: list[dict[str, Any]] = []
    # Structured policy citation: {policy_id, name, version, source, rule}
    policy_citation: dict[str, Any] | None = None
    # Retrieval status label for the policy RAG
    retrieval_status: str = ''
    # Plain-English explanation of how ReconAI found the answer
    query_explanation: str = ''
    # Explicit data-limitation statements
    limitations: list[str] = []
    # Contextual follow-up question suggestions
    follow_up_questions: list[str] = []
    # Rich clarification options: [{label, description, clarification_value}]
    ambiguity_options: list[dict[str, Any]] = []
