import {
  Activity, AlertTriangle, ArrowRight, BarChart3, Check, CheckCircle2, ChevronRight,
  CircleHelp, Clock3, Database, Download, FileCheck2, FileText, Fingerprint,
  History, Info, Layers3, LockKeyhole, Radar, RefreshCw, Search, Shield,
  ShieldAlert, ShieldCheck, Sparkles, Wallet, XCircle, Zap,
} from 'lucide-react';

export const NAV = [
  { id: 'dashboard', label: 'Dashboard', icon: BarChart3, path: '/dashboard' },
  { id: 'new', label: 'New Assessment', icon: Radar, path: '/assessments/new' },
  { id: 'history', label: 'Assessment History', icon: History, path: '/assessments' },
  { id: 'reports', label: 'Security Reports', icon: FileCheck2, path: '/reports' },
  { id: 'wallet', label: 'Token Wallet', icon: Wallet, path: '/wallet' },
  { id: 'research', label: 'Research Analytics', icon: Database, path: '/research' },
  { id: 'settings', label: 'Settings', icon: Shield, path: '/settings' },
];

const STAGE_NAMES = {
  VALIDATING_ASSESSMENT: 'Validating assessment',
  RESERVING_TOKENS: 'Reserving tokens',
  LOADING_RESEARCH_EVIDENCE: 'Loading research evidence',
  LOADING_LIVE_TARGET: 'Connecting to local DVWA',
  LOADING_LIVE_EVIDENCE: 'Connecting to local DVWA',
  LOADING_MODELS: 'Loading trained PPO policies',
  RUNNING_PPO_INFERENCE: 'Running PPO inference',
  EVALUATING_LOCAL_LAB: 'Evaluating the local DVWA and WAF',
  VERIFYING_RESPONSES: 'Verifying observed responses',
  RUNNING_LOCAL_PROBES: 'Running local security checks',
  ANALYZING_SELECTED_CATEGORIES: 'Analyzing selected categories',
  VALIDATING_FINDINGS: 'Validating findings',
  CALCULATING_SUPPORTED_METRICS: 'Calculating supported metrics',
  GENERATING_REPORT: 'Generating report',
  COMPLETING_TRANSACTION: 'Completing transaction',
  COMPLETED: 'Report completed',
  FAILED: 'Assessment failed',
  CANCELLED: 'Assessment cancelled',
};

export const stageName = (value) => STAGE_NAMES[value] ?? String(value ?? 'Pending').replaceAll('_', ' ').toLowerCase().replace(/^./, (letter) => letter.toUpperCase());
export const dateTime = (value) => {
  if (!value) return 'Not recorded';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString();
};
export const num = (value) => value === null || value === undefined ? 'Insufficient evidence' : Number(value).toLocaleString();
export const tokens = (value) => `${Number(value ?? 0).toLocaleString()} tokens`;
export const categoriesText = (ids) => (ids ?? []).map((id) => id === 'sqli' ? 'SQL Injection' : id === 'xss' ? 'XSS' : id).join(' · ') || 'None';
export const modeText = (mode) => mode === 'live' ? 'Live Assessment' : 'Research Evidence Analysis';

export function SectionHeader({ kicker, title, description, action }) {
  return <div className="section-heading"><div><div className="section-kicker">{kicker}</div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>;
}

export function StatusBadge({ status }) {
  return <span className={`status-badge status-${String(status ?? 'PENDING').toLowerCase()}`}><span />{status ?? 'PENDING'}</span>;
}

function EmptyState({ icon: Icon = FileText, title, body, action }) {
  return <div className="panel feature-empty"><Icon size={30} /><h3>{title}</h3><p>{body}</p>{action}</div>;
}

function StatCard({ icon: Icon, label, value, caption, tone = 'mint' }) {
  return <div className={`stat-card stat-${tone}`}><div className="stat-icon"><Icon size={20} /></div><div className="stat-label">{label}</div><div className="stat-value">{value}</div><div className="stat-caption">{caption}</div></div>;
}

export function Dashboard({ wallet, assessments, loading, onNavigate, onViewReport, onViewAssessment }) {
  const items = assessments?.items ?? [];
  const completed = items.filter((item) => item.status === 'COMPLETED');
  const active = items.find((item) => ['PENDING', 'PROCESSING'].includes(item.status));
  return <>
    <SectionHeader kicker="SENTINEL AI / WORKSPACE" title="Security overview" description="Your recorded assessments, saved reports, and available token balance." action={<span className="view-badge"><span /> DVWA Local Research Lab</span>} />
    <div className="hero-banner platform-hero"><div className="hero-copy"><span className="hero-overline"><ShieldCheck size={16} /> SECURITY ASSESSMENT PLATFORM</span><h2>Turn verified evidence into clear reports.</h2><p>Analyze completed DVWA research or run a controlled assessment against your local lab. Each completed report is saved with its source and token transaction.</p><button type="button" onClick={() => onNavigate('/assessments/new')}>Create an assessment <ArrowRight size={17} /></button></div><div className="hero-visual"><div className="hero-ring hero-ring-one" /><div className="hero-ring hero-ring-two" /><div className="hero-core"><Radar size={52} /></div><div className="hero-pill hero-pill-one"><FileCheck2 size={15} /> Saved reports</div><div className="hero-pill hero-pill-two"><LockKeyhole size={15} /> Verified evidence</div></div></div>
    {loading && !wallet ? <div className="skeleton-grid"><div /><div /><div /><div /></div> : <div className="stats-grid">
      <StatCard icon={FileCheck2} label="Recent completed reports" value={num(completed.length)} caption="In the loaded assessment history" />
      <StatCard icon={Activity} label="Assessments" value={num(assessments?.total ?? items.length)} caption="Your assessment history" tone="blue" />
      <StatCard icon={Wallet} label="Available tokens" value={num(wallet?.available ?? 0)} caption="Ready for new analysis" tone="purple" />
      <StatCard icon={Clock3} label="Active work" value={active ? 'In progress' : 'None'} caption={active ? stageName(active.stage) : 'All assessments settled'} tone="amber" />
    </div>}
    <div className="two-column"><div className="panel"><div className="panel-heading"><div><div className="panel-overline">YOUR ASSESSMENTS</div><h2>Recent activity</h2><p>Open previous work without spending tokens again.</p></div><div className="heading-icon"><History size={20} /></div></div>
      {items.length ? <div className="recent-list">{items.slice(0, 5).map((item) => <button className="recent-row" key={item.id} type="button" onClick={() => item.status === 'COMPLETED' ? onViewReport(item.id) : onViewAssessment(item.id)}><span className="recent-symbol"><FileText size={17} /></span><span className="recent-copy"><strong>{categoriesText(item.categories)}</strong><small>{dateTime(item.started_at ?? item.created_at)} · {modeText(item.mode)}</small></span><StatusBadge status={item.status} /><ChevronRight size={15} /></button>)}</div> : <div className="empty-state"><FileText size={27} /><strong>No assessments yet</strong><span>Choose a category to create your first report.</span></div>}
      <button className="text-link" type="button" onClick={() => onNavigate('/assessments')}>View assessment history <ArrowRight size={16} /></button>
    </div><div className="right-stack"><div className="panel action-panel"><span className="feature-icon"><Sparkles size={21} /></span><div className="panel-overline">START HERE</div><h2>New security assessment</h2><p>Choose SQL Injection, XSS, or both. The platform checks evidence and calculates the token price before processing.</p><button className="primary-button" type="button" onClick={() => onNavigate('/assessments/new')}>Configure assessment <ArrowRight size={16} /></button></div><div className="panel source-card"><span className="feature-icon"><Database size={21} /></span><div className="panel-overline">ACADEMIC EVIDENCE</div><h2>Research analytics</h2><p>Historical policy comparisons remain available in their own academic section.</p><button className="text-link" type="button" onClick={() => onNavigate('/research')}>Open research analytics <ArrowRight size={16} /></button></div></div></div>
  </>;
}

function ModelReadiness({ live }) {
  const policies = Array.isArray(live?.policies) ? live.policies : [];
  const ready = live?.model_ready === true;
  return <div className="panel model-readiness"><div className="panel-heading"><div><div className="panel-overline">TRAINED ATTACKER AGENT</div><h2>PPO policy readiness</h2><p>The backend checks the existing trained models before it reserves tokens for a live assessment.</p></div><div className="heading-icon"><Activity size={20} /></div></div>
    <div className={`model-summary ${ready ? 'model-summary-ready' : 'model-summary-unavailable'}`}><span className="availability"><span />{ready ? 'Model bundle ready' : 'Model bundle unavailable'}</span><span>{live?.model_reason || (ready ? 'Existing PPO artifacts can be loaded.' : 'Checking the configured model artifacts.')}</span></div>
    {policies.length > 0 && <div className="model-policy-grid">{policies.map((policy) => <div className="model-policy" key={policy.id}><span className={`model-policy-state ${policy.ready ? 'positive-text' : 'negative-text'}`}>{policy.ready ? <CheckCircle2 size={15} /> : <XCircle size={15} />}{policy.ready ? 'Ready' : 'Unavailable'}</span><strong>{policy.label || policy.id}</strong><small>{policy.sha256 ? `Artifact SHA-256 ${policy.sha256.slice(0, 12)}…` : 'Artifact hash unavailable'}</small></div>)}</div>}
    <p className="model-readiness-note">One category uses its trained expert. Both categories use the trained master and both experts with explicit category coverage.</p>
  </div>;
}

export function NewAssessment({ pricing, evidence, wallet, selected, setSelected, mode, setMode, quote, quoteLoading, quoteError, onStart, busy, error }) {
  const categories = pricing?.categories ?? evidence?.categories ?? [];
  const cost = quote?.cost ?? 0;
  const available = Number(wallet?.available ?? 0);
  const lackingBalance = selected.length > 0 && cost > available;
  const missingEvidence = mode === 'research' && selected.some((id) => evidence?.categories?.find((item) => item.id === id)?.available !== true);
  const liveAvailable = evidence?.live?.enabled === true && evidence?.live?.available === true;
  const policies = Array.isArray(evidence?.live?.policies) ? evidence.live.policies : [];
  const policyMap = new Map(policies.map((policy) => [policy.id, policy]));
  const requiredPolicyIds = selected.length === 2 ? ['master', 'sqli', 'xss'] : selected;
  const modelReadyForSelection = policies.length > 0 ? requiredPolicyIds.every((id) => policyMap.get(id)?.ready === true) : evidence?.live?.model_ready === true;
  const requestBudget = selected.length === 2 ? evidence?.live?.request_budget?.both_categories : evidence?.live?.request_budget?.single_category;
  const blocked = busy || quoteLoading || !!quoteError || !quote || !selected.length || lackingBalance || missingEvidence || (mode === 'live' && (!liveAvailable || !modelReadyForSelection));
  const sourceDate = evidence?.categories?.find((item) => item.id === selected[0])?.experiment_at;
  return <>
    <SectionHeader kicker="ASSESSMENT / CONFIGURATION" title="New Assessment" description="Select the evidence and assessment mode. The API validates the scope and owns the final price." action={<span className="view-badge"><ShieldCheck size={15} /> Local research lab</span>} />
    <div className="assessment-layout"><div className="assessment-main">
      <div className="panel"><div className="panel-heading"><div><div className="panel-overline">01 / ASSESSMENT MODE</div><h2>Choose how to gather evidence</h2><p>Both modes produce a saved report tied to your assessment.</p></div></div><div className="mode-grid">
        <button type="button" className={`mode-card ${mode === 'research' ? 'mode-selected' : ''}`} aria-pressed={mode === 'research'} onClick={() => setMode('research')}><Database size={23} /><span><strong>Completed Research Evidence Analysis</strong><small>Analyze validated results already recorded in the DVWA lab.</small></span><span className="mode-indicator">{mode === 'research' && <Check size={14} />}</span></button>
        <button type="button" className={`mode-card ${mode === 'live' ? 'mode-selected' : ''}`} aria-pressed={mode === 'live'} onClick={() => setMode('live')}><Radar size={23} /><span><strong>Live Assessment</strong><small>Run trained PPO decisions against the configured local DVWA target.</small></span><span className="mode-indicator">{mode === 'live' && <Check size={14} />}</span></button>
      </div><div className="mode-note"><Info size={16} />{mode === 'research' ? 'Historical experiment data is analyzed read-only. The report shows the original experiment date separately from its generation date.' : (liveAvailable ? `Local target ready: ${evidence?.live?.target_label ?? 'DVWA Local Research Lab'}. DVWA security level: ${evidence?.live?.security_level ?? 'not reported'}.` : `Live assessment unavailable: ${evidence?.live?.reason ?? 'The local DVWA lab is not connected.'}`)}</div></div>
      {mode === 'live' && <ModelReadiness live={evidence?.live} />}
      <div className="panel"><div className="panel-heading"><div><div className="panel-overline">02 / CATEGORY SCOPE</div><h2>Select assessment categories</h2><p>Each selected category is analyzed separately in your report.</p></div><div className="heading-icon"><Layers3 size={20} /></div></div><div className="assessment-category-grid">{categories.map((item) => {
        const detail = evidence?.categories?.find((entry) => entry.id === item.id) ?? {};
        const isSelected = selected.includes(item.id);
        const categoryAvailable = mode === 'live' ? liveAvailable && (policies.length > 0 ? policyMap.get(item.id)?.ready === true : evidence?.live?.model_ready === true) : detail.available === true;
        return <button type="button" key={item.id} aria-pressed={isSelected} className={`assessment-category ${isSelected ? 'assessment-category-selected' : ''}`} onClick={() => setSelected((current) => current.includes(item.id) ? current.filter((value) => value !== item.id) : [...current, item.id])}><span className="assessment-category-head"><span className="assessment-category-icon">{item.id === 'sqli' ? <Search size={20} /> : <Fingerprint size={20} />}</span><span className={`availability ${categoryAvailable ? '' : 'availability-off'}`}><span />{categoryAvailable ? 'Evidence available' : 'Unavailable'}</span></span><strong>{item.label}</strong><p>{detail.description || item.description || (item.id === 'sqli' ? 'Review recorded SQL query handling and response evidence.' : 'Review recorded browser script handling and response evidence.')}</p><span className="category-meta"><span>Evidence: {mode === 'live' ? 'Collected during local check' : detail.evidence_count ?? 'Unavailable'}</span><span>Date: {mode === 'live' ? 'New assessment' : dateTime(detail.experiment_at)}</span></span><span className="category-footer"><span>{pricing?.category_cost ?? 4} tokens / category</span><span className="select-circle">{isSelected && <Check size={14} />}</span></span></button>;
      })}</div></div>
    </div><aside className="assessment-aside"><div className="panel price-panel"><div className="panel-overline">PRICE PREVIEW</div><h2>Assessment summary</h2><p className="price-environment"><Shield size={15} /> {evidence?.environment ?? 'DVWA Local Research Lab'}</p><div className="price-row"><span>Available balance</span><strong>{tokens(available)}</strong></div><div className="price-row"><span>Selected categories</span><strong>{selected.length}</strong></div><div className="price-row"><span>Base cost</span><strong>{selected.length ? tokens(pricing?.base_cost ?? 2) : tokens(0)}</strong></div><div className="price-row"><span>Category cost</span><strong>{selected.length} × {pricing?.category_cost ?? 4}</strong></div><div className="price-row price-total"><span>Total cost</span><strong>{quoteLoading ? 'Calculating…' : tokens(cost)}</strong></div><div className="price-row"><span>Remaining balance</span><strong className={lackingBalance ? 'negative-text' : 'positive-text'}>{tokens(available - cost)}</strong></div>
      {sourceDate && mode === 'research' && <div className="source-date"><Clock3 size={14} /> Selected source recorded {dateTime(sourceDate)}</div>}
      {quoteError && <div role="alert" className="inline-error"><AlertTriangle size={16} />{quoteError}</div>}
      {error && <div role="alert" className="inline-error"><AlertTriangle size={16} />{error}</div>}
      {lackingBalance && <div className="price-warning"><AlertTriangle size={15} /> Insufficient available tokens for this assessment.</div>}
      {missingEvidence && <div className="price-warning"><AlertTriangle size={15} /> Selected recorded evidence is unavailable.</div>}
      {mode === 'live' && selected.length > 0 && !modelReadyForSelection && <div className="price-warning"><AlertTriangle size={15} /> Required trained PPO policies are unavailable for this selection.</div>}
      {mode === 'live' && requestBudget !== undefined && <div className="source-date"><Activity size={14} /> Live request budget: up to {requestBudget} local evaluation requests</div>}
      <button className="primary-button wide-button" type="button" disabled={blocked} onClick={onStart}>{busy ? 'Starting assessment…' : mode === 'live' ? `Start Live Assessment — ${cost} Tokens` : `Start Report Analysis — ${cost} Tokens`} <ArrowRight size={16} /></button><p className="price-footnote">Tokens are reserved first and charged only after the backend saves a completed report. Failed work releases the reservation.</p></div></aside></div>
  </>;
}

export function AssessmentProgress({ assessment, onViewReport, onNavigate, onCancel, cancelling, trace, traceLoading, traceError, onLoadTrace }) {
  const events = Array.isArray(assessment?.events) ? assessment.events : [];
  const completed = assessment?.status === 'COMPLETED';
  const stopped = ['FAILED', 'CANCELLED'].includes(assessment?.status);
  const active = ['PENDING', 'PROCESSING'].includes(assessment?.status);
  const estimated = Number(assessment?.token_cost ?? 0);
  const reserved = active ? estimated : 0;
  const charged = completed ? estimated : 0;
  return <>
    <SectionHeader kicker="ASSESSMENT / STATUS" title={completed ? 'Report ready' : stopped ? 'Assessment stopped' : 'Assessment in progress'} description={assessment ? `${modeText(assessment.mode)} · ${categoriesText(assessment.categories)}` : 'Loading assessment status…'} action={assessment && <StatusBadge status={assessment.status} />} />
    {!assessment ? <div className="panel loading-panel"><RefreshCw className="spin" size={25} /> Loading saved assessment status…</div> : <div className="progress-layout">
      <div className="panel progress-panel">
        <div className="progress-head"><span className={`progress-emblem ${stopped ? 'progress-emblem-error' : ''}`}>{completed ? <CheckCircle2 size={29} /> : stopped ? <XCircle size={29} /> : <Radar size={29} className="pulse-icon" />}</span><div><div className="panel-overline">BACKEND PROCESSING</div><h2>{completed ? 'Assessment completed' : assessment.status === 'CANCELLED' ? 'Assessment cancelled' : stopped ? 'No tokens charged for failed work' : stageName(assessment.stage)}</h2><p>{completed ? 'Your independent report is saved and can be reopened without another charge.' : stopped ? assessment.error_detail || 'The reservation was released and no tokens were charged.' : 'These are saved backend events in execution order. Refreshing this page preserves the job.'}</p></div></div>
        <div className="stage-list" aria-live="polite">{events.length ? events.map((event, index) => <div key={`${event.stage}-${event.at}-${index}`} className={`stage-row stage-done ${stopped && index === events.length - 1 ? 'stage-terminal-error' : ''}`}><span className="stage-index">{stopped && index === events.length - 1 ? <XCircle size={15} /> : <Check size={15} />}</span><span><strong>{stageName(event.stage)}</strong><small>{dateTime(event.at)}</small>{event.detail && <small className="stage-detail">{event.detail}</small>}</span></div>) : <div className="stage-empty">Waiting for the first saved backend event…</div>}</div>
        <div className="progress-actions">{completed && <button type="button" className="primary-button" onClick={() => onViewReport(assessment.id)}>View completed report <ArrowRight size={16} /></button>}{active && <button type="button" className="outline-button cancel-assessment" disabled={cancelling} onClick={() => onCancel(assessment.id)}>{cancelling ? 'Cancelling…' : 'Cancel assessment'}</button>}<button type="button" className="outline-button" onClick={() => onNavigate('/assessments')}>Assessment history</button></div>
      </div>
      <div className="panel process-facts"><div className="panel-overline">ASSESSMENT RECORD</div><h2>Saved details</h2><dl><div><dt>Assessment ID</dt><dd className="mono">{assessment.id}</dd></div><div><dt>Environment</dt><dd>{assessment.environment}</dd></div><div><dt>Mode</dt><dd>{modeText(assessment.mode)}</dd></div><div><dt>Started</dt><dd>{dateTime(assessment.started_at ?? assessment.created_at)}</dd></div><div><dt>Evidence date</dt><dd>{assessment.mode === 'live' ? 'Collected during this assessment' : dateTime(assessment.original_experiment_at)}</dd></div><div><dt>Estimated cost</dt><dd>{tokens(estimated)}</dd></div><div><dt>Currently reserved</dt><dd>{tokens(reserved)}</dd></div><div><dt>Tokens charged</dt><dd className={charged ? 'positive-text' : ''}>{tokens(charged)}</dd></div><div><dt>Duration</dt><dd>{assessment.processing_duration_ms === null || assessment.processing_duration_ms === undefined ? 'In progress' : `${assessment.processing_duration_ms} ms`}</dd></div></dl></div>
      {assessment.mode === 'live' && <div className="panel developer-trace"><div className="developer-trace-head"><div><div className="panel-overline">DEVELOPER VIEW</div><h2>Policy decision trace</h2><p>Shows which trained policy chose each local step. Raw payloads are excluded from this view and the customer report.</p></div><button type="button" className="outline-button" disabled={traceLoading} onClick={() => onLoadTrace(assessment.id)}>{traceLoading ? 'Loading trace…' : trace?.assessment_id === assessment.id ? 'Refresh trace' : 'Load trace'}</button></div>
        {traceError && <div className="inline-error" role="alert"><AlertTriangle size={16} />{traceError}</div>}
        {trace?.assessment_id === assessment.id && (trace.items?.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>Step</th><th>Phase</th><th>Category</th><th>Policy decision</th><th>Action IDs</th><th>HTTP</th><th>Verifier</th></tr></thead><tbody>{trace.items.map((item, index) => <tr key={`${item.step}-${index}`}><td>{item.step}</td><td>{item.phase}</td><td>{item.category ?? '—'}</td><td>{item.category_policy ?? '—'} → {item.payload_policy ?? '—'}</td><td>Master {item.master_action ?? '—'} · Payload {item.payload_action ?? '—'}</td><td>{item.status ?? '—'}</td><td>{item.reason ?? '—'}<small>{item.verified === true ? 'Verifier-confirmed' : 'Not verifier-confirmed'}</small></td></tr>)}</tbody></table></div> : <p className="trace-empty">No policy decisions have been saved for this assessment yet.</p>)}
      </div>}
    </div>}
  </>;
}

export function AssessmentHistory({ assessments, onViewReport, onViewAssessment, onPdf, onNavigate, onLoadMore, loadingMore }) {
  const items = assessments?.items ?? [];
  return <><SectionHeader kicker="ASSESSMENTS / HISTORY" title="Assessment History" description="Every request has a saved status, category scope, and token outcome." action={<button type="button" className="primary-button" onClick={() => onNavigate('/assessments/new')}>New Assessment <ArrowRight size={16} /></button>} />
    {items.length ? <div className="panel data-panel"><div className="table-scroll"><table className="data-table"><thead><tr><th>Assessment ID</th><th>Date</th><th>Categories</th><th>Environment</th><th>Status</th><th>Tokens charged</th><th>Duration</th><th>Actions</th></tr></thead><tbody>{items.map((item) => <tr key={item.id}><td><span className="mono">{item.id.slice(0, 12)}…</span><small>{modeText(item.mode)}</small></td><td>{dateTime(item.started_at ?? item.created_at)}</td><td>{categoriesText(item.categories)}</td><td>{item.environment ?? 'DVWA Local Research Lab'}</td><td><StatusBadge status={item.status} /></td><td>{tokens(item.status === 'COMPLETED' ? item.token_cost : 0)}<small>{item.status === 'COMPLETED' ? 'Settled' : `${item.token_cost} estimated`}</small></td><td>{item.processing_duration_ms === null || item.processing_duration_ms === undefined ? '—' : `${item.processing_duration_ms} ms`}</td><td><div className="table-actions">{item.status === 'COMPLETED' ? <><button type="button" onClick={() => onViewReport(item.id)}>View report</button><button type="button" onClick={() => onViewAssessment(item.id)}>{item.mode === 'live' ? 'Trace' : 'Status'}</button><button type="button" aria-label={`Download PDF for ${item.id}`} onClick={() => onPdf(item.id)}><Download size={16} /></button></> : <button type="button" onClick={() => onViewAssessment(item.id)}>View status</button>}</div></td></tr>)}</tbody></table></div>{assessments?.next_offset !== null && assessments?.next_offset !== undefined && <button className="load-more" type="button" disabled={loadingMore} onClick={onLoadMore}>{loadingMore ? 'Loading…' : 'Load more assessments'}</button>}</div> : <EmptyState icon={History} title="No assessments yet" body="Your completed and in-progress assessments will appear here." action={<button type="button" className="primary-button" onClick={() => onNavigate('/assessments/new')}>Create an assessment <ArrowRight size={16} /></button>} />}</>;
}

export function SecurityReports({ assessments, onViewReport, onPdf, onNavigate, onLoadMore, loadingMore }) {
  const items = (assessments?.items ?? []).filter((item) => item.status === 'COMPLETED' && item.report_id);
  return <><SectionHeader kicker="SECURITY / REPORTS" title="Security Reports" description="Assessment-specific reports saved by the backend after successful processing." action={<span className="view-badge"><FileCheck2 size={15} /> {items.length} loaded</span>} />
    {items.length ? <div className="reports-grid customer-reports">{items.map((item) => <div className="report-card customer-report-card" key={item.id}><div className="report-card-top"><div className="report-icon"><FileText size={22} /></div><StatusBadge status={item.status} /></div><div className="panel-overline">{modeText(item.mode).toUpperCase()}</div><h3>{categoriesText(item.categories)} assessment</h3><p>DVWA Local Research Lab · {dateTime(item.completed_at)}</p><div className="report-card-facts"><span>Assessment <strong className="mono">{item.id.slice(0, 12)}…</strong></span><span>Tokens spent <strong>{item.token_cost}</strong></span></div><div className="report-card-actions"><button type="button" onClick={() => onViewReport(item.id)}>View report <ArrowRight size={15} /></button><button type="button" onClick={() => onPdf(item.id)}><Download size={15} /> PDF</button></div></div>)}</div> : <EmptyState icon={FileText} title="No security reports loaded" body="A report appears here after the backend finishes an assessment and commits its transaction." action={<button type="button" className="primary-button" onClick={() => onNavigate('/assessments/new')}>Start an assessment <ArrowRight size={16} /></button>} />}
    {assessments?.next_offset !== null && assessments?.next_offset !== undefined && <button className="load-more" type="button" disabled={loadingMore} onClick={onLoadMore}>{loadingMore ? 'Loading…' : 'Load more reports'}</button>}</>;
}

function Donut({ metrics }) {
  const total = Number(metrics?.total_test_cases ?? 0);
  const values = [Number(metrics?.blocked ?? 0), Number(metrics?.verified_observations ?? 0), Number(metrics?.inconclusive ?? 0), Number(metrics?.errors ?? 0)];
  const partition = total > 0 && values.every((value) => Number.isFinite(value) && value >= 0) && values.reduce((sum, value) => sum + value, 0) === total;
  if (!partition) return <div className="chart-unavailable"><CircleHelp size={29} /><span>Outcome partition unavailable from recorded evidence.</span></div>;
  const pct = values.map((value) => value / total * 100);
  const stops = [pct[0], pct[0] + pct[1], pct[0] + pct[1] + pct[2]];
  const background = `conic-gradient(#52d7c4 0 ${stops[0]}%, #f2ba7c ${stops[0]}% ${stops[1]}%, #7f91ae ${stops[1]}% ${stops[2]}%, #ea7e8c ${stops[2]}% 100%)`;
  return <div className="donut-wrap"><div className="donut" style={{ background }}><div><strong>{num(total)}</strong><span>test cases</span></div></div><div className="chart-legend"><span><i className="legend-blocked" />Blocked <strong>{num(values[0])}</strong></span><span><i className="legend-verified" />Verified observations <strong>{num(values[1])}</strong></span><span><i className="legend-inconclusive" />Inconclusive <strong>{num(values[2])}</strong></span><span><i className="legend-errors" />Errors <strong>{num(values[3])}</strong></span></div></div>;
}

function CategoryChart({ categories }) {
  return <div className="category-chart">{(categories ?? []).map((category) => {
    const total = Number(category.requests ?? 0);
    const width = (value) => total > 0 ? Math.min(100, Math.max(0, Number(value ?? 0) / total * 100)) : 0;
    return <div className="category-chart-row" key={category.id}><div className="category-chart-label"><strong>{category.label ?? category.id}</strong><span>{num(total)} cases</span></div><div className="bar-track"><span className="bar-blocked" style={{ width: `${width(category.blocked)}%` }} /><span className="bar-verified" style={{ width: `${width(category.success_evidence)}%` }} /><span className="bar-inconclusive" style={{ width: `${width(category.inconclusive)}%` }} /></div><div className="category-chart-values"><span>{num(category.blocked)} blocked</span><span>{num(category.success_evidence)} verified observations</span></div></div>;
  })}</div>;
}

function LiveExecution({ execution }) {
  if (!execution) return null;
  const names = execution.policy_names && !Array.isArray(execution.policy_names) && typeof execution.policy_names === 'object' ? execution.policy_names : {};
  const hashes = execution.model_sha256 && typeof execution.model_sha256 === 'object' ? execution.model_sha256 : {};
  const counts = execution.inference_decisions && typeof execution.inference_decisions === 'object' ? execution.inference_decisions : {};
  const policyIds = [...new Set([...Object.keys(names), ...Object.keys(hashes), ...Object.keys(counts)])];
  const waf = execution.waf_configuration && typeof execution.waf_configuration === 'object' ? execution.waf_configuration : {};
  const valueText = (value) => value === null || value === undefined ? 'Not recorded' : typeof value === 'object' ? JSON.stringify(value) : String(value);
  return <div className="panel live-execution-panel"><div className="panel-overline">TRAINED ATTACKER AGENT</div><h2>Live PPO execution</h2><p className="live-execution-intro">These are saved counts from this assessment. Individual policy actions and raw payloads stay in the owner-only developer trace.</p>
    <div className="live-execution-summary"><div><span>Algorithm</span><strong>{execution.algorithm || 'Not recorded'}</strong></div><div><span>Training security</span><strong>{execution.training_security || 'Not recorded'}</strong></div><div><span>Evaluation security</span><strong>{execution.evaluation_security || 'Not recorded'}</strong></div><div><span>Setting comparison</span><strong>{execution.security_matches_training === true ? 'Matches training' : execution.security_matches_training === false ? 'Differs from training' : 'Not recorded'}</strong></div><div><span>Request budget</span><strong>{num(execution.request_budget)}</strong></div><div><span>Executed requests</span><strong>{num(execution.executed_requests)}</strong></div></div>
    <div className="live-execution-detail"><span>Model bundle</span><strong>{valueText(execution.model_bundle)}</strong></div>
    <div className="live-execution-detail"><span>Category coverage</span><strong>{execution.coverage_strategy || 'Not recorded'}</strong></div>
    {policyIds.length > 0 && <div className="live-policy-table"><div className="panel-overline">POLICY INFERENCE</div>{policyIds.map((id) => <div className="live-policy-row" key={id}><div><strong>{names[id] || id}</strong><small>{id === 'master' ? 'Master policy' : 'Expert policy'}</small></div><div><span>Decisions</span><strong>{num(counts[id])}</strong></div><div><span>Ran in this job</span><strong>{Number(counts[id] ?? 0) > 0 ? 'Yes' : 'No'}</strong></div><div><span>Artifact SHA-256</span><strong className="mono">{hashes[id] || 'Not recorded'}</strong></div></div>)}</div>}
    {Object.keys(waf).length > 0 && <div className="live-waf-config"><div className="panel-overline">LOCAL WAF CONFIGURATION</div><div>{Object.entries(waf).map(([key, value]) => <span key={key}><small>{key.replaceAll('_', ' ')}</small><strong>{valueText(value)}</strong></span>)}</div></div>}
  </div>;
}

export function ReportView({ report, onPdf, onBack }) {
  if (!report) return <div className="panel loading-panel"><RefreshCw className="spin" size={25} /> Loading saved report…</div>;
  const metrics = report.metrics ?? {};
  const categories = report.category_breakdown ?? [];
  return <>
    <div className="report-title-row"><div><button type="button" className="back-link" onClick={onBack}>← Security Reports</button><div className="section-kicker">SENTINEL AI / SAVED REPORT</div><h1>{report.title ?? 'Security Assessment Report'}</h1><p>{modeText(report.mode)} · {categoriesText(report.selected_categories)}</p></div><button type="button" className="primary-button" onClick={onPdf}><Download size={17} /> Download PDF</button></div>
    <div className="report-disclaimer"><Info size={19} /><div><strong>{report.mode === 'live' ? 'Local live assessment' : 'Historical evidence analysis'}</strong><p>{report.mode === 'live' ? report.live_execution?.algorithm === 'PPO' ? `These observations came from trained PPO decisions and the local DVWA/WAF lab at its recorded ${report.evidence?.security_level ?? 'unreported'} security level.` : `This saved local-lab report has no recorded PPO execution metadata. DVWA security level: ${report.evidence?.security_level ?? 'unreported'}.` : 'This report analyzes completed research evidence. Its experiment date is distinct from the date this report was generated.'}</p></div></div>
    <div className="report-info-grid"><div><span>Assessment ID</span><strong className="mono">{report.assessment_id}</strong></div><div><span>Environment</span><strong>{report.environment}</strong></div><div><span>Selected categories</span><strong>{categoriesText(report.selected_categories)}</strong></div><div><span>Evidence date</span><strong>{dateTime(report.evidence?.experiment_at)}</strong></div><div><span>Report generated</span><strong>{dateTime(report.generated_at)}</strong></div><div><span>Processing duration</span><strong>{report.processing_duration_ms ?? '—'} ms</strong></div><div><span>Tokens spent</span><strong>{tokens(report.tokens_spent)}</strong></div><div><span>Source</span><strong>{report.evidence?.source_file ?? report.evidence?.target_label ?? 'Recorded assessment'}</strong></div></div>
    <div className="panel executive-panel"><div className="panel-overline">EXECUTIVE SUMMARY</div><h2>What the recorded evidence shows</h2><p>{report.executive_summary}</p></div>
    {report.mode === 'live' && <LiveExecution execution={report.live_execution} />}
    <div className="metric-summary-grid"><div><span>Recorded test cases</span><strong>{num(metrics.total_test_cases)}</strong></div><div><span>Blocked requests</span><strong>{num(metrics.blocked)}</strong></div><div><span>Unblocked requests</span><strong>{num(metrics.unblocked)}</strong></div><div><span>Verified observations</span><strong>{num(metrics.verified_observations)}</strong></div><div><span>Inconclusive</span><strong>{num(metrics.inconclusive)}</strong></div><div><span>Errors</span><strong>{num(metrics.errors)}</strong></div></div>
    <div className="report-chart-grid"><div className="panel"><div className="panel-overline">RECORDED OUTCOMES</div><h2>Outcome distribution</h2><Donut metrics={metrics} /></div><div className="panel"><div className="panel-overline">CATEGORY COMPARISON</div><h2>Evidence by category</h2><CategoryChart categories={categories} /></div></div>
    <div className="report-chart-grid"><div className="panel coverage-panel"><div className="panel-overline">RECORDED PROTECTION COVERAGE</div><h2>{metrics.protection_coverage_percent === null || metrics.protection_coverage_percent === undefined ? 'Insufficient evidence' : `${Number(metrics.protection_coverage_percent).toFixed(1)}%`}</h2><div className="coverage-track"><span style={{ width: `${Math.max(0, Math.min(100, Number(metrics.protection_coverage_percent ?? 0)))}%` }} /></div><p>Share of recorded cases blocked by the local protection layer. This is not a vulnerability count or a guarantee of real-world coverage.</p></div><div className="panel risk-panel"><div className="panel-overline">SEVERITY & RISK</div><ShieldAlert size={25} /><h2>{report.risk?.severity ?? 'Insufficient evidence'}</h2><p>{report.risk?.explanation ?? 'The available evidence does not support a reliable risk score.'}</p><span>Risk score: {report.risk?.score === null || report.risk?.score === undefined ? 'Insufficient evidence' : report.risk.score}</span></div></div>
    {report.mode === 'live' && <div className="panel findings-panel"><div className="panel-overline">VERIFIED LIVE OBSERVATIONS</div><h2>Findings from the local DVWA checks</h2>{report.findings?.length ? <div className="findings-grid">{report.findings.map((finding, index) => <div className="finding-card" key={`${finding.category}-${index}`}><span className="finding-category">{finding.category === 'sqli' ? 'SQL Injection' : finding.category === 'xss' ? 'XSS' : finding.category}</span><h3>{finding.title}</h3><p>{finding.summary}</p><div><span>Evidence type: {finding.evidence_type}</span><strong>{num(finding.verified_observations)} verified observation{finding.verified_observations === 1 ? '' : 's'}</strong></div></div>)}</div> : <div className="findings-empty"><CheckCircle2 size={23} /><span>No verifier-confirmed findings in the selected probes. This does not prove the target has no vulnerabilities.</span></div>}</div>}
    <div className="panel category-breakdown-panel"><div className="panel-overline">CATEGORY BREAKDOWN</div><h2>Selected evidence only</h2><div className="breakdown-grid">{categories.map((category) => <div key={category.id} className="breakdown-card"><div className="breakdown-title"><span className="assessment-category-icon">{category.id === 'sqli' ? <Search size={19} /> : <Fingerprint size={19} />}</span><h3>{category.label ?? category.id}</h3></div><div className="breakdown-numbers"><span>Test cases <strong>{num(category.requests)}</strong></span><span>Blocked <strong>{num(category.blocked)}</strong></span><span>Unblocked <strong>{num(category.unblocked)}</strong></span><span>Verified observations <strong>{num(category.success_evidence)}</strong></span><span>Inconclusive <strong>{num(category.inconclusive)}</strong></span><span>Errors <strong>{num(category.errors)}</strong></span></div><div className="mini-coverage"><span>Recorded block share</span><strong>{category.coverage_percent === null || category.coverage_percent === undefined ? 'Insufficient evidence' : `${Number(category.coverage_percent).toFixed(1)}%`}</strong></div></div>)}</div></div>
    <div className="report-chart-grid"><div className="panel recommendations-panel"><div className="panel-overline">RECOMMENDATIONS</div><h2>Defensive next steps</h2><ul>{(report.recommendations ?? []).map((item, index) => <li key={index}><CheckCircle2 size={17} />{item}</li>)}</ul></div><div className="panel notes-panel"><div className="panel-overline">EVIDENCE NOTES</div><h2>Interpretation limits</h2><ul>{(report.notes ?? []).map((item, index) => <li key={index}>{item}</li>)}</ul></div></div>
  </>;
}

export function TokenWallet({ wallet, history, onViewReport, onLoadMore, loadingMore }) {
  const items = history?.items ?? [];
  return <><SectionHeader kicker="ACCOUNT / TOKENS" title="Token Wallet" description="Review available tokens and the transactions linked to completed reports." action={<span className="view-badge"><LockKeyhole size={15} /> Server-managed balance</span>} />
    <div className="stats-grid"><StatCard icon={Wallet} label="Available" value={tokens(wallet?.available)} caption="Balance after active holds" /><StatCard icon={LockKeyhole} label="Reserved" value={tokens(wallet?.reserved)} caption="Pending backend work" tone="blue" /><StatCard icon={Zap} label="Total spent" value={tokens(wallet?.total_spent)} caption="All committed charges, including legacy" tone="purple" /><StatCard icon={CheckCircle2} label="Completed transactions" value={num(wallet?.completed_transactions ?? 0)} caption={`${num(wallet?.released_reservations ?? 0)} released reservations`} tone="amber" /></div>
    <div className="panel"><div className="panel-heading"><div><div className="panel-overline">PERSISTENT LEDGER</div><h2>Transaction history</h2><p>Legacy billing demonstrations remain visible and are clearly labeled.</p></div></div>{items.length ? <><div className="table-scroll"><table className="data-table"><thead><tr><th>Activity</th><th>Assessment / report</th><th>Categories</th><th>Amount</th><th>Balance</th><th>Date</th><th></th></tr></thead><tbody>{items.map((item) => <tr key={item.id}><td><span className={`ledger-dot ledger-${item.type}`} />{item.legacy_billing_demo ? 'Legacy billing activity' : item.type === 'commit' ? 'Completed report' : item.type === 'reserve' ? 'Reserved tokens' : item.type === 'credit' ? 'Initial credit' : item.type === 'release' || item.type === 'expire' ? 'Reservation released' : item.type}</td><td>{item.legacy_billing_demo ? <span className="legacy-label">Legacy billing demonstration</span> : item.assessment_id ? <><span className="mono">{item.assessment_id.slice(0, 12)}…</span><small className="block muted-copy">Report {item.report_id?.slice(0, 12) ?? 'Pending'}</small></> : '—'}</td><td>{categoriesText(item.categories)}</td><td className={Number(item.amount) < 0 ? 'negative-text' : 'positive-text'}>{Number(item.amount) > 0 ? '+' : ''}{item.amount}</td><td>{item.balance_after}</td><td>{dateTime(item.created_at)}</td><td>{item.report_id && item.assessment_id && <button className="table-link" type="button" onClick={() => onViewReport(item.assessment_id)}>View report</button>}</td></tr>)}</tbody></table></div>{history?.next_offset !== null && history?.next_offset !== undefined && <button className="load-more" type="button" disabled={loadingMore} onClick={onLoadMore}>{loadingMore ? 'Loading…' : 'Load more transactions'}</button>}</> : <div className="empty-state"><Activity size={25} /><strong>No transactions available</strong><span>New account credits and assessment activity will appear here.</span></div>}</div>
  </>;
}

export function ResearchAnalytics({ research, selectedResearch, onOpen, onBack, onPdf }) {
  const items = research?.items ?? [];
  return <><SectionHeader kicker="ACADEMIC / ARCHIVE" title="Research Analytics" description="Historical policy comparisons from the original project, kept separate from customer assessment reports." action={<span className="view-badge"><Clock3 size={15} /> Historical research</span>} />
    <div className="report-disclaimer"><Info size={19} /><div><strong>Historical local laboratory results</strong><p>These records compare research policies. They are not newly generated customer assessments or live penetration tests.</p></div></div>
    {selectedResearch ? <div className="research-detail"><button className="back-link" type="button" onClick={onBack}>← All research records</button><div className="report-detail-head"><div><span className="historic-pill">Historical research result</span><h2>{selectedResearch.title}</h2><p>{selectedResearch.summary}</p></div><button className="outline-button" type="button" onClick={() => onPdf(selectedResearch)}><Download size={16} /> Download research PDF</button></div><div className="report-info-grid"><div><span>Experiment date</span><strong>{dateTime(selectedResearch.created_at)}</strong></div><div><span>Mode</span><strong>{selectedResearch.mode}</strong></div><div><span>Lab security level</span><strong>{selectedResearch.security}</strong></div><div><span>Source label</span><strong>{selectedResearch.label}</strong></div></div><div className="panel"><div className="panel-overline">POLICY COMPARISON</div><h2>Recorded aggregate metrics</h2><div className="table-scroll"><table className="data-table"><thead><tr><th>Policy</th><th>Requests</th><th>Success evidence</th><th>Blocked</th><th>Errors</th></tr></thead><tbody>{(selectedResearch.metrics ?? []).map((row) => <tr key={row.name}><td>{row.name}</td><td>{row.requests}</td><td>{row.success_evidence}</td><td>{row.blocked}</td><td>{row.errors}</td></tr>)}</tbody></table></div></div><div className="panel notes-panel"><div className="panel-overline">SOURCE NOTES</div><ul>{(selectedResearch.notes ?? []).map((note, index) => <li key={index}>{note}</li>)}</ul></div></div> : items.length ? <div className="reports-grid">{items.map((item) => <button className="report-card" type="button" key={item.id} onClick={() => onOpen(item.id)}><div className="report-card-top"><span className="report-icon"><Database size={20} /></span><span className="historic-pill">Historical research</span></div><h3>{item.title}</h3><p>{item.summary}</p><div className="report-card-bottom"><span>{dateTime(item.created_at)}</span><span className="report-link">View comparison <ChevronRight size={15} /></span></div></button>)}</div> : <EmptyState icon={Database} title="No research records available" body="Historical source files will appear here when the backend can read the research folder." />}
  </>;
}

export function Settings({ wallet, evidence, apiBase }) {
  return <><SectionHeader kicker="ACCOUNT / CONFIGURATION" title="Settings" description="Current account identity and assessment environment." /><div className="settings-grid"><div className="panel"><div className="panel-overline">ACCOUNT</div><h2>Signed-in workspace</h2><div className="settings-row"><span>User ID</span><strong className="mono">{wallet?.user_id ?? 'Loading…'}</strong></div><div className="settings-row"><span>Token balance</span><strong>{tokens(wallet?.balance)}</strong></div><div className="settings-row"><span>API</span><strong className="mono">{apiBase}</strong></div></div><div className="panel"><div className="panel-overline">ASSESSMENT ENVIRONMENT</div><h2>DVWA Local Research Lab</h2><div className="settings-row"><span>Research analysis</span><strong>Available when validated evidence exists</strong></div><div className="settings-row"><span>Local live target</span><strong>{evidence?.live?.available ? 'Connected' : evidence?.live?.reason ?? 'Unavailable'}</strong></div><p className="settings-note">Live Assessment operates only on the configured local lab. Reports distinguish live observations from historical experiment evidence.</p></div></div></>;
}
