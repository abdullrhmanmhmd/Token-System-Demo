import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle, ArrowRight, CheckCircle2, ChevronRight, Database, Eye, EyeOff,
  Info, LockKeyhole, LogOut, Menu, RefreshCw, ShieldCheck, X,
} from 'lucide-react';
import { api, apiBlob, API_BASE_URL, requestKey } from './api';
import {
  NAV, Dashboard, NewAssessment, AssessmentProgress, AssessmentHistory,
  SecurityReports, ReportView, TokenWallet, ResearchAnalytics, Settings,
} from './Views';

function parseRoute() {
  const parts = window.location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  if (parts[0] === 'assessments' && parts[1] === 'new') return { kind: 'new' };
  if (parts[0] === 'assessments' && parts[1]) return { kind: 'assessment', id: parts[1] };
  if (parts[0] === 'assessments') return { kind: 'history' };
  if (parts[0] === 'reports' && parts[1]) return { kind: 'report', id: parts[1] };
  if (parts[0] === 'reports') return { kind: 'reports' };
  if (parts[0] === 'wallet') return { kind: 'wallet' };
  if (parts[0] === 'research' && parts[1]) return { kind: 'research_detail', id: parts[1] };
  if (parts[0] === 'research') return { kind: 'research' };
  if (parts[0] === 'settings') return { kind: 'settings' };
  return { kind: 'dashboard' };
}

function Brand({ compact = false }) {
  return <span className={`platform-brand ${compact ? 'platform-brand-compact' : ''}`}><span className="brand-mark"><ShieldCheck size={21} /></span><span>sentinel<span className="brand-dot">.</span><small>AI SECURITY</small></span></span>;
}

function AuthScreen({ onAuth, busy, error, setError }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  return <div className="auth-layout"><div className="auth-story"><div className="auth-brand"><Brand /></div><div className="auth-story-content"><div className="eyebrow"><span className="eyebrow-dot" /> SECURITY ASSESSMENT PLATFORM</div><h1>Clear evidence.<br />Confident decisions.</h1><p>Configure a security assessment, follow verified processing, and return to an independent report whenever you need it.</p><div className="auth-proof-grid"><div><ShieldCheck size={20} /><strong>Verified scope</strong><span>SQL injection and XSS evidence</span></div><div><Database size={20} /><strong>Saved reports</strong><span>Assessment-specific snapshots</span></div><div><LockKeyhole size={20} /><strong>Fair billing</strong><span>Charge only on completion</span></div></div></div><div className="auth-footer"><span className="small-pulse" /> Local DVWA research lab</div></div><div className="auth-form-area"><div className="auth-card"><div className="mobile-brand"><Brand /></div><div className="auth-card-icon"><LockKeyhole size={24} /></div><div className="section-kicker">SENTINEL AI / SECURE ACCESS</div><h2>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h2><p className="auth-subtitle">{mode === 'login' ? 'Sign in to your assessments, reports, and token wallet.' : 'Start with 100 demo tokens and create your first assessment report.'}</p><form onSubmit={(event) => { event.preventDefault(); onAuth(mode, email.trim(), password); }}><label htmlFor="email">Email address</label><input id="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@university.edu" required /><label htmlFor="password">Password</label><div className="password-wrap"><input id="password" type={showPassword ? 'text' : 'password'} minLength={8} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" required /><button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword((value) => !value)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>{error && <div className="inline-error" role="alert"><AlertTriangle size={16} />{error}</div>}<button className="primary-button auth-submit" type="submit" disabled={busy}>{busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'} <ArrowRight size={16} /></button></form><div className="auth-switch">{mode === 'login' ? 'New to Sentinel AI?' : 'Already have an account?'} <button type="button" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError(''); }}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></div><div className="auth-note"><Info size={15} /> Local research environment. Live Assessment targets only the configured DVWA lab.</div></div></div></div>;
}

function Sidebar({ route, navigate, logout, open, setOpen }) {
  const active = route.kind === 'assessment' ? 'history' : route.kind === 'report' ? 'reports' : route.kind === 'research_detail' ? 'research' : route.kind;
  return <>{open && <button className="sidebar-scrim" type="button" aria-label="Close navigation" onClick={() => setOpen(false)} />}<aside className={`sidebar ${open ? 'sidebar-open' : ''}`}><div className="sidebar-head"><Brand compact /><button className="sidebar-close" type="button" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={19} /></button></div><div className="sidebar-label">PLATFORM</div><nav aria-label="Main navigation">{NAV.map(({ id, label, icon: Icon, path }) => <button key={id} type="button" className={`nav-item ${active === id ? 'nav-active' : ''}`} onClick={() => { navigate(path); setOpen(false); }}><Icon size={18} /><span>{label}</span>{active === id && <span className="nav-active-dot" />}</button>)}</nav><div className="sidebar-bottom"><div className="sidebar-info"><div className="small-icon"><ShieldCheck size={18} /></div><strong>DVWA Local Research Lab</strong><p>Saved reports distinguish historical evidence from live local observations.</p></div><button type="button" className="logout-button" onClick={logout}><LogOut size={18} /> Logout</button></div></aside></>;
}

export default function SentinelApp() {
  const [token, setToken] = useState(() => localStorage.getItem('sentinel_demo_token'));
  const [route, setRoute] = useState(parseRoute);
  const [navOpen, setNavOpen] = useState(false);
  const [wallet, setWallet] = useState(null);
  const [pricing, setPricing] = useState(null);
  const [evidence, setEvidence] = useState(null);
  const [history, setHistory] = useState(null);
  const [assessments, setAssessments] = useState(null);
  const [research, setResearch] = useState(null);
  const [selected, setSelected] = useState([]);
  const [mode, setMode] = useState('research');
  const [quote, setQuote] = useState({ cost: 0 });
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState('');
  const [assessment, setAssessment] = useState(null);
  const [report, setReport] = useState(null);
  const [researchDetail, setResearchDetail] = useState(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [trace, setTrace] = useState(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [traceError, setTraceError] = useState('');
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [toast, setToast] = useState(null);

  const navigate = useCallback((path) => {
    window.location.hash = `#${path}`;
    setRoute(parseRoute());
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('sentinel_demo_token');
    localStorage.removeItem('sentinel_active_assessment');
    localStorage.removeItem('sentinel_pending_request');
    setToken(null);
    setWallet(null);
    setAssessments(null);
    setReport(null);
    setTrace(null);
    setError('');
    navigate('/dashboard');
  }, [navigate]);

  useEffect(() => {
    const onHash = () => setRoute(parseRoute());
    window.addEventListener('hashchange', onHash);
    if (!window.location.hash && localStorage.getItem('sentinel_active_assessment')) navigate(`/assessments/${localStorage.getItem('sentinel_active_assessment')}`);
    return () => window.removeEventListener('hashchange', onHash);
  }, [navigate]);

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    const paths = ['/tokens/me', '/tokens/pricing', '/assessments/evidence', '/tokens/history', '/assessments?limit=100', '/reports'];
    const results = await Promise.allSettled(paths.map((path) => api(path, { token })));
    const setters = [setWallet, setPricing, setEvidence, setHistory, setAssessments, setResearch];
    results.forEach((result, index) => { if (result.status === 'fulfilled') setters[index](result.value); });
    const failed = results.find((result) => result.status === 'rejected');
    if (failed?.reason?.status === 401) logout();
    else setError(failed ? failed.reason.message : '');
    setLoading(false);
  }, [token, logout]);

  useEffect(() => { refresh(); }, [refresh]);

  useEffect(() => { setTrace(null); setTraceError(''); }, [route.kind, route.id]);

  useEffect(() => {
    if (!token || !pricing) return;
    const controller = new AbortController();
    setQuoteLoading(true);
    setQuoteError('');
    api('/tokens/estimate', { token, method: 'POST', body: { categories: selected }, signal: controller.signal })
      .then((value) => { if (!controller.signal.aborted) setQuote(value); })
      .catch((err) => { if (err.name !== 'AbortError') { setQuote(null); setQuoteError(err.message); } })
      .finally(() => { if (!controller.signal.aborted) setQuoteLoading(false); });
    return () => controller.abort();
  }, [token, pricing, selected]);

  useEffect(() => {
    if (!token || route.kind !== 'assessment') return;
    let stopped = false;
    let terminalSeen = false;
    const load = async () => {
      try {
        const value = await api(`/assessments/${encodeURIComponent(route.id)}/status`, { token });
        if (stopped) return;
        const next = value.assessment ?? value;
        setAssessment(next);
        if (['COMPLETED', 'FAILED', 'CANCELLED'].includes(next.status) && !terminalSeen) {
          terminalSeen = true;
          localStorage.removeItem('sentinel_active_assessment');
          refresh();
        }
      } catch (err) {
        if (!stopped) { setToast({ tone: 'error', text: err.message }); if (err.status === 401) logout(); }
      }
    };
    setAssessment(null);
    load();
    const timer = window.setInterval(() => { if (!terminalSeen) load(); }, 850);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [route.kind, route.id, token, refresh, logout]);

  useEffect(() => {
    if (!token || route.kind !== 'report') return;
    let cancelled = false;
    setReport(null);
    api(`/assessments/${encodeURIComponent(route.id)}/report`, { token }).then((value) => { if (!cancelled) setReport(value.report ?? value); }).catch((err) => { if (!cancelled) setToast({ tone: 'error', text: err.message }); });
    return () => { cancelled = true; };
  }, [route.kind, route.id, token]);

  useEffect(() => {
    if (!token || route.kind !== 'research_detail') return;
    let cancelled = false;
    setResearchDetail(null);
    api(`/reports/${encodeURIComponent(route.id)}`, { token }).then((value) => { if (!cancelled) setResearchDetail(value.report ?? value); }).catch((err) => { if (!cancelled) setToast({ tone: 'error', text: err.message }); });
    return () => { cancelled = true; };
  }, [route.kind, route.id, token]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 6000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const authenticate = async (authMode, email, password) => {
    setBusy(true);
    setError('');
    try {
      const result = await api(`/auth/${authMode}`, { method: 'POST', body: { email, password } });
      if (!result.access_token) throw new Error('The API did not return an access token.');
      localStorage.setItem('sentinel_demo_token', result.access_token);
      setToken(result.access_token);
      navigate('/dashboard');
      setToast({ tone: 'success', text: authMode === 'register' ? 'Account created. Your assessment workspace is ready.' : 'Signed in successfully.' });
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  };

  const startAssessment = async () => {
    if (!selected.length || busy) return;
    setBusy(true);
    setActionError('');
    const signature = JSON.stringify({ categories: [...selected].sort(), mode });
    let pending;
    try { pending = JSON.parse(localStorage.getItem('sentinel_pending_request') || 'null'); } catch { pending = null; }
    const key = pending?.signature === signature ? pending.key : requestKey();
    localStorage.setItem('sentinel_pending_request', JSON.stringify({ signature, key }));
    try {
      const response = await api('/assessments', { token, method: 'POST', body: { categories: selected, mode, idempotency_key: key } });
      const next = response.assessment ?? response;
      if (!next.id) throw new Error('The API did not return an assessment ID.');
      localStorage.removeItem('sentinel_pending_request');
      localStorage.setItem('sentinel_active_assessment', next.id);
      setAssessment(next);
      navigate(`/assessments/${next.id}`);
      refresh();
    } catch (err) {
      if (err.status) localStorage.removeItem('sentinel_pending_request');
      setActionError(err.message);
      setToast({ tone: 'error', text: err.message });
      refresh();
    } finally { setBusy(false); }
  };

  const cancelAssessment = async (assessmentId) => {
    if (cancelling) return;
    setCancelling(true);
    try {
      await api(`/assessments/${encodeURIComponent(assessmentId)}/cancel`, { token, method: 'POST' });
      const status = await api(`/assessments/${encodeURIComponent(assessmentId)}/status`, { token });
      setAssessment(status.assessment ?? status);
      localStorage.removeItem('sentinel_active_assessment');
      setToast({ tone: 'success', text: 'Assessment cancelled. The active token hold was released.' });
      refresh();
    } catch (err) {
      setToast({ tone: 'error', text: err.message });
      refresh();
    } finally { setCancelling(false); }
  };

  const loadTrace = async (assessmentId) => {
    setTraceLoading(true);
    setTraceError('');
    try {
      const result = await api(`/assessments/${encodeURIComponent(assessmentId)}/trace`, { token });
      setTrace(result);
    } catch (err) { setTraceError(err.message); }
    finally { setTraceLoading(false); }
  };

  const downloadPdf = async (assessmentId) => {
    try {
      const blob = await apiBlob(`/assessments/${encodeURIComponent(assessmentId)}/report/pdf`, { token });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `sentinel-assessment-${assessmentId}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { setToast({ tone: 'error', text: err.message }); }
  };

  const downloadResearch = async (item) => {
    try { const { downloadReportPdf } = await import('./reportPdf'); downloadReportPdf(item); }
    catch (err) { setToast({ tone: 'error', text: err.message }); }
  };

  const loadMore = async (kind) => {
    const current = kind === 'assessments' ? assessments : history;
    if (current?.next_offset === null || current?.next_offset === undefined || loadingMore) return;
    setLoadingMore(true);
    try {
      const path = kind === 'assessments' ? `/assessments?limit=100&offset=${current.next_offset}` : `/tokens/history?limit=100&offset=${current.next_offset}`;
      const next = await api(path, { token });
      const update = (previous) => ({ ...next, items: [...(previous?.items ?? []), ...(next.items ?? [])] });
      if (kind === 'assessments') setAssessments(update);
      else setHistory(update);
    } catch (err) { setToast({ tone: 'error', text: err.message }); }
    finally { setLoadingMore(false); }
  };

  if (!token) return <AuthScreen onAuth={authenticate} busy={busy} error={error} setError={setError} />;

  const navKind = route.kind === 'assessment' ? 'history' : route.kind === 'report' ? 'reports' : route.kind === 'research_detail' ? 'research' : route.kind;
  const pageLabel = NAV.find((item) => item.id === navKind)?.label ?? 'Dashboard';
  const viewReport = (id) => navigate(`/reports/${id}`);
  const viewAssessment = (id) => navigate(`/assessments/${id}`);

  return <div className="app-shell"><Sidebar route={route} navigate={navigate} logout={logout} open={navOpen} setOpen={setNavOpen} /><main className="main-content"><header className="topbar"><div className="topbar-left"><button type="button" className="mobile-menu" aria-label="Open navigation" onClick={() => setNavOpen(true)}><Menu size={23} /></button><span className="topbar-breadcrumb">Sentinel AI</span><ChevronRight size={15} /><strong>{pageLabel}</strong></div><div className="topbar-right"><span className={`api-status ${error ? 'api-disconnected' : ''}`}><span /> {error ? 'API unavailable' : 'API connected'}</span><button type="button" className="icon-button" title="Refresh data" aria-label="Refresh data" onClick={refresh} disabled={loading}><RefreshCw size={18} className={loading ? 'spin' : ''} /></button><div className="avatar">{String(wallet?.user_id ?? 'S').slice(0, 1).toUpperCase()}</div></div></header><div className="content-wrap">
    {toast && <div className={`toast toast-${toast.tone}`} role="status"><span>{toast.tone === 'error' ? <AlertTriangle size={17} /> : <CheckCircle2 size={17} />}</span>{toast.text}<button type="button" aria-label="Dismiss message" onClick={() => setToast(null)}><X size={16} /></button></div>}
    {error && <div className="page-error" role="alert"><AlertTriangle size={17} />{error}<button type="button" onClick={refresh}>Retry</button></div>}
    {route.kind === 'dashboard' && <Dashboard wallet={wallet} assessments={assessments} loading={loading} onNavigate={navigate} onViewReport={viewReport} onViewAssessment={viewAssessment} />}
    {route.kind === 'new' && <NewAssessment pricing={pricing} evidence={evidence} wallet={wallet} selected={selected} setSelected={setSelected} mode={mode} setMode={setMode} quote={quote} quoteLoading={quoteLoading} quoteError={quoteError} onStart={startAssessment} busy={busy} error={actionError} />}
    {route.kind === 'assessment' && <AssessmentProgress assessment={assessment} onViewReport={viewReport} onNavigate={navigate} onCancel={cancelAssessment} cancelling={cancelling} trace={trace} traceLoading={traceLoading} traceError={traceError} onLoadTrace={loadTrace} />}
    {route.kind === 'history' && <AssessmentHistory assessments={assessments} onViewReport={viewReport} onViewAssessment={viewAssessment} onPdf={downloadPdf} onNavigate={navigate} onLoadMore={() => loadMore('assessments')} loadingMore={loadingMore} />}
    {route.kind === 'reports' && <SecurityReports assessments={assessments} onViewReport={viewReport} onPdf={downloadPdf} onNavigate={navigate} onLoadMore={() => loadMore('assessments')} loadingMore={loadingMore} />}
    {route.kind === 'report' && <ReportView report={report} onPdf={() => downloadPdf(route.id)} onBack={() => navigate('/reports')} />}
    {route.kind === 'wallet' && <TokenWallet wallet={wallet} history={history} onViewReport={viewReport} onLoadMore={() => loadMore('history')} loadingMore={loadingMore} />}
    {route.kind === 'research_detail' && !researchDetail ? <div className="panel loading-panel"><RefreshCw className="spin" size={25} /> Loading research record…</div> : (route.kind === 'research' || route.kind === 'research_detail') && <ResearchAnalytics research={research} selectedResearch={researchDetail} onOpen={(id) => navigate(`/research/${id}`)} onBack={() => navigate('/research')} onPdf={downloadResearch} />}
    {route.kind === 'settings' && <Settings wallet={wallet} evidence={evidence} apiBase={API_BASE_URL} />}
    <footer className="main-footer"><span>Sentinel AI · Security Assessment Platform</span><span>DVWA Local Research Lab · Report evidence is saved with each assessment</span></footer>
  </div></main></div>;
}
