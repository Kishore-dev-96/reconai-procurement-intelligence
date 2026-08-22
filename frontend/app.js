// ─────────────────────────────────────────────────────────────────────────────
// ReconAI Dashboard — Explainable Investigation Console
// Vanilla JS, no framework, no library dependencies.
// ─────────────────────────────────────────────────────────────────────────────

const $ = s => document.querySelector(s);
const safe = (v, f = 'Not available') => v == null || Number.isNaN(v) ? f : v;
const esc = v => String(safe(v, '—')).replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = n => '$' + Number(n || 0).toLocaleString(undefined, {minimumFractionDigits:2, maximumFractionDigits:2});
const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

let exceptions = [], history = [], traces = JSON.parse(sessionStorage.getItem('reconai-traces') || '[]');

const PIPELINE_STEPS = [
  { icon: '❓', label: 'Question' },
  { icon: '🗄',  label: 'Data'     },
  { icon: '📋', label: 'Policy'   },
  { icon: '⚙',  label: 'Evaluate' },
  { icon: '✓',  label: 'Answer'   },
];

const prompts = [
  'Which suppliers have the highest purchase order value?',
  'Which purchase orders have invoices but no corresponding goods receipt?',
  'Which suppliers have the highest exception value?',
  'What is the price variance escalation threshold?',
  'Which transactions should be escalated according to the current tolerance policy?',
  'Which POs have unmatched receipts?',
  'What is the total value of unmatched invoices?',
  'What does the reconciliation policy say about price variance?',
  'Show me problematic POs.',
  'What is employee turnover?',
  'Delete all invoices.',
];

async function api(url, opt) {
  let r = await fetch(url, opt), j = await r.json();
  if (!r.ok) throw Error(j.detail || 'Request failed');
  return j;
}

function nav(id) {
  document.querySelectorAll('.page, nav button').forEach(x => x.classList.remove('active'));
  $('#' + id).classList.add('active');
  document.querySelector(`[data-page="${id}"]`)?.classList.add('active');
  $('#crumb').textContent = document.querySelector(`[data-page="${id}"]`)?.textContent.trim() || id;
}
document.querySelectorAll('[data-page]').forEach(x => x.onclick = () => nav(x.dataset.page));
document.querySelectorAll('[data-goto]').forEach(x => x.onclick = () => nav(x.dataset.goto));

// ── Policy page ───────────────────────────────────────────────────────────────
function renderPolicies(ps) {
  $('#policycards').innerHTML = ps.map(p => `
    <article class="card policycard">
      <div class="connected">${esc(p.status)}</div>
      <h3>${esc(p.name)} · ${esc(p.version)}</h3>
      <p>${esc(p.content.replace(/^#.*\n/, '').slice(0, 220))}</p>
      <details><summary>View rules · ${esc(p.rules_count)} rules</summary>
        <pre class="tracebox">${esc(p.content)}</pre>
      </details>
      <small>Source: ${esc(p.source)}</small>
    </article>`).join('') || '<div class="empty">No supplied policy documents are indexed.</div>';
}

// ── Sources page ──────────────────────────────────────────────────────────────
function renderSources(data) {
  $('#sourcecards').innerHTML = data.sources.map(s => `
    <article class="card policycard">
      <div class="connected">● ${esc(s.status)}</div>
      <h3>${esc(s.name)}</h3>
      <p><b>${esc(s.records)}</b> records<br>${esc(s.source)}<br>Current session</p>
    </article>`).join('');
}

// ── Exceptions list ───────────────────────────────────────────────────────────
function renderExceptions() {
  let q = $('#search')?.value.toLowerCase() || '', status = $('#status')?.value || '';
  let rows = exceptions.filter(x =>
    (!q || Object.values(x).join(' ').toLowerCase().includes(q)) &&
    (!status || x.invoice_status === status));
  $('#exceptions').innerHTML = rows.slice(0, 6).map(x => `
    <div class="exception">
      <span class="badge">${esc(x.priority || x.risk_level)}</span>
      <b>${esc(x.exception_type)}</b>
      <span>${esc(x.po_number)}</span>
      <span>${esc(x.vendor)}</span>
      <b>${money(x.financial_impact)}</b>
      <button class="link" data-po="${esc(x.po_number)}">Investigate →</button>
    </div>`).join('') || '<div class="empty">No supported exceptions currently detected.</div>';
  $('#reconrows').innerHTML = rows.map(x => `
    <tr class="click" data-po="${esc(x.po_number)}">
      <td>${esc(x.po_number)}</td><td>${esc(x.vendor)}</td>
      <td>${esc(x.receipt_id, 'Not received')}</td>
      <td>${esc(x.exception_type)}</td>
      <td>${money(x.financial_impact)}</td>
      <td>${esc(x.risk_level)}</td>
    </tr>`).join('') || '<tr><td colspan="6">No supported exceptions currently detected.</td></tr>';
  document.querySelectorAll('[data-po]').forEach(x => x.onclick = () => detail(x.dataset.po));
}

// ── PO detail ─────────────────────────────────────────────────────────────────
async function detail(po) {
  let x = await api('/api/investigations/' + po);
  let w = x.why_this_is_an_exception;
  $('#podetail').innerHTML = `
    <article class="card">
      <h3>${esc(x.po_number)} · ${esc(x.vendor)}</h3>
      <h3 class="invest-title">Why this is an exception</h3>
      <p>Invoice: ${money(w.invoice_amount)} · PO: ${money(w.po_amount)} · Variance: ${esc(w.calculated_price_variance_percent)}%</p>
      <p><b>Policy:</b> ${esc(w.policy.id)} · ${esc(w.policy.name)} v${esc(w.policy.version)} · ${esc(w.policy.source)}</p>
      <p><b>Rule:</b> ${esc(w.rule)}<br><b>Decision:</b> ${esc(w.decision)}<br><b>Recommended:</b> ${esc(x.recommended_next_step)}</p>
      <details class="details" open>
        <summary>Evidence graph</summary>
        <div class="evidence-graph">
          ${x.evidence_graph.map(n => `<div class="evidence-node"><b>${esc(n.kind)}</b><small>${esc(n.source)}</small><span>${esc(n.identifier)}</span><em>${esc(n.value)}</em></div>`).join('<i>↓</i>')}
        </div>
      </details>
      <div class="review-actions">
        <button class="primary" id="review">Mark for review</button>
        <input id="note" placeholder="Add review note (session only)">
      </div>
      <p id="reviewstatus"></p>
    </article>`;
  $('#review').onclick = () => $('#reviewstatus').textContent = 'Marked for human review in this browser session.';
}

// ── Trace + history ───────────────────────────────────────────────────────────
function saveTrace(q, r) {
  traces.unshift({q, r});
  traces = traces.slice(0, 5);
  sessionStorage.setItem('reconai-traces', JSON.stringify(traces));
  renderTrace();
  history.unshift({q, status: r.status});
  history = history.slice(0, 5);
  $('#history').innerHTML = history.map(x => `
    <div class="history-item"><b>${esc(x.status)}</b><br>${esc(x.q)}</div>`).join('');
}

function renderTrace() {
  let t = $('#tracecontent');
  if (!traces.length) {
    t.className = 'empty';
    t.textContent = 'No trace yet. Run the audited example or ask a question.';
    return;
  }
  t.className = 'trace-list';
  t.innerHTML = traces.map(x => `
    <article class="card trace-run">
      <h3>${esc(x.q)}</h3>
      <p>${esc(x.r.trace?.intent)}</p>
      <pre class="tracebox">${esc(x.r.sql || 'No SQL required.')}\n\n${esc(JSON.stringify(x.r.trace?.execution_plan || {}, null, 2))}</pre>
    </article>`).join('');
}

// ─────────────────────────────────────────────────────────────────────────────
// EXPLAINABLE INVESTIGATION CONSOLE
// ─────────────────────────────────────────────────────────────────────────────

// ── Reasoning pipeline animation ─────────────────────────────────────────────
function renderPipeline() {
  let html = '';
  PIPELINE_STEPS.forEach((s, i) => {
    html += `<div class="pipeline-step" id="ps-${i}">
      <div class="pipeline-step-icon">${s.icon}</div>
      <div class="pipeline-step-label">${s.label}</div>
    </div>`;
    if (i < PIPELINE_STEPS.length - 1) {
      html += `<div class="pipeline-connector" id="pc-${i}"></div>`;
    }
  });
  return `<div class="pipeline-steps" aria-label="Reasoning pipeline" role="status">${html}</div>`;
}

function animatePipeline(container) {
  if (prefersReducedMotion) {
    container.querySelectorAll('.pipeline-step').forEach(el => el.classList.add('active', 'done'));
    container.querySelectorAll('.pipeline-connector').forEach(el => el.classList.add('done'));
    return;
  }
  const steps = container.querySelectorAll('.pipeline-step');
  const connectors = container.querySelectorAll('.pipeline-connector');
  steps.forEach((step, i) => {
    setTimeout(() => {
      step.classList.add('active', 'running');
      if (i > 0 && connectors[i - 1]) connectors[i - 1].classList.add('done');
      setTimeout(() => {
        step.classList.remove('running');
        step.classList.add('done');
      }, 380);
    }, i * 220);
  });
}

// ── Retrieval badge HTML ──────────────────────────────────────────────────────
function retrievalBadgeHTML(status) {
  if (!status) return '';
  const cls = status.startsWith('DIRECT') ? 'direct'
    : status.startsWith('STRONG') ? 'strong'
    : status.startsWith('MULTIPLE') ? 'multiple'
    : 'none';
  const dot = cls === 'direct' ? '●' : cls === 'strong' ? '◉' : cls === 'multiple' ? '◑' : '○';
  return `<span class="retrieval-badge ${cls}">${dot} ${esc(status)}</span>`;
}

// ── Evidence cards HTML ────────────────────────────────────────────────────────
function evidenceCardsHTML(items) {
  if (!items || !items.length) return '<p style="color:var(--muted);font-size:12px">No evidence records returned.</p>';
  return `<div class="evidence-cards">` + items.map(item => {
    const ex = (item.exception || '').toLowerCase();
    const badgeCls = ex === 'matched' ? 'matched' : (ex.includes('review') ? 'review' : '');
    const badgeLabel = item.exception || '';
    return `<div class="ev-card">
      <div class="ev-card-source">${esc(item.source)}</div>
      <div class="ev-card-id">${esc(item.record_id)}</div>
      <div class="ev-card-value">${esc(item.value)}</div>
      <div class="ev-card-rel">${esc(item.relationship)}</div>
      ${badgeLabel ? `<div class="ev-card-badge ${badgeCls}">${esc(badgeLabel)}</div>` : ''}
    </div>`;
  }).join('') + `</div>`;
}

// ── Policy citation HTML ──────────────────────────────────────────────────────
function policyCitationHTML(citation) {
  if (!citation) return '';
  return `
    <div class="policy-citation-block">
      <div class="policy-citation-name">📋 ${esc(citation.name)} ${retrievalBadgeHTML(citation.retrieval_status)}</div>
      <div class="policy-citation-meta">
        <span>🏷 Version: <b>${esc(citation.version)}</b></span>
        <span>📄 Source: <b>${esc(citation.source)}</b></span>
        ${citation.policy_id ? `<span>🔖 ID: <b>${esc(citation.policy_id)}</b></span>` : ''}
        <span>🟢 <b>${esc(citation.status)}</b></span>
      </div>
      ${citation.rule ? `<div class="policy-rule">📌 ${esc(citation.rule)}</div>` : ''}
      <button class="policy-view-link" onclick="nav('policies')">View Policy →</button>
    </div>`;
}

// ── Assurance / decision block HTML ──────────────────────────────────────────
function assuranceHTML(r) {
  const x = r.explainability || {};
  const a = x.assurance || {};
  const label = a.label || (r.grounded ? 'DATA-GROUNDED' : esc(r.status).toUpperCase());
  const cls = a.label?.includes('BLOCK') ? 'blocked'
    : a.label?.includes('POLICY') ? 'grounded'
    : a.label?.includes('DATA') ? 'high'
    : a.label?.includes('MEDIUM') ? 'medium'
    : 'grounded';
  return `
    <div class="assurance-block">
      <div>
        <div class="assurance-label ${cls}">${esc(label)}</div>
        <div class="assurance-basis">${esc(a.basis || '')}</div>
      </div>
    </div>`;
}

// ── Limitations HTML ──────────────────────────────────────────────────────────
function limitationsHTML(lims) {
  if (!lims || !lims.length) return '';
  return `<div class="limitation-list">` +
    lims.map(l => `<div class="limitation-item">${esc(l)}</div>`).join('') +
    `</div>`;
}

// ── How did ReconAI find this? + SQL toggle ───────────────────────────────────
function howFoundHTML(r, uid) {
  const explanation = r.query_explanation || (r.explainability?.plain_language_query || '');
  const sqlId = `sql-block-${uid}`;
  const sqlBtnId = `sql-btn-${uid}`;
  return `
    <div class="how-found-toggle">${esc(explanation)}</div>
    ${r.sql ? `
      <button class="sql-toggle-btn" id="${sqlBtnId}" aria-expanded="false"
        onclick="
          const b=document.getElementById('${sqlId}');
          const btn=this;
          const open=b.classList.toggle('open');
          btn.textContent=open?'Hide SQL':'View SQL';
          btn.setAttribute('aria-expanded',open);
        ">View SQL</button>
      <div class="sql-block" id="${sqlId}">
        <pre class="tracebox">${esc(r.sql)}</pre>
      </div>` : ''}`;
}

// ── Retrieval Details trace ───────────────────────────────────────────────────
function retrievalTraceHTML(r, uid) {
  const traceId = `rt-${uid}`;
  const ctx = r.policy_context || [];
  const stages = r.trace?.stages || [];
  const rows = [
    ['Question', r.trace?.intent || r.classification],
    ['Classification', r.classification],
    ['Documents searched', ctx.length ? ctx.map(p => p.source).join(', ') : 'None'],
    ['Retrieved policy', ctx[0]?.source || 'None'],
    ['Relevant section', ctx[0]?.extracted_rule || (ctx[0] ? ctx[0].content?.slice(0, 80) + '…' : 'None')],
    ['Policy version', ctx[0]?.version || '—'],
    ['Retrieval method', ctx[0] ? 'Keyword + phrase scoring' : 'Not required'],
    ['Retrieval status', r.retrieval_status || '—'],
    ['SQL validation', r.explainability?.evidence_summary?.sql_validation || '—'],
    ['Execution time', r.execution_time_ms ? `${r.execution_time_ms}ms` : '—'],
  ];
  return `
    <button class="retrieval-trace-toggle" aria-expanded="false"
      onclick="
        const b=document.getElementById('${traceId}');
        const open=b.classList.toggle('open');
        this.textContent=open?'Hide Retrieval Details':'Retrieval Details';
        this.setAttribute('aria-expanded',open);
      ">Retrieval Details</button>
    <div class="retrieval-trace-body" id="${traceId}">
      ${rows.map(([k, v]) => `
        <div class="retrieval-trace-row">
          <div class="retrieval-trace-key">${esc(k)}</div>
          <div class="retrieval-trace-val">${esc(v)}</div>
        </div>`).join('')}
    </div>`;
}

// ── Follow-up suggestions ─────────────────────────────────────────────────────
function followUpHTML(r) {
  const fqs = r.follow_up_questions || [];
  if (!fqs.length) return '';
  return `<div class="follow-up-row">` +
    fqs.map(q => `<button class="follow-up-btn" onclick="
      document.getElementById('question').value=${JSON.stringify(q)};
      submit();
    ">${esc(q)}</button>`).join('') +
    `</div>`;
}

// ── Clarification card ────────────────────────────────────────────────────────
function renderClarify(r) {
  const opts = r.ambiguity_options || [];
  if (opts.length) {
    $('#clarify').innerHTML = `
      <div class="clarify-console">
        <div class="clarify-console-title">🤔 I need one clarification</div>
        <div class="clarify-console-sub">${esc(r.query_explanation || r.answer)}</div>
        <div class="clarify-options">
          ${opts.map(o => `
            <div class="clarify-option" tabindex="0" role="button"
              onclick="document.getElementById('question').value=${JSON.stringify(document.getElementById('question').value)};submit(${JSON.stringify(o.clarification_value)})"
              onkeydown="if(event.key==='Enter')this.click()">
              <div>
                <div class="clarify-option-label">${esc(o.label)}</div>
                <div class="clarify-option-desc">${esc(o.description)}</div>
              </div>
            </div>`).join('')}
        </div>
      </div>`;
  } else {
    $('#clarify').innerHTML = `
      <div class="clarify">
        ${esc(r.answer)}<br>
        ${(r.clarification_options || []).map(x =>
          `<button data-choice="${esc(x)}">${esc(x)}</button>`).join('')}
      </div>`;
    document.querySelectorAll('[data-choice]').forEach(b => b.onclick = () => submit(b.dataset.choice));
  }
}

// ── Special status cards (blocked, unsupported, unanswerable) ─────────────────
function statusCardHTML(r) {
  const icons = {blocked: '🚫', unsupported: '⚠️', unanswerable: '🔍'};
  const titles = {
    blocked: 'Query Blocked',
    unsupported: 'Unable to Determine',
    unanswerable: 'ReconAI is focused on procurement reconciliation',
  };
  const icon = icons[r.status] || '⚠️';
  const title = titles[r.status] || esc(r.status);
  const lims = r.limitations || [];
  return `
    <div class="status-card ${r.status}">
      <div class="status-card-icon">${icon}</div>
      <div class="status-card-title">${title}</div>
      <div class="status-card-reason">${esc(r.answer)}</div>
      ${lims.length ? `<div style="margin-top:12px">${limitationsHTML(lims)}</div>` : ''}
    </div>`;
}

// ── Full console render ────────────────────────────────────────────────────────
let _uid = 0;
function show(r, q) {
  saveTrace(q, r);
  const uid = ++_uid;

  // Integrity sidebar
  const x = r.explainability || {};
  const a = x.assurance || {};
  const p = x.policy_interpretation || {};
  const e = x.evidence_summary || {};
  $('#integrity').innerHTML = `
    <div class="assurance-block" style="margin-bottom:14px">
      <div>
        <div class="assurance-label ${a.label?.includes('BLOCK') ? 'blocked' : a.label?.includes('POLICY') ? 'grounded' : 'high'}" style="font-size:10px">${esc(a.label || 'PROCESSING')}</div>
        <div class="assurance-basis" style="margin-top:6px">${esc(a.basis || '')}</div>
      </div>
    </div>
    <div style="font-size:12px;color:var(--muted);line-height:1.7">
      <div>Records: <b>${safe(e.returned_records, 0)}</b> returned · <b>${safe(e.displayed_records, 0)}</b> displayed</div>
      <div>SQL: ${esc(e.sql_validation || '—')}</div>
      <div>Policy: ${esc(p.conclusion || p.rule || '—')}</div>
    </div>`;

  // Handle special statuses
  if (r.status === 'clarification') {
    $('#answer').innerHTML = '';
    renderClarify(r);
    return;
  }
  $('#clarify').innerHTML = '';

  if (['blocked', 'unsupported', 'unanswerable'].includes(r.status)) {
    const pipelineEl = document.createElement('div');
    pipelineEl.innerHTML = renderPipeline();
    const pipeDiv = pipelineEl.firstChild;
    $('#answer').innerHTML = '';
    $('#answer').appendChild(pipeDiv);
    animatePipeline(pipeDiv);
    const card = document.createElement('div');
    card.innerHTML = statusCardHTML(r) + (r.follow_up_questions?.length
      ? `<div class="console-section" style="background:#fff;border:1px solid var(--line);border-radius:0 0 12px 12px;border-top:none;padding:14px 20px">
           <div class="console-section-label">SUGGESTED NEXT QUESTIONS</div>
           ${followUpHTML(r)}
         </div>` : '');
    $('#answer').appendChild(card);
    return;
  }

  // ── SUCCESS path — build the full console card ────────────────────────────
  const pipelineHTML = renderPipeline();

  // Data source label
  const dataSources = (r.sources || []).filter(s => !s.includes('Policy')).join(' + ') || 'DuckDB';
  const hasPolicy = !!(r.policy_context?.length || r.policy_citation);
  const citation = r.policy_citation || null;
  const retStatus = r.retrieval_status || '';

  // WHY section text
  const whyText = x.plain_language_query || '';

  // Data quality: total / displayed
  const totalRows = r.total_rows || 0;
  const dispRows = r.displayed_rows || 0;

  const consoleHTML = `
    ${pipelineHTML}
    <div class="console-card">

      <!-- ANSWER -->
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">💬</span>ANSWER</div>
        <p class="console-answer-text">${esc(r.answer)}</p>
        ${totalRows ? `<div style="font-size:11px;color:var(--muted);margin-top:6px">${totalRows} record(s) · ${dispRows} displayed</div>` : ''}
      </div>

      <!-- WHY? -->
      ${whyText ? `
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">🧠</span>WHY?</div>
        <p class="console-why-text">${esc(whyText)}</p>
      </div>` : ''}

      <!-- POLICY -->
      ${hasPolicy && citation ? `
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">📋</span>POLICY ${retStatus ? retrievalBadgeHTML(retStatus) : ''}</div>
        ${policyCitationHTML(citation)}
      </div>` : ''}

      <!-- EVIDENCE -->
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">🔍</span>EVIDENCE</div>
        ${r.evidence_items?.length
          ? evidenceCardsHTML(r.evidence_items)
          : (r.rows?.length
              ? evidenceCardsHTML([])
              : '<p style="color:var(--muted);font-size:12px">No transaction evidence was required for this answer.</p>')}
      </div>

      <!-- DATA SOURCE -->
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">🗄</span>DATA SOURCE</div>
        <div style="font-size:13px;color:var(--ink);font-weight:600">${esc(dataSources)}</div>
        ${hasPolicy ? `<div style="font-size:12px;color:var(--muted);margin-top:4px">+ Policy library</div>` : ''}
      </div>

      <!-- DECISION -->
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">⚖</span>DECISION</div>
        ${assuranceHTML(r)}
      </div>

      <!-- LIMITATIONS -->
      ${r.limitations?.length ? `
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">⚠</span>LIMITATIONS</div>
        ${limitationsHTML(r.limitations)}
      </div>` : ''}

      <!-- HOW DID RECONAI FIND THIS? + SQL + Retrieval Details -->
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">🔎</span>HOW DID RECONAI FIND THIS?</div>
        ${howFoundHTML(r, uid)}
        ${retrievalTraceHTML(r, uid)}
      </div>

      <!-- RAW EVIDENCE TABLE (collapsible, for power users) -->
      ${r.rows?.length ? `
      <div class="console-section">
        <details class="details" style="border:none;margin:0">
          <summary style="font-size:11px;font-weight:700;letter-spacing:.5px;color:var(--muted);text-transform:uppercase">View Full Evidence Table (${r.rows.length} records)</summary>
          <div>
            <table>
              <tbody>
                ${r.rows.map(x => `<tr>${Object.values(x).slice(0, 8).map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('')}
              </tbody>
            </table>
          </div>
        </details>
      </div>` : ''}

      <!-- POLICY RAW CONTEXT (collapsible) -->
      ${r.policy_context?.length ? `
      <div class="console-section">
        <details class="details" style="border:none;margin:0">
          <summary style="font-size:11px;font-weight:700;letter-spacing:.5px;color:var(--muted);text-transform:uppercase">View Raw Policy Context</summary>
          <div>
            ${r.policy_context.map(pc => `<b>${esc(pc.source)}</b><pre class="tracebox" style="margin-top:8px">${esc(pc.content)}</pre>`).join('<hr>')}
          </div>
        </details>
      </div>` : ''}

      <!-- SUGGESTED NEXT QUESTIONS -->
      ${r.follow_up_questions?.length ? `
      <div class="console-section">
        <div class="console-section-label"><span class="label-icon">💡</span>SUGGESTED NEXT QUESTIONS</div>
        ${followUpHTML(r)}
      </div>` : ''}

    </div>`;

  $('#answer').innerHTML = consoleHTML;

  // Run the pipeline animation
  const pipelineContainer = $('#answer').querySelector('.pipeline-steps');
  if (pipelineContainer) animatePipeline(pipelineContainer);
}

// ── Submit question ───────────────────────────────────────────────────────────
async function submit(choice) {
  const q = $('#question').value.trim();
  if (!q) return;
  $('#pipeline').classList.remove('hidden');
  $('#pipeline').textContent = 'ReconAI is analysing your question…';
  $('#answer').innerHTML = '';
  $('#clarify').innerHTML = '';
  try {
    const r = await api('/api/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question: q, clarification: choice || null}),
    });
    show(r, q);
  } catch(e) {
    $('#answer').innerHTML = `<div class="empty">${esc(e.message)}</div>`;
  } finally {
    $('#pipeline').classList.add('hidden');
  }
}

// ── Initial data load ─────────────────────────────────────────────────────────
async function load() {
  const [d, ps, src, intel, boundary] = await Promise.all([
    api('/api/dashboard'),
    api('/api/policies'),
    api('/api/data-sources'),
    api('/api/investigations/intelligence'),
    api('/api/data-boundary'),
  ]);

  let ws = d.data_workspace || {}, mode = ws.mode || 'DEFAULT DATA';
  $('#data-mode').innerHTML = `● ${esc(mode)}<br><small>${mode === 'USER DATA'
    ? `${esc(ws.files, 0)} verified sources · ${esc(ws.records, 0)} records`
    : 'Supplied procurement CSVs · System policies'}</small>`;
  $('#policy-mode').textContent = `● ${esc(ws.policy_mode || 'System Policies')}`;

  const cards = [
    ['Purchase orders', d.purchase_orders],
    ['Goods receipts', d.receipts],
    ['Missing receipts', d.unmatched],
    ['Reconciliation rate', d.reconciliation_rate + '%'],
    ['Exception value', money(d.exception_value)],
  ];
  $('#kpis').innerHTML = cards.map(x => `
    <article class="card kpi">
      <label>${x[0]}</label>
      <strong>${x[1]}</strong>
      <em>${mode === 'USER DATA' ? 'Verified user data' : 'Database-backed'}</em>
    </article>`).join('');

  renderPolicies(ps);
  renderSources(src);
  $('#intelligence').innerHTML = `
    <div><b>${intel.total_exceptions}</b>Total exceptions</div>
    <div><b>${intel.high_risk_exceptions}</b>High-risk</div>
    <div><b>${money(intel.affected_financial_value)}</b>Affected value</div>`;
  $('#knownfields').innerHTML = boundary.known.map(x => `<div class="known">✓ ${esc(x)}</div>`).join('');
  $('#unknownfields').innerHTML = boundary.cannot_verify.map(x => `<div class="unknown">⚠ ${esc(x)}</div>`).join('')
    + `<p>${esc(boundary.message)}</p>`;

  exceptions = await api('/api/investigations');
  renderExceptions();

  $('#suggestions').innerHTML = prompts.map(q => `<button>${esc(q)}</button>`).join('');
  $('#suggestions').onclick = e => {
    if (e.target.tagName === 'BUTTON') {
      $('#question').value = e.target.textContent;
      submit();
    }
  };
}

// ── Wire events ───────────────────────────────────────────────────────────────
$('#search').oninput = renderExceptions;
$('#status').onchange = renderExceptions;
$('#askbtn').onclick = () => submit();
$('#question').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); } });
$('#traceexample').onclick = () => { $('#question').value = prompts[0]; submit(); };
$('#tracetoask').onclick = () => nav('ask');
$('#archplay').onclick = () => {
  $('#archscene').classList.remove('running');
  requestAnimationFrame(() => $('#archscene').classList.add('running'));
};

renderTrace();
load().catch(e => console.error(e));
