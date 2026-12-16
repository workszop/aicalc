// Shared DOM layer for the sub pages (seats, agent). Classic script: load after sub/core.js.
// Exposes globalThis.SubUI. Nothing here touches the DOM at load time, so the file also loads in node's vm.
(function () {
// ─── Constants ───
const LS_LANG = 'edulab-token-cost-lang';
const CURRENCY = 'PLN';
const SVG_NS = 'http://www.w3.org/2000/svg';
const MOBILE_QUERY = '(max-width: 768px)';
const NAV_PAGES = [
  { id: 'pay', href: 'jak-placimy.html', key: 'navPay' },
  { id: 'rag', href: 'index.html', key: 'navRag' },
  { id: 'seats', href: 'seats.html', key: 'navSeats' },
  { id: 'agent', href: 'agent.html', key: 'navAgent' },
];
const T = {
  pl: {
    // nav and page furniture
    navLabel: 'Kalkulatory', navPay: 'Jak płacimy za AI?', navRag: 'Asystent RAG', navSeats: 'Subskrypcje vs API', navAgent: 'Agent / automatyzacja',
    langGroup: 'Język / Language', settingsTitle: 'Ustawienia', settingsDone: 'Gotowe', closeSettings: 'Zamknij ustawienia',
    reset: 'Resetuj', resetDone: 'Przywrócono wartości domyślne.',
    resetConfirm: 'Przywrócić wartości domyślne? Wprowadzone zmiany zostaną utracone.',
    shareLink: 'Kopiuj link', shareCopied: 'Skopiowano link', shareAnnounce: 'Skopiowano link do scenariusza.',
    estimateNote: 'Kwoty netto w PLN, bez VAT. To szacunki, nie oferta.',
    invalidNote: 'Popraw zaznaczone pola – wyniki wrócą, gdy wartości będą poprawne.',
    errNumber: 'Wpisz liczbę.', errInteger: 'Wpisz liczbę całkowitą.', errRange: 'Dozwolony zakres: {min}–{max}.', errEnum: 'Wybierz jedną z opcji.',
    checksTitle: 'Testy kalkulatora', checksResult: 'Wynik: {passed}/{total}.',
    perMonth: '/ mies.',
    // shared fields
    users: 'Liczba osób', workDays: 'Dni robocze w roku', fx: 'Kurs USD/PLN',
  },
  en: {
    navLabel: 'Calculators', navPay: 'How we pay for AI', navRag: 'RAG assistant', navSeats: 'Seats vs API', navAgent: 'Agent / automation',
    langGroup: 'Język / Language', settingsTitle: 'Settings', settingsDone: 'Done', closeSettings: 'Close settings',
    reset: 'Reset', resetDone: 'Defaults restored.',
    resetConfirm: 'Restore default settings? Your changes will be lost.',
    shareLink: 'Copy link', shareCopied: 'Link copied', shareAnnounce: 'Scenario link copied.',
    estimateNote: 'Net amounts in PLN, excluding VAT. These are estimates, not quotes.',
    invalidNote: 'Fix the highlighted fields – the results come back once the values are valid.',
    errNumber: 'Enter a number.', errInteger: 'Enter a whole number.', errRange: 'Allowed range: {min}–{max}.', errEnum: 'Choose one of the options.',
    checksTitle: 'Calculator checks', checksResult: 'Result: {passed}/{total}.',
    perMonth: '/ month',
    users: 'People', workDays: 'Working days per year', fx: 'USD/PLN rate',
  },
};

// ─── State ───
let lang = 'pl';
try { const stored = globalThis.localStorage && globalThis.localStorage.getItem(LS_LANG); if (stored === 'pl' || stored === 'en') lang = stored; } catch (_) {}
try {
  const q = globalThis.location && globalThis.location.search ? new URLSearchParams(globalThis.location.search).get('lang') : null;
  if (q === 'pl' || q === 'en') lang = q;
} catch (_) {}
const langListeners = [];
let resetHandler = null;
let resetGuard = null;
const drawer = { open: false, media: null };

// ─── DOM refs ───
// Resolved lazily (the shell markup is described in the Task 5 report): #app, #settingsPanel, #settingsToggle,
// #settingsClose, #settingsBackdrop, #resultsPanel, #checksPanel, #live, header.edu-header.
const $ = (id) => document.getElementById(id);

// ─── Helpers ───
function t(key, vars) {
  let s = (T[lang] && T[lang][key]) ?? T.pl[key] ?? key;
  if (vars) for (const k in vars) s = s.replaceAll('{' + k + '}', vars[k]);
  return s;
}
const getLang = () => lang;
const locale = () => (lang === 'pl' ? 'pl-PL' : 'en-GB');
function fmtNum(v, d = 0) { return new Intl.NumberFormat(locale(), { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: 'always' }).format(v); }
// An exchange rate: two decimals, up to four when it has them (NBP publishes four).
function fmtRate(v) { return new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 4 }).format(v); }
function money(v, digits) { return fmtNum(v, digits ?? (Math.abs(v) < 10 ? 2 : 0)) + ' ' + CURRENCY; }
function moneyShort(v) {
  const a = Math.abs(v);
  if (a >= 1e6) return fmtNum(v / 1e6, 1) + (lang === 'pl' ? ' mln' : 'M');
  if (a >= 1e3) return fmtNum(v / 1e3, 0) + (lang === 'pl' ? ' tys.' : 'k');
  return fmtNum(v, 0);
}
// Polish plural form for a whole count: 1 -> one, 2-4 / 22-24 ... (not 12-14) -> few, else many.
// English needs only one / other, so pass the plural twice: plural(n, 'chat', 'chats', 'chats').
function plural(n, one, few, many) {
  const a = Math.abs(n);
  if (a === 1) return one;
  const d = a % 10;
  const h = a % 100;
  return d >= 2 && d <= 4 && (h < 12 || h > 14) ? few : many;
}
// Raw number for a data-* attribute: rounded to d decimals, '' for null / non-finite.
function dataNum(v, d = 2) {
  if (v === null || v === undefined || !Number.isFinite(v)) return '';
  const r = Math.round(v * 10 ** d) / 10 ** d;
  return String(Object.is(r, -0) ? 0 : r);
}
function el(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text != null) n.textContent = text;
  return n;
}
function svgEl(tag, attrs = {}, text) {
  const n = document.createElementNS(SVG_NS, tag);
  for (const k in attrs) n.setAttribute(k, attrs[k]);
  if (text != null) n.textContent = text;
  return n;
}
const isVerify = () => new URLSearchParams(location.search).has('verify');
function announce(message) { const live = $('live'); if (live) live.textContent = message; }

function applyI18n(root = document) {
  document.documentElement.lang = lang;
  root.querySelectorAll('[data-t]').forEach((n) => { n.textContent = t(n.dataset.t); });
  root.querySelectorAll('[data-t-aria]').forEach((n) => { n.setAttribute('aria-label', t(n.dataset.tAria)); });
  root.querySelectorAll('.field-error[data-err]').forEach((n) => { n.textContent = errorText(n.dataset.err, n.dataset.min, n.dataset.max); });
  document.querySelectorAll('[data-lang]').forEach((b) => {
    b.classList.toggle('active', b.dataset.lang === lang);
    b.setAttribute('aria-pressed', String(b.dataset.lang === lang));
  });
}
function setLang(next) {
  if (next !== 'pl' && next !== 'en') return;
  lang = next;
  try { localStorage.setItem(LS_LANG, next); } catch (_) {}
  dropLangQuery();
  applyI18n();
  langListeners.forEach((fn) => fn(next));
}
function onLangChange(fn) { langListeners.push(fn); }
// Page scripts register their own strings; pl and en must have the same keys and may not shadow shared ones.
function addStrings(strings) {
  const pl = Object.keys((strings && strings.pl) || {});
  const en = Object.keys((strings && strings.en) || {});
  const missing = pl.filter((k) => !en.includes(k)).concat(en.filter((k) => !pl.includes(k)));
  if (missing.length) throw new Error('addStrings: pl/en key mismatch: ' + missing.join(', '));
  const clash = pl.filter((k) => Object.prototype.hasOwnProperty.call(T.pl, k) && (T.pl[k] !== strings.pl[k] || T.en[k] !== strings.en[k]));
  if (clash.length) throw new Error('addStrings: key already defined: ' + clash.join(', '));
  Object.assign(T.pl, strings.pl);
  Object.assign(T.en, strings.en);
}
function onReset(fn, isDirty) { resetHandler = fn; resetGuard = isDirty || null; }

// ─── Fields ───
function errorText(code, min, max) {
  if (code === 'range') return t('errRange', { min: fmtNum(Number(min), Number(min) % 1 ? 2 : 0), max: fmtNum(Number(max), Number(max) % 1 ? 2 : 0) });
  return t({ number: 'errNumber', integer: 'errInteger', enum: 'errEnum' }[code] || 'errNumber');
}
function fieldKind(node, rule) {
  if (node.matches('input[type="checkbox"]')) return 'checkbox';
  if (node.matches('select')) return 'select';
  if (node.matches('input')) return 'number';
  if (rule.enum) return 'seg';
  throw new Error('Unsupported [data-field] element for ' + node.dataset.field);
}
// opts.isActive(fieldId, state) -> boolean: an invalid field that is not active neither blocks onChange
// nor counts toward body[data-state="invalid"]. Enum / segmented / checkbox commits always reach onChange.
function bindFields(root, schemas, state, onChange, opts = {}) {
  const isActive = opts.isActive || (() => true);
  const ruleOf = (id) => { for (const s of schemas) if (Object.prototype.hasOwnProperty.call(s, id)) return s[id]; return null; };
  const invalid = new Set();
  const entries = [...root.querySelectorAll('[data-field]')].map((node) => {
    const id = node.dataset.field;
    const rule = ruleOf(id);
    if (!rule) throw new Error('No schema for field ' + id);
    const kind = fieldKind(node, rule);
    const error = el('p', { class: 'field-error', id: 'err-' + id });
    (node.closest('.field') || node).after(error);
    node.setAttribute('aria-describedby', [node.getAttribute('aria-describedby'), error.id].filter(Boolean).join(' '));
    if (kind === 'number') {
      if (rule.min !== undefined) node.min = rule.min;
      if (rule.max !== undefined) node.max = rule.max;
      node.step = rule.integer ? '1' : 'any';
      if (!node.getAttribute('inputmode')) node.setAttribute('inputmode', rule.integer ? 'numeric' : 'decimal');
    }
    return { id, node, rule, kind, error };
  });
  const blocking = () => [...invalid].filter((id) => isActive(id, state));
  const syncBody = () => { document.body.dataset.state = blocking().length ? 'invalid' : 'ready'; };
  const markValid = (e) => { e.node.removeAttribute('aria-invalid'); delete e.error.dataset.err; e.error.textContent = ''; };
  const read = (e, source) => {
    if (e.kind === 'checkbox') return e.node.checked;
    if (e.kind === 'select') return e.node.value;
    if (e.kind === 'seg') return source.dataset.value;
    const raw = e.node.value.trim();
    return raw === '' ? NaN : Number(raw);
  };
  const write = (e) => {
    const v = state[e.id];
    if (e.kind === 'checkbox') e.node.checked = Boolean(v);
    else if (e.kind === 'seg') e.node.querySelectorAll('button[data-value]').forEach((b) => {
      b.classList.toggle('active', b.dataset.value === v);
      b.setAttribute('aria-pressed', String(b.dataset.value === v));
    });
    else e.node.value = String(v);
  };
  const commit = (e, source) => {
    const value = read(e, source);
    const res = SubCore.validateValue(e.rule, value);
    if (!res.valid) {
      invalid.add(e.id);
      e.node.setAttribute('aria-invalid', 'true');
      Object.assign(e.error.dataset, { err: res.error, min: e.rule.min ?? '', max: e.rule.max ?? '' });
      e.error.textContent = errorText(res.error, e.rule.min, e.rule.max);
      syncBody();
      return;
    }
    invalid.delete(e.id);
    markValid(e);
    state[e.id] = value;
    if (e.kind === 'seg') write(e);
    syncBody();
    if (e.kind !== 'number' || !blocking().length) onChange(e.id);
  };
  entries.forEach((e) => {
    if (e.kind === 'seg') e.node.addEventListener('click', (ev) => { const b = ev.target.closest('button[data-value]'); if (b && e.node.contains(b)) commit(e, b); });
    else {
      e.node.addEventListener(e.kind === 'number' ? 'input' : 'change', () => commit(e));
      if (e.kind === 'number') e.node.addEventListener('paste', (ev) => {
        const raw = ((ev.clipboardData && ev.clipboardData.getData('text')) || '').trim();
        const norm = raw.replace(/[\s\u00a0]+/g, '').replace(',', '.');
        if (norm !== raw && /^[+-]?(?:(?:\d+(?:\.\d*)?)|(?:\.\d+))$/.test(norm)) { ev.preventDefault(); e.node.value = norm; commit(e); }
      });
    }
  });
  function sync() { invalid.clear(); entries.forEach((e) => { markValid(e); write(e); }); syncBody(); }
  sync();
  return { sync, isValid: () => blocking().length === 0, invalid };
}
function fillSelect(select, options) {
  select.replaceChildren(...options.map((o) => el('option', { value: o.value }, o.label)));
}

// ─── Persistence ───
function persist(key, state) {
  try { localStorage.setItem(key, JSON.stringify(state)); return true; } catch (_) { return false; }
}
function restore(key, schemas, models) {
  let raw = null;
  try { const text = localStorage.getItem(key); raw = text ? JSON.parse(text) : null; } catch (_) { raw = null; }
  return SubCore.loadState(schemas, raw, models);
}

// ─── Render: nav and drawer ───
function renderNav(current, opts = {}) {
  if (opts.onReset) onReset(opts.onReset, opts.isDirty);
  let header = document.querySelector('header.edu-header');
  if (!header) { header = el('header', { class: 'edu-header' }); document.body.prepend(header); }
  const inner = el('div', { class: 'edu-header-inner' });
  const brand = el('a', { class: 'edu-brand', href: 'index.html', 'aria-label': 'edulab' });
  brand.append(el('img', { class: 'edu-logo', alt: '', src: 'assets/edulab-logo.png', width: '64', height: '64' }), el('span', { class: 'edu-wordmark', 'aria-hidden': 'true' }, 'edulab'));
  // opts.title: the page's h1 goes in the bar; a reading page keeps its own heading in the content.
  const title = opts.title ? [el('h1', { class: 'edu-app-title', 'data-t': opts.title })] : [];
  const nav = el('nav', { class: 'sub-nav', 'data-t-aria': 'navLabel' });
  NAV_PAGES.forEach((p) => {
    const a = el('a', { href: p.href, 'data-nav': p.id, 'data-t': p.key });
    if (p.id === current) a.setAttribute('aria-current', 'page');
    nav.append(a);
  });
  const toggle = el('button', { type: 'button', class: 'ghost-btn', id: 'settingsToggle', 'aria-controls': 'settingsPanel', 'aria-expanded': 'false', 'data-t': 'settingsTitle' });
  const reset = el('button', { type: 'button', class: 'ghost-btn', id: 'resetBtn', 'aria-keyshortcuts': 'Alt+R', 'data-t': 'reset' });
  const seg = el('div', { class: 'edu-seg', role: 'group', 'data-t-aria': 'langGroup' });
  seg.append(el('button', { type: 'button', 'data-lang': 'pl' }, 'PL'), el('button', { type: 'button', 'data-lang': 'en' }, 'EN'));
  // opts.tools === false: a page without settings (the explainer) gets no settings or reset button.
  if (opts.tools === false) inner.append(brand, nav, el('span', { class: 'header-spacer' }), seg);
  else inner.append(brand, ...title, nav, el('span', { class: 'header-spacer' }), toggle, reset, seg);
  header.replaceChildren(inner);
  seg.addEventListener('click', (e) => { const b = e.target.closest('[data-lang]'); if (b) setLang(b.dataset.lang); });
  reset.addEventListener('click', runReset);
  toggle.addEventListener('click', () => setDrawer(true));
  initDrawer();
  if (!renderNav.wired) { document.addEventListener('keydown', onKeydown); renderNav.wired = true; }
  applyI18n();
  return header;
}
function runReset() {
  if (!resetHandler) return;
  const dirty = (resetGuard ? resetGuard() : false) || Boolean(document.body && document.body.dataset.state === 'invalid');
  if (dirty && typeof globalThis.confirm === 'function' && !globalThis.confirm(t('resetConfirm'))) return;
  resetHandler();
  try { if (globalThis.history && globalThis.location) globalThis.history.replaceState(null, '', globalThis.location.pathname); } catch (_) {}
  announce(t('resetDone'));
}

function copyText(text) {
  if (globalThis.navigator && globalThis.navigator.clipboard && typeof globalThis.navigator.clipboard.writeText === 'function') {
    return globalThis.navigator.clipboard.writeText(text).catch(() => fallbackCopy(text));
  }
  return Promise.resolve(fallbackCopy(text));
}
function fallbackCopy(text) {
  try {
    const ta = el('textarea', { readonly: '', style: 'position:fixed;opacity:0;pointer-events:none' });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    document.execCommand('copy');
    ta.remove();
  } catch (_) {}
}
// A shared link holds only until the first edit: from then on the autosave is the newer copy, and leaving the
// parameters in the address would bring the old values back on reload. lang stays until the language is switched.
function dropSharedQuery(keep = ['lang', 'verify', 'pricesUrl']) {
  try {
    const cur = new URLSearchParams(globalThis.location.search);
    const extra = [...cur.keys()].filter((k) => !keep.includes(k));
    if (!extra.length) return;
    extra.forEach((k) => cur.delete(k));
    const qs = cur.toString();
    globalThis.history.replaceState(null, '', globalThis.location.pathname + (qs ? '?' + qs : ''));
  } catch (_) {}
}
function dropLangQuery() {
  try {
    const cur = new URLSearchParams(globalThis.location.search);
    if (!cur.has('lang')) return;
    cur.delete('lang');
    const qs = cur.toString();
    globalThis.history.replaceState(null, '', globalThis.location.pathname + (qs ? '?' + qs : ''));
  } catch (_) {}
}
function mountShare(opts) {
  const after = opts.after || $('resetBtn');
  if (!after) return null;
  const btn = el('button', { type: 'button', class: 'ghost-btn', id: 'shareBtn', 'data-t': 'shareLink' }, t('shareLink'));
  after.after(btn);
  let timer = null;
  btn.addEventListener('click', () => {
    const qs = opts.buildQuery();
    const base = globalThis.location.origin && globalThis.location.origin !== 'null'
      ? globalThis.location.origin + globalThis.location.pathname
      : globalThis.location.href.split('?')[0].split('#')[0];
    const url = base + qs;
    try { globalThis.history.replaceState(null, '', globalThis.location.pathname + qs); } catch (_) {}
    btn.dataset.copied = 'true';
    btn.dataset.url = url;
    btn.textContent = t('shareCopied');
    clearTimeout(timer);
    timer = setTimeout(() => { delete btn.dataset.copied; btn.textContent = t('shareLink'); }, 1800);
    copyText(url);
    announce(t('shareAnnounce'));
  });
  onLangChange(() => { btn.textContent = t(btn.dataset.copied === 'true' ? 'shareCopied' : 'shareLink'); });
  return btn;
}
function initDrawer() {
  const panel = $('settingsPanel');
  if (!panel || drawer.media) return;
  drawer.media = window.matchMedia(MOBILE_QUERY);
  const close = $('settingsClose');
  const backdrop = $('settingsBackdrop');
  if (close) close.addEventListener('click', () => setDrawer(false));
  if (backdrop) backdrop.addEventListener('click', () => setDrawer(false));
  drawer.media.addEventListener('change', () => setDrawer(false, false));
  syncDrawer();
}
function syncDrawer() {
  const app = $('app');
  const panel = $('settingsPanel');
  if (!app || !panel) return;
  const open = Boolean(drawer.media && drawer.media.matches && drawer.open);
  app.dataset.settings = open ? 'open' : 'closed';
  const toggle = $('settingsToggle');
  if (toggle) toggle.setAttribute('aria-expanded', String(open));
  const backdrop = $('settingsBackdrop');
  if (backdrop) backdrop.hidden = !open;
  const results = $('resultsPanel');
  if (results) results.inert = open;
  const header = document.querySelector('header.edu-header');
  if (header) header.inert = open;
  if (open) { panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true'); }
  else { panel.removeAttribute('role'); panel.removeAttribute('aria-modal'); }
}
function setDrawer(open, restoreFocus = true) {
  drawer.open = Boolean(open && drawer.media && drawer.media.matches);
  syncDrawer();
  if (drawer.open) { const c = $('settingsClose'); if (c) c.focus(); }
  else if (restoreFocus && drawer.media && drawer.media.matches) { const tg = $('settingsToggle'); if (tg) tg.focus(); }
}
function trapFocus(e) {
  const panel = $('settingsPanel');
  const items = [...panel.querySelectorAll('button, input, select, summary, a[href], [tabindex="0"]')]
    .filter((n) => {
      // Controls inside a closed fold still report rectangles in Chrome; only its summary can take focus.
      const fold = n.closest('details:not([open])');
      return !n.disabled && n.getClientRects().length > 0 && (!fold || (n.tagName === 'SUMMARY' && n.parentElement === fold));
    });
  if (!items.length) { e.preventDefault(); return; }
  const first = items[0];
  const last = items[items.length - 1];
  const inside = panel.contains(document.activeElement);
  if (e.shiftKey && (document.activeElement === first || !inside)) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && (document.activeElement === last || !inside)) { e.preventDefault(); first.focus(); }
}
function onKeydown(e) {
  if (e.altKey && !e.ctrlKey && !e.metaKey && (e.code === 'KeyR' || e.key === 'r' || e.key === 'R')) { e.preventDefault(); runReset(); return; }
  if (drawer.open && e.key === 'Escape') { e.preventDefault(); setDrawer(false); return; }
  if (drawer.open && e.key === 'Tab') { trapFocus(e); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest && e.target.closest('input, select, textarea')) return;
  if (e.key === 'l' || e.key === 'L') setLang(lang === 'pl' ? 'en' : 'pl');
}

// ─── Verify ───
function runChecks(checks) {
  const panel = $('checksPanel');
  if (!panel) return null;
  const passed = checks.filter((c) => c.pass).length;
  const summary = el('summary', { 'data-t': 'checksTitle' });
  const status = el('p', { id: 'checksStatus', role: 'status' }, t('checksResult', { passed, total: checks.length }));
  const list = el('ul', { id: 'checksResults' });
  list.append(...checks.map((c) => el('li', { 'data-check': c.name, 'data-pass': String(Boolean(c.pass)) }, `${c.pass ? '✓' : '✗'} ${c.name}${c.detail !== undefined && c.detail !== '' ? ': ' + c.detail : ''}`)));
  panel.replaceChildren(summary, status, list);
  Object.assign(panel.dataset, { passed: String(passed), total: String(checks.length), state: passed === checks.length && checks.length > 0 ? 'pass' : 'fail' });
  panel.hidden = false;
  panel.open = true;
  applyI18n(panel);
  return { passed, total: checks.length };
}

// ─── Exports ───
globalThis.SubUI = {
  T, LS_LANG, NAV_PAGES, t, addStrings, getLang, setLang, onLangChange, onReset, applyI18n,
  money, moneyShort, fmtNum, fmtRate, plural, dataNum, el, svgEl, announce, isVerify,
  bindFields, fillSelect, persist, restore,
  renderNav, mountShare, dropSharedQuery, setDrawer, runChecks,
};
})();
