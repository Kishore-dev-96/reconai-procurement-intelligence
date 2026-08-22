from pathlib import Path
import re

POLICY_DIR = Path(__file__).resolve().parents[1] / 'knowledge' / 'policies'

# ── Keyword map: policy filename → priority trigger phrases ─────────────────
_POLICY_KEYWORDS: dict[str, list[str]] = {
    '01_three_way_matching_policy.txt': [
        'three way', 'three-way', '3-way', 'matching policy', 'three way match',
        'receipt match', 'invoice match', 'po match',
    ],
    '02_tolerance_policy.txt': [
        'price variance', 'tolerance', 'threshold', 'escalat', 'percent',
        'variance percent', 'acceptable', 'manual review', 'price difference',
        '10%', '2%', 'invoice amount', 'po amount',
    ],
    '03_escalation_and_approval_policy.txt': [
        'escalat', 'approval', 'approve', 'escalation path', 'escalation rule',
        'who approves', 'who reviews', 'approval threshold',
    ],
    '04_receipt_and_delivery_policy.txt': [
        'receipt', 'delivery', 'goods receipt', 'missing receipt', 'no receipt',
        'received', 'delivery policy', 'receipt policy',
    ],
    '05_reconciliation_definitions.txt': [
        'definition', 'what is', 'what does', 'meaning', 'reconciliation',
        'what is a po', 'what is an invoice',
    ],
    '06_ai_grounding_and_trust_policy.txt': [
        'ai grounding', 'trust policy', 'grounding', 'hallucination',
        'fabricat', 'confidence', 'evidence policy',
    ],
}

# ── Parse structured header fields from policy text ─────────────────────────
def _parse_header(text: str) -> dict:
    """Extract Policy ID, Name, Version from the header section of a policy file."""
    meta: dict = {}
    for line in text.splitlines()[:15]:
        line = line.strip()
        m = re.match(r'Policy ID\s*:\s*(.+)', line, re.I)
        if m: meta['policy_id'] = m.group(1).strip()
        m = re.match(r'Policy Name\s*:\s*(.+)', line, re.I)
        if m: meta['policy_name'] = m.group(1).strip()
        m = re.match(r'Version\s*:\s*(.+)', line, re.I)
        if m: meta['version'] = 'v' + m.group(1).strip().lstrip('vV')
    return meta

# ── Extract the single most-relevant rule sentence for a question ────────────
def _extract_rule(text: str, question: str) -> str | None:
    """Return the first rule/line that is semantically relevant to the question."""
    q_words = set(re.findall(r'[a-z]{3,}', question.lower()))
    rule_patterns = [
        r'(?:greater than|above|over|>\s*)\s*10\s*%.*',
        r'(?:greater than|above|over|>\s*)\s*2\s*%.*',
        r'(?:escalat\w*|escalation)[^.]+\.',
        r'(?:manual review)[^.]+\.',
        r'(?:acceptable)[^.]+\.',
        r'(?:missing receipt)[^.]+\.',
        r'(?:rule\s*\d*\s*:)[^.]+\.',
        r'(?:if .+? then)[^.]+\.',
    ]
    for pat in rule_patterns:
        m = re.search(pat, text, re.I)
        if m:
            candidate = m.group(0).strip()
            candidate_words = set(re.findall(r'[a-z]{3,}', candidate.lower()))
            if q_words & candidate_words:
                return candidate
    # Fallback: return the first sentence mentioning an escalation keyword
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        s_lower = sentence.lower()
        if any(kw in s_lower for kw in ('escalat', 'threshold', 'tolerance', 'percent', 'variance')):
            return sentence.strip()[:200]
    return None


def policies():
    system = []
    for p in sorted(POLICY_DIR.glob('*.txt')):
        text = p.read_text()
        meta = _parse_header(text)
        system.append({
            'name': meta.get('policy_name', p.stem.replace('_', ' ').title()),
            'policy_id': meta.get('policy_id', ''),
            'content': text,
            'updated': '2026-08-21',
            'version': meta.get('version', 'v1.0'),
            'status': 'Active · System Policy',
            'scope': 'SYSTEM POLICY',
            'source': p.name,
            'rules_count': len([x for x in text.split('.') if x.strip()]),
        })

    # User policies from the active workspace
    try:
        from .data_workspace import user_policies
        user = [{
            **p,
            'content': 'User policy approved for this local workspace.',
            'scope': 'USER POLICY',
            'status': 'Approved · User Policy',
            'rules_count': len(p.get('rules_detected', [])),
        } for p in user_policies()]
    except Exception:
        user = []
    return system + user


def retrieve(question: str) -> list[dict]:
    """Retrieve the most relevant policy documents for a question.

    Scoring uses three tiers:
      1. Exact-phrase keyword match  (score += 10 per phrase hit)
      2. Word-set overlap             (score += 1 per shared word)
      3. Hard-wired priority rules    (tolerance policy always wins for variance/threshold questions)

    Returns a list of matched policy dicts with retrieval metadata attached.
    """
    q_lower = question.lower()
    q_words = set(re.findall(r'[a-z]{4,}', q_lower))

    all_policies = policies()
    scored: list[tuple[int, dict]] = []

    for p in all_policies:
        source = p.get('source', '')
        content_lower = p['content'].lower()

        # Tier 1 — keyword/phrase match
        phrase_score = sum(
            10 for phrase in _POLICY_KEYWORDS.get(source, [])
            if phrase in q_lower
        )

        # Tier 2 — word overlap
        content_words = set(re.findall(r'[a-z]{4,}', content_lower))
        word_score = len(q_words & content_words)

        total = phrase_score + word_score
        if total > 0:
            p = dict(p)  # copy so we don't mutate the original
            p['retrieval_score'] = total
            p['retrieval_relevance'] = 'high' if total >= 10 else ('medium' if total >= 2 else 'low')
            p['extracted_rule'] = _extract_rule(p['content'], question)
            scored.append((total, p))

    # Sort and take top 2
    ranked = [p for _, p in sorted(scored, key=lambda x: x[0], reverse=True)[:2]]

    # Hard-wired priority: tolerance policy must win for variance/threshold questions
    if any(x in q_lower for x in ('price variance', 'tolerance', 'threshold', 'escalat')):
        tolerance = next(
            (p for p in all_policies if p.get('source') == '02_tolerance_policy.txt'), None
        )
        if tolerance:
            t = dict(tolerance)
            t['retrieval_score'] = 99
            t['retrieval_relevance'] = 'high'
            t['extracted_rule'] = _extract_rule(t['content'], question)
            ranked = [t] + [p for p in ranked if p.get('source') != '02_tolerance_policy.txt'][:1]

    # Attach retrieval status to each result
    status = _retrieval_status(ranked, question)
    for p in ranked:
        p['retrieval_status'] = status

    return ranked


def _retrieval_status(results: list[dict], question: str) -> str:
    """Classify retrieval quality for the UI badge."""
    if not results:
        return 'NO RELEVANT POLICY FOUND'
    top_score = results[0].get('retrieval_score', 0)
    if top_score >= 99:
        return 'DIRECT POLICY MATCH'
    if top_score >= 10:
        return 'DIRECT POLICY MATCH'
    if len(results) >= 2:
        return 'MULTIPLE POLICY MATCHES'
    if top_score >= 2:
        return 'STRONG POLICY MATCH'
    return 'NO RELEVANT POLICY FOUND'
