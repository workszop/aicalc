#!/usr/bin/env python3
"""Chrome smoke test for the sub pages (seats.html, agent.html, jak-placimy.html).

Reuses the server and headless-Chrome helpers from tests/browser-smoke.py
(loaded with importlib because of the hyphen in its file name).  Interactive
flows run as a script appended to a temporary copy of the page; the script
writes a JSON verdict to ``body[data-sub-smoke]``, which ``--dump-dom`` then
captures.  The shipped pages stay test-unaware.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
from contextlib import contextmanager
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("browser_smoke", Path(__file__).with_name("browser-smoke.py"))
bs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bs)

SmokeFailure = bs.SmokeFailure
SMOKE_MARKER = "data-sub-smoke"
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}

# ─── Injected flows ───
# Shared prelude: expect(), setField(), click() and the verdict writer.
PRELUDE = r"""
const assertions = { n: 0 };
const expect = (cond, msg) => { assertions.n += 1; if (!cond) throw new Error(msg); };
const $ = (sel) => document.querySelector(sel);
const setField = (id, value) => {
  const node = document.querySelector(`[data-field="${id}"]`);
  expect(node, `field ${id} missing`);
  node.value = String(value);
  node.dispatchEvent(new Event(node.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
};
const click = (sel) => { const n = $(sel); expect(n, `control ${sel} missing`); n.click(); };
// Reset asks before it discards changes; headless Chrome has nobody to answer, so the flows answer here.
let confirmAnswer = true, confirmAsked = 0;
window.confirm = () => { confirmAsked += 1; return confirmAnswer; };
const finish = (payload) => document.body.setAttribute('data-sub-smoke', encodeURIComponent(JSON.stringify(payload)));
// The text colour must differ from the background of the nearest card ancestor that paints one.
const visibleOn = (node) => {
  const color = getComputedStyle(node).color;
  let a = node.parentElement;
  while (a) { const bg = getComputedStyle(a).backgroundColor; if (bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent') return color !== bg; a = a.parentElement; }
  return color !== getComputedStyle(document.body).backgroundColor;
};
const viewport = () => ({ width: window.innerWidth, scrollWidth: document.documentElement.scrollWidth });
"""

SEATS_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    const core = SubCore;
    const schemas = [core.SHARED_FIELDS, core.SEAT_FIELDS];
    const cards = $('#seatCards');
    const card = (id) => cards.querySelector(`[data-option="${id}"]`);
    const num = (v) => Number(v);
    const near = (a, b) => Math.abs(num(a) - b) < 0.011;
    expect(document.body.dataset.page === 'seats', 'body[data-page] is not seats');
    expect(document.body.dataset.state === 'ready', 'body[data-state] is not ready on load');
    // defaults
    const wins = cards.querySelectorAll('[data-win="true"]');
    expect(wins.length === 1 && wins[0].dataset.option === 'api', 'default winner is not api');
    expect(near(card('api').dataset.monthly, 803.06), `api monthly ${card('api').dataset.monthly}`);
    expect(near(card('sub').dataset.monthly, 1865.00), `sub monthly ${card('sub').dataset.monthly}`);
    expect(cards.dataset.breakEvenChats === '67.6', `break-even ${cards.dataset.breakEvenChats}`);
    expect(cards.dataset.breakEvenKind === 'from', `break-even kind ${cards.dataset.breakEvenKind}, expected from`);
    const verdictText = () => $('#verdict').textContent;
    expect($('#verdict').getAttribute('aria-live') === 'polite', 'verdict is not a polite live region');
    expect(verdictText() === 'Przy 15 rozmowach dziennie na osobę najtaniej wychodzi API z własnym czatem. Subskrypcja wychodzi taniej niż API od 68 rozmów dziennie na osobę. Lokalnie jest taniej niż subskrypcja przy tym zespole.', `default verdict: ${verdictText()}`);
    expect(/na osobę miesięcznie/.test(card('sub').querySelector('.seat-peruser').textContent), 'per-person line is not "na osobę miesięcznie"');
    // Polish plurals
    expect(SubUI.plural(1, 'a', 'b', 'c') === 'a' && SubUI.plural(2, 'a', 'b', 'c') === 'b' && SubUI.plural(4, 'a', 'b', 'c') === 'b' && SubUI.plural(5, 'a', 'b', 'c') === 'c'
      && SubUI.plural(12, 'a', 'b', 'c') === 'c' && SubUI.plural(22, 'a', 'b', 'c') === 'b' && SubUI.plural(0, 'a', 'b', 'c') === 'c', 'SubUI.plural rules');
    setField('chatsPerDay', 1);
    expect(/^Przy 1 rozmowie dziennie/.test(verdictText()), `singular chats verdict: ${verdictText()}`);
    setField('chatsPerDay', 15);
    // 3 people: seats win and are cheaper than the API at any usage; no contradiction
    setField('users', 3);
    expect(cards.dataset.breakEvenKind === 'always' && cards.dataset.breakEvenChats === '', `users 3: kind ${cards.dataset.breakEvenKind}`);
    expect(card('sub').dataset.win === 'true', 'users 3: seats do not win');
    expect(/najtaniej wychodzi subskrypcja\. Subskrypcja jest tańsza od API przy każdym użyciu\./.test(verdictText()) && !/nie wychodzi taniej/.test(verdictText()), `users 3 verdict contradicts itself: ${verdictText()}`);
    setField('users', 20);
    // plan labels use the page number format
    expect(/25,2 USD/.test($('[data-field="plan"] option[value="m365-copilot"]').textContent), 'PL plan label is not localised');
    const defaults = core.defaultsOf(...schemas);
    ['minPerDay', 'adoption', 'hourlyRate'].forEach((id) => expect(!$(`[data-field="${id}"]`), `seats still has the ${id} field`));
    ['roiOn', 'benefitMonthly', 'setup', 'training', 'ramp', 'horizon'].forEach((id) => expect(!$(`[data-field="${id}"]`), `seats still has the ${id} field`));
    expect(!/zwrot/i.test($('.edu-app-title').textContent + document.title), 'seats head still promises a return');
    // plan source line and note
    const checked = $('#planChecked');
    expect(checked.querySelector('a[target="_blank"][rel~="noopener"]'), 'plan source link missing');
    expect(/2026-11-05/.test(checked.textContent), 'plan checked date missing');
    expect($('#planNote').hidden, 'M365 note visible for the wrong plan');
    setField('plan', 'm365-copilot');
    expect(!$('#planNote').hidden && /Microsoft 365/.test($('#planNote').textContent), 'M365 note missing');
    expect($('#customUsdField').hidden, 'customUsd visible for a known plan');
    setField('plan', 'custom');
    expect(!$('#customUsdField').hidden, 'customUsd hidden for custom plan');
    expect(checked.textContent.trim() === '', 'custom plan must show no price line');
    setField('plan', 'chatgpt-business');
    // a bad customUsd must not block while the plan is not custom
    setField('plan', 'custom');
    setField('customUsd', -1);
    expect(document.body.dataset.state === 'invalid', 'bad customUsd on custom plan must be invalid');
    setField('plan', 'chatgpt-business');
    expect(document.body.dataset.state === 'ready', 'inactive customUsd still blocks');
    setField('plan', 'custom'); setField('customUsd', 30);
    setField('plan', 'chatgpt-business');
    // folded settings: closed at first, named by their values, and never hiding a field with an error
    const fold = $('#localSettings');
    expect(!fold.open && !$('#chatSettings').open && /\d/.test($('#localMeta').textContent) && /\d/.test($('#chatMeta').textContent), 'settings folds');
    // chatsPerDay 40 -> winner equals the core recomputation
    const heavy = Object.assign({}, defaults, { chatsPerDay: 40 });
    click('[data-preset="40"]');
    expect($('[data-field="chatsPerDay"]').value === '40', 'intensive preset did not set chatsPerDay');
    const want = core.computeSeatResults(heavy, core.MODELS);
    const winners = cards.querySelectorAll('[data-win="true"]');
    expect(winners.length === 1 && winners[0].dataset.option === want.winner, `winner ${winners[0] && winners[0].dataset.option}, expected ${want.winner}`);
    expect(near(card('api').dataset.monthly, want.api.monthly) && near(card('sub').dataset.monthly, want.sub.monthly), 'card amounts differ from core');
    // every bar must stand out from its track (WCAG 3:1 for graphics) by its fill or its outline, each in its own colour
    const lum = (c) => { const [r, g, b] = c.match(/[\d.]+/g).slice(0, 3).map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
    const contrast = (a, b) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
    const barColours = new Set();
    document.querySelectorAll('.seat-bar-row').forEach((row) => {
      const fill = getComputedStyle(row.querySelector('.seat-bar-fill'));
      const track = getComputedStyle(row.querySelector('.seat-bar-track')).backgroundColor;
      const outlined = parseFloat(fill.borderTopWidth) >= 1 && fill.borderTopStyle === 'solid' && contrast(fill.borderTopColor, track) >= 3;
      const c = contrast(fill.backgroundColor, track);
      expect(c >= 3 || outlined, `bar ${row.dataset.bar} fill has contrast ${c.toFixed(2)} against its track and no visible outline`);
      expect(contrast(fill.backgroundColor, track) > 1.2, `bar ${row.dataset.bar} fill is nearly the track colour`);
      barColours.add(fill.backgroundColor);
    });
    expect(barColours.size === 3, `bars use ${barColours.size} colours, expected one per option`);
    // ineligible API option: the warning must be readable
    setField('inTok', 800000);
    setField('model', 'Anthropic Claude Haiku 5.5');
    expect(card('api').dataset.eligible === 'false' && card('api').querySelector('.seat-warn'), 'api card did not show the warning');
    expect(!/API od|od API|niż API/.test(verdictText()), `ineligible API still has a break-even sentence: ${verdictText()}`);
    expect(visibleOn(card('api').querySelector('.seat-warn')), 'seats warning has the same colour as its card background');
    setField('model', core.defaultsOf(core.SEAT_FIELDS).model);
    setField('inTok', 3000);
    setField('chatsPerDay', 0);
    expect(!/NaN|Infinity/.test($('#resultsPanel').textContent), 'zero chats produced NaN or Infinity');
    setField('inTok', 0); setField('outTok', 0);
    expect(cards.dataset.breakEvenChats === '' && !/NaN|Infinity/.test($('#resultsPanel').textContent), 'zero tokens must give an empty break-even and no NaN');
    expect(cards.dataset.breakEvenKind === 'never', `zero tokens: kind ${cards.dataset.breakEvenKind}, expected never`);
    expect(/Subskrypcja nie wychodzi taniej niż API przy żadnym użyciu\./.test(verdictText()), `never verdict missing: ${verdictText()}`);
    setField('inTok', 3000); setField('outTok', 700);
    setField('chatsPerDay', 15);
    // language switch keeps numbers
    const monthly = card('sub').dataset.monthly;
    const verdictPl = $('#verdict').textContent;
    click('[data-lang="en"]');
    expect($('#verdict').textContent !== verdictPl && card('sub').dataset.monthly === monthly, 'EN switch changed numbers or did not translate');
    expect(verdictText() === 'At 15 chats per person per day, the API with your own chat is the cheapest. A subscription is cheaper than the API from 68 chats per person per day. Local hosting is cheaper than the subscription for this team.', `EN verdict: ${verdictText()}`);
    expect(/25\.2 USD/.test($('[data-field="plan"] option[value="m365-copilot"]').textContent), 'EN plan label not refreshed on language change');
    expect($('nav a[aria-current="page"]').getAttribute('href') === 'seats.html', 'nav current link wrong');
    click('[data-lang="pl"]');
    if (window.matchMedia('(max-width: 768px)').matches) {
      click('#settingsToggle');
      expect($('#app').dataset.settings === 'open', 'drawer did not open');
      click('#settingsBackdrop');
      expect($('#app').dataset.settings === 'closed', 'backdrop did not close the drawer');
    }
    const vp = viewport();
    const altR = () => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'r', code: 'KeyR', altKey: true, bubbles: true }));
    setField('chatsPerDay', 33);
    confirmAnswer = false; altR();
    expect(confirmAsked === 1 && $('[data-field="chatsPerDay"]').value === '33', 'a declined reset must keep the settings');
    confirmAnswer = true; altR();
    expect($('[data-field="chatsPerDay"]').value === '15' && card('api').dataset.win === 'true', 'Alt+R did not reset');
    // an API model that cannot hold the reply shows no price and no bar
    setField('model', 'Google Gemini 3.8 Flash'); setField('outTok', 70000); setField('users', 250);
    const apiBar = $('.seat-bar-row[data-bar="api"]');
    expect(card('api').dataset.eligible === 'false' && card('api').dataset.monthly === '' && !/\d/.test(card('api').querySelector('.seat-monthly').textContent), 'ineligible API card still shows a price');
    expect(apiBar.dataset.unavailable === 'true' && !apiBar.querySelector('.seat-bar-fill') && !/PLN/.test(apiBar.textContent), 'ineligible API still has a bar');
    expect(card('local').querySelector('[data-warn="over100"]'), 'no warning for GB10 above 100 people');
    setField('users', 100);
    expect(!card('local').querySelector('[data-warn="over100"]'), 'GB10 warning shown at 100 people');
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'r', code: 'KeyR', altKey: true, bubbles: true }));
    finish({ ok: true, assertions: assertions.n, viewport: vp });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""

AGENT_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    const core = SubCore;
    const card = $('#agentCard');
    const near = (a, b) => Math.abs(Number(a) - b) < 0.011;
    expect(document.body.dataset.page === 'agent', 'body[data-page] is not agent');
    expect($('.edu-header h1').textContent === 'Agent / automatyzacja – koszt' && !$('.page-head'), 'the title is not in the bar');
    expect(document.body.dataset.state === 'ready', 'body[data-state] is not ready on load');
    expect(card && near(card.dataset.monthly, 1237.01), `monthly ${card && card.dataset.monthly}`);
    expect(card.dataset.perRun === '0.4685', `per run ${card.dataset.perRun}`);
    expect(card.dataset.eligible === 'true', 'default model not eligible');
    const defaults = core.defaultsOf(core.SHARED_FIELDS, core.AGENT_FIELDS);
    const want = core.computeAgentResults(defaults, core.MODELS);
    // ─── details: DOM contract at the defaults (growing context) ───
    const range = core.agentRange(defaults, core.MODELS);
    expect(card.dataset.annual === SubUI.dataNum(want.annual) && card.dataset.annual === '14844.14', `annual ${card.dataset.annual}`);
    expect(card.dataset.low === SubUI.dataNum(range.low) && card.dataset.high === SubUI.dataNum(range.high), `range ${card.dataset.low}-${card.dataset.high}`);
    expect(Number(card.dataset.low) <= Number(card.dataset.monthly) && Number(card.dataset.monthly) <= Number(card.dataset.high), 'range order');
    expect(/Zwykle od .* do .* \/ mies\./.test($('#rangeLine').textContent) && /od połowy do 1,5 raza kroków/.test(card.textContent), `range line: ${$('#rangeLine').textContent}`);
    expect(/Rocznie/.test(card.textContent), 'per-year block missing');
    const bd = $('#costBreakdown');
    expect(!bd.hidden && ['input', 'output', 'retries', 'tools', 'platform'].every((k) => bd.dataset[k] === SubUI.dataNum(want.breakdown[k])), `breakdown ${JSON.stringify(bd.dataset)}`);
    expect(bd.querySelectorAll('.bd-seg').length === 5 && bd.querySelectorAll('.bd-legend li').length === 5, 'breakdown bar or legend incomplete');
    expect(/Najwięcej kosztuje wejście: 47,0% kosztu miesięcznego\./.test(bd.textContent), `largest-part sentence: ${bd.querySelector('.bd-largest').textContent}`);
    const segBorders = [...bd.querySelectorAll('.bd-seg')].map((n) => { const cs = getComputedStyle(n); return [cs.borderTopWidth, cs.borderRightWidth, cs.borderBottomWidth, cs.borderLeftWidth]; });
    expect(segBorders.every((b) => b.every((w) => w === b[0] && parseFloat(w) > 0)), `segments are not outlined on all sides: ${JSON.stringify(segBorders)}`);
    const st = $('#stepTable');
    expect(st.dataset.steps === '6' && st.dataset.sum === SubUI.dataNum(want.inPerRun + want.outPerRun, 6), `step table ${st.dataset.steps} / ${st.dataset.sum}`);
    expect([...st.querySelectorAll('tbody tr[data-step] td:nth-child(2)')].map((n) => n.textContent).join('|') === '4000|5000|6000|7000|8000|9000'.split('|').map((v) => SubUI.fmtNum(Number(v))).join('|'), 'step inputs are not 4000..9000');
    expect(st.querySelector('tfoot [data-row="total"] td:last-child').textContent === SubUI.money(want.perRun, 4), 'step total differs from the card');
    expect(/ponowienia \(\+10%\)/.test(st.querySelector('tfoot [data-row="retries"]').textContent), 'retries row label');
    expect($('#stepSection').compareDocumentPosition($('#agentSteps')) & Node.DOCUMENT_POSITION_PRECEDING, 'step table is not after the explanation');
    const mt = $('#modelTable');
    const table = core.agentModelTable(defaults, core.MODELS);
    expect(mt.dataset.cheapest === table[0].name && mt.dataset.current === defaults.model, `model table ${mt.dataset.cheapest} / ${mt.dataset.current}`);
    expect(mt.querySelectorAll('tbody tr').length === core.MODELS.length && mt.querySelectorAll('tbody tr[aria-current="true"]').length === 1, 'model table rows or current marker');
    expect(mt.querySelector('tbody tr[aria-current="true"]').dataset.model === defaults.model && /wybrany/.test(mt.querySelector('tbody tr[aria-current="true"]').textContent), 'current model not marked');
    expect($('#scaleTable').dataset.rows === '4' && $('#scaleTable').querySelectorAll('tbody tr').length === 4, 'scale rows');
    expect($('#scaleTable tbody tr').dataset.runs === '100' && $('#scaleTable tbody tr:last-child').dataset.runs === '100000', 'scale runs');
    expect($('#budgetLine').dataset.runs === '1494' && /Za 1\s000 PLN miesięcznie zmieścisz ok\. 1\s494 uruchomienia\./.test($('#budgetLine').textContent), `budget line: ${$('#budgetLine').textContent}`);
    setField('budget', 300);
    expect($('#budgetLine').dataset.runs === '0' && /Budżet nie pokrywa nawet platformy/.test($('#budgetLine').textContent), 'budget below platform');
    setField('budget', 1000);
    // Wybierz picks another model
    click('#modelTable button[data-pick="DeepSeek V4.1 Flash"]');
    expect($('[data-field="model"]').value === 'DeepSeek V4.1 Flash' && mt.dataset.current === 'DeepSeek V4.1 Flash', 'Wybierz did not change the model');
    const ds = core.computeAgentResults(Object.assign({}, defaults, { model: 'DeepSeek V4.1 Flash' }), core.MODELS);
    expect(card.dataset.monthly === SubUI.dataNum(ds.monthly) && mt.querySelector('tbody tr[aria-current="true"]').dataset.model === 'DeepSeek V4.1 Flash', 'card not updated after Wybierz');
    expect(JSON.parse(localStorage.getItem('edulab-aicalc-agent-v1')).model === 'DeepSeek V4.1 Flash', 'Wybierz did not persist');
    setField('model', defaults.model);
    // flat <-> growing
    expect(!$('#toolOutTokField').hidden, 'toolOutTok hidden in growing mode');
    const growingMonthly = card.dataset.monthly;
    click('[data-field="contextMode"] button[data-value="flat"]');
    expect(card.dataset.monthly === '990.83' && card.dataset.monthly !== growingMonthly, `flat monthly ${card.dataset.monthly}`);
    expect($('#toolOutTokField').hidden, 'toolOutTok visible in flat mode');
    setField('toolOutTok', -5);
    expect(document.body.dataset.state === 'ready', 'inactive toolOutTok blocks in flat mode');
    click('[data-field="contextMode"] button[data-value="growing"]');
    expect(document.body.dataset.state === 'invalid', 'bad toolOutTok must block in growing mode');
    setField('toolOutTok', 600);
    expect(card.dataset.monthly === growingMonthly && document.body.dataset.state === 'ready', 'back to growing did not restore');
    // many steps fold the table but the sum covers all of them
    setField('steps', 20);
    const many = core.computeAgentResults(Object.assign({}, defaults, { steps: 20 }), core.MODELS);
    expect(st.dataset.steps === '20' && st.querySelectorAll('tbody tr').length === 9 && st.querySelector('tbody tr.gap-row') && st.querySelector('tbody tr:last-child').dataset.step === '20', 'step table did not fold at 20 steps');
    expect(st.dataset.sum === SubUI.dataNum(many.inPerRun + many.outPerRun, 6), 'folded sum does not cover every step');
    setField('steps', 6);
    // no manual-work comparison, no human review, no hourly rate
    ['manualMonthly', 'savedHours'].forEach((k) => expect(!(k in card.dataset), `card still publishes ${k}`));
    ['manualMin', 'reviewPct', 'reviewMin', 'hourlyRate'].forEach((id) => expect(!$(`[data-field="${id}"]`), `agent still has the ${id} field`));
    expect(!$('#agentBars') && !/Ręcznie|Kontrola człowieka|godzin/i.test($('#app').textContent), 'manual / review copy or bars still on the page');
    expect(/LLM .* · narzędzia .* · platforma/.test(card.textContent), `breakdown is not LLM · narzędzia · platforma: ${card.textContent}`);
    ['roiOn', 'benefitMonthly', 'setup', 'training', 'ramp', 'horizon'].forEach((id) => expect(!$(`[data-field="${id}"]`), `agent still has the ${id} field`));
    expect(!/zwrot/i.test($('.edu-app-title').textContent + document.title) && document.title === 'Agent / automatyzacja – koszt', `agent title: ${document.title}`);
    // steps section: five non-empty items in both languages, switching with the language
    const stepTexts = () => [...document.querySelectorAll('#agentSteps li')].map((li) => li.textContent.trim());
    const stepsPl = stepTexts();
    expect(stepsPl.length === 5 && stepsPl.every((x) => x.length > 0), `agent steps (PL): ${stepsPl.length} items`);
    expect($('#agentSteps h2').textContent.trim() === 'Co agent robi w jednym uruchomieniu' && $('#agentSteps .hint').textContent.trim().length > 0, 'agent steps title or note missing (PL)');
    expect(visibleOn($('#agentSteps li')), 'agent steps text has the same colour as its card background');
    expect(/Obsługa maili|Raport|Faktury/.test($('#presets').textContent) && /przykład/.test($("#settingsPanel").textContent), 'presets or example label missing');
    // preset
    click('[data-preset="report"]');
    expect($('[data-field="runs"]').value === '20' && $('[data-field="steps"]').value === '12', 'report preset values wrong');
    expect($('[data-preset="report"]').getAttribute('aria-pressed') === 'true' && $('[data-preset="mail"]').getAttribute('aria-pressed') === 'false', 'preset aria-pressed wrong');
    setField('runs', 21);
    expect($('[data-preset="report"]').getAttribute('aria-pressed') === 'false', 'preset stays pressed after edit');
    click('[data-preset="mail"]');
    const mailWant = core.computeAgentResults(Object.assign({}, defaults, { runs: 3000, steps: 4 }), core.MODELS);
    click('[data-preset="invoice"]');
    expect($('[data-field="runs"]').value === '800' && $('[data-field="steps"]').value === '5' && $('[data-preset="invoice"]').getAttribute('aria-pressed') === 'true', 'invoice preset values wrong');
    click('[data-preset="mail"]');
    expect($('[data-field="runs"]').value === '3000' && $('[data-field="steps"]').value === '4', 'mail preset values wrong');
    expect(card.dataset.perRun === SubUI.dataNum(mailWant.perRun, 4) && near(card.dataset.monthly, mailWant.monthly), `mail preset per run ${card.dataset.perRun}, expected ${SubUI.dataNum(mailWant.perRun, 4)}`);
    // ineligible model
    setField('inTok', 2000000);
    expect(document.body.dataset.state === 'invalid', 'inTok above schema max must be invalid');
    setField('inTok', 800000);
    expect(card.dataset.eligible === 'true', 'Luna should still fit 800k tokens');
    setField('model', 'Anthropic Claude Haiku 5.5');
    expect(card.dataset.eligible === 'false', `eligible ${card.dataset.eligible} for a context over the model window`);
    expect(/Niedostępne/.test(card.textContent) && /Za długi kontekst/.test(card.textContent), 'ineligible copy missing');
    expect(visibleOn(card.querySelector('.agent-warn')), 'ineligible reason has the same colour as its card background');
    expect(!/NaN|Infinity/.test($('#resultsPanel').textContent), 'NaN in ineligible state');
    expect($('#costBreakdown').hidden && $('#stepSection').hidden && $('#scaleSection').hidden && $('#budgetLine').hidden && $('#budgetLine').dataset.runs === '', 'ineligible: details still visible');
    expect(card.dataset.annual === '' && card.dataset.low === '' && !$('#modelSection').hidden, 'ineligible: card range not cleared or model table hidden');
    const badRow = $('#modelTable tbody tr[aria-current="true"]');
    expect(badRow.dataset.eligible === 'false' && /niedostępny: za długi kontekst/.test(badRow.textContent) && !badRow.querySelector('button'), 'ineligible current row');
    expect($('#modelTable tbody tr:last-child').dataset.eligible === 'false' && $('#modelTable tbody tr').dataset.eligible === 'true', 'ineligible rows are not last');
    setField('model', core.defaultsOf(core.AGENT_FIELDS).model);
    setField('inTok', 4000);
    setField('outTok', 200000);
    expect(card.dataset.eligible === 'false' && /Za długa odpowiedź/.test(card.textContent), 'output-over reason missing');
    setField('outTok', 400);
    expect(card.dataset.eligible === 'true', 'did not recover');
    // zero runs
    setField('runs', 0);
    expect(!/NaN|Infinity/.test($('#resultsPanel').textContent), 'zero runs produced NaN');
    setField('runs', 2000);
    // language
    const monthly = card.dataset.monthly;
    const before = card.textContent;
    click('[data-lang="en"]');
    expect(card.textContent !== before && /LLM .* · tools .* · platform/.test(card.textContent) && card.dataset.monthly === monthly, 'EN switch changed numbers or did not translate');
    const stepsEn = stepTexts();
    expect(stepsEn.length === 5 && stepsEn.every((x) => x.length > 0) && stepsEn.join('|') !== stepsPl.join('|'), `agent steps (EN): ${stepsEn.length} items`);
    expect($('#agentSteps h2').textContent.trim() === 'What the agent does in one run', 'agent steps title missing (EN)');
    expect($('#stepTable thead th').textContent === 'step' && $('#modelTable thead th:nth-child(2)').textContent === 'per run' && /Usually from/.test(card.textContent) && /The largest part is/.test($('#costBreakdown').textContent), 'EN switch did not re-render the details');
    expect($('#scaleTable thead th').textContent === 'runs' && /A budget of/.test($('#budgetLine').textContent), 'EN scale / budget not re-rendered');
    expect($('nav a[aria-current="page"]').getAttribute('href') === 'agent.html', 'nav current link wrong');
    click('[data-lang="pl"]');
    if (window.matchMedia('(max-width: 768px)').matches) {
      click('#settingsToggle');
      expect($('#app').dataset.settings === 'open', 'drawer did not open');
      click('#settingsBackdrop');
      expect($('#app').dataset.settings === 'closed', 'backdrop did not close the drawer');
    }
    const vp = viewport();
    const rp = $('#resultsPanel');
    expect(rp.scrollWidth <= rp.clientWidth + 1, `results panel scrolls sideways: ${rp.scrollWidth} > ${rp.clientWidth}`);
    setField('steps', 7);
    click('[data-field="contextMode"] button[data-value="flat"]');
    setField('budget', 5);
    setField('toolOutTok', 1);
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'r', code: 'KeyR', altKey: true, bubbles: true }));
    expect($('[data-field="steps"]').value === '6' && card.dataset.perRun === '0.4685', 'Alt+R did not reset');
    expect($('[data-field="budget"]').value === '1000' && $('[data-field="toolOutTok"]').value === '600' && $('[data-field="contextMode"] button[data-value="growing"]').getAttribute('aria-pressed') === 'true', 'Alt+R did not reset the new fields');
    finish({ ok: true, assertions: assertions.n, viewport: vp });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""

# Runs before the page scripts: plants a stale state, as an old save from an earlier version would leave it.
# GPT-5.6 Terra was the default until 2026-11-06 and is no longer built in.
SEATS_PLANT_HEAD = """<script>try { localStorage.setItem('edulab-aicalc-seats-v1', '{"model":"OpenAI GPT-5.6 Terra","users":"x"}'); } catch (e) {}</script>"""
SEATS_PLANT_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    expect(document.body.dataset.page === 'seats' && document.body.dataset.state === 'ready', 'planted state did not render ready');
    expect($('[data-field="users"]').value === '20', 'stale users did not fall back to the default');
    expect($('[data-field="model"]').value === SubCore.defaultsOf(SubCore.SEAT_FIELDS).model, 'stale model did not fall back');
    expect($('#seatCards [data-win="true"]').dataset.option === 'api', 'planted state broke the winner');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""

# An agent save from before the labour-cost removal: the removed keys are ignored, the rest is kept.
# It also names GPT-5.6 Luna, the agent default until 2026-11-06, which is no longer built in.
AGENT_PLANT_HEAD = """<script>try { localStorage.setItem('edulab-aicalc-agent-v1', '{"model":"OpenAI GPT-5.6 Luna","hourlyRate":120,"reviewPct":50,"reviewMin":5,"manualMin":30,"runs":500,"roiOn":true,"benefitMonthly":9000,"horizon":24,"setup":1}'); } catch (e) {}</script>"""
AGENT_PLANT_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    expect(document.body.dataset.page === 'agent' && document.body.dataset.state === 'ready', 'old agent save did not render ready');
    expect($('[data-field="runs"]').value === '500', 'old agent save lost runs');
    expect($('[data-field="model"]').value === SubCore.AGENT_FIELDS.model.def, `removed model did not fall back to the default: ${$('[data-field="model"]').value}`);
    const s = SubCore.loadState([SubCore.SHARED_FIELDS, SubCore.AGENT_FIELDS], { runs: 500 }, SubCore.MODELS);
    const want = SubCore.computeAgentResults(s, SubCore.MODELS);
    expect($('#agentCard').dataset.monthly === SubUI.dataNum(want.monthly), `old agent save monthly ${$('#agentCard').dataset.monthly}, expected ${SubUI.dataNum(want.monthly)}`);
    setField('runs', 501);
    const saved = JSON.parse(localStorage.getItem('edulab-aicalc-agent-v1'));
    expect(saved.runs === 501 && !('hourlyRate' in saved) && !('manualMin' in saved) && !('reviewPct' in saved) && !('roiOn' in saved) && !('benefitMonthly' in saved) && !('horizon' in saved), 'the next save still carries removed keys');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""

# ─── Price panel (sub/prices-ui.js) ───
# The feed is the trimmed OpenRouter fixture served by the local test server (?pricesUrl= test hook);
# creator endpoints come from fixtures/endpoints/ next to it. Real data except the Haiku 4.5 creator
# output (5.5 instead of 5), the "normal change" these flows apply.
PRICES_QUERY = "?pricesUrl=fixtures/openrouter-models.json"
# Neither the list nor nbp-usd.json exists in that directory.
PRICES_BAD_QUERY = "?pricesUrl=fixtures/none/missing.json"
PRICES_PRELUDE = PRELUDE + r"""
const until = async (fn, label, ms = 8000) => {
  const t0 = performance.now();
  while (!fn()) { if (performance.now() - t0 > ms) throw new Error('timed out: ' + label); await new Promise((r) => setTimeout(r, 25)); }
};
const panel = () => $('#pricePanel');
const STORE = 'edulab-aicalc-prices-v1';
// every text the live region shows while the update runs
const msgLog = [];
new MutationObserver(() => msgLog.push($('#priceMsg').textContent)).observe(document.body, { subtree: true, childList: true, characterData: true });
"""
AGENT_PRICES_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const card = $('#agentCard');
    const HAIKU = 'Anthropic Claude Haiku 4.5';
    const defaults = SubCore.defaultsOf(SubCore.SHARED_FIELDS, SubCore.AGENT_FIELDS);
    expect(document.body.dataset.prices === 'builtin', `body data-prices ${document.body.dataset.prices}`);
    expect(card.dataset.monthly === '487.64', `built-in monthly ${card.dataset.monthly}`);
    expect(panel() && panel().dataset.state === 'idle', 'panel missing or not idle');
    expect($('#pricesBtn') && $('#modelNote').nextElementSibling === $('#pricesBtn'), 'Ceny modeli button is not under the model field');
    expect($('#pricesBtn').textContent === 'Ceny modeli', `button label ${$('#pricesBtn').textContent}`);
    expect($('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13', `status ${$('#priceStatus').textContent}`);
    expect($('#priceRestore').disabled, 'restore enabled without a store');
    expect(/Ceny pochodzą od twórcy modelu \(np\. DeepSeek, OpenAI, Anthropic\), pobrane przez OpenRouter\./.test($('.pp-intro').textContent), `intro ${$('.pp-intro').textContent}`);
    setField('model', HAIKU);
    if ($('#settingsToggle').offsetParent) click('#settingsToggle'); // on a phone the button is in the settings drawer
    const before = card.dataset.monthly;
    const builtinHaiku = SubCore.MODELS.find((m) => m.name === HAIKU);
    click('#pricesBtn');
    expect(panel().open && document.activeElement === $('#priceFetch'), 'panel did not open with focus on fetch');
    const drawerState = $('#app').dataset.settings;
    panel().dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
    expect($('#app').dataset.settings === drawerState, 'Esc in the price panel closed the settings drawer behind it');
    click('#priceFetch');
    expect(panel().dataset.state === 'loading' && panel().getAttribute('aria-busy') === 'true', `state ${panel().dataset.state} right after fetch`);
    expect($('#priceMsg').getAttribute('aria-live') === 'polite' && /Pobieram/.test($('#priceMsg').textContent), 'loading message');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready', `state ${panel().dataset.state}: ${$('#priceMsg').textContent}`);
    expect(msgLog.includes('Pobieranie cen twórców: 0/17') && msgLog.includes('Pobieranie cen twórców: 17/17'), `progress counter ${JSON.stringify(msgLog.slice(0, 4))}`);
    expect(panel().dataset.progress === '17/17', `data-progress ${panel().dataset.progress}`);
    expect(panel().dataset.changes === '5' && panel().dataset.new === '2' && panel().dataset.missing === '0' && panel().dataset.noCreator === '0', `counts ${panel().dataset.changes}/${panel().dataset.new}/${panel().dataset.missing}/${panel().dataset.noCreator}`);
    expect(!$('#priceChanges [data-flag="big"]') && !$('#priceNoCreator'), 'real creator data: nothing big, no creator price missing');
    const proCtx = $('#priceChanges tr[data-model-id="deepseek-v4-pro"][data-field="ctx"]');
    expect(proCtx && proCtx.querySelector('input').checked && /1\s?000\s?000 → 1\s?048\s?576/.test(proCtx.textContent), `DeepSeek ctx row ${proCtx && proCtx.textContent}`);
    expect($('#priceChanges tr[data-model-id="claude-haiku-4-5-20251001"][data-field="pout"] input').checked, 'a normal change is not pre-checked');
    expect([...document.querySelectorAll('#priceNew input')].every((b) => !b.checked), 'new models are pre-checked');
    expect(/OpenAI GPT-6\.1 Terra/.test($('#priceNew').textContent), 'candidate names missing');
    expect(!$('#priceNew tr[data-openrouter="google/gemini-3.8-flash"]') && SubCore.MODELS.some((m) => m.id === 'gemini-3.8-flash'), 'Gemini 3.8 Flash is a built-in model, not a candidate');
    expect(!$('#priceNew tr[data-openrouter^="qwen/"]'), 'qwen candidate listed');
    expect(panel().getBoundingClientRect().right <= window.innerWidth + 0.5, 'panel wider than the viewport');
    // accept only Claude Haiku 4.5 output 5 -> 5.5 (the rate has its own flow)
    document.querySelectorAll('#priceResults input:checked').forEach((b) => { b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
    expect($('#priceApply').disabled, 'apply enabled with nothing selected');
    const box = $('#priceChanges tr[data-model-id="claude-haiku-4-5-20251001"][data-field="pout"] input');
    box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
    click('#priceApply');
    expect(panel().dataset.state === 'applied', `state after apply ${panel().dataset.state}`);
    const want = SubCore.computeAgentResults(Object.assign({}, defaults, { model: HAIKU }), SubCore.MODELS.map((m) => m.name === HAIKU ? Object.assign({}, builtinHaiku, { pout: 5.5 }) : m));
    expect(card.dataset.monthly === SubUI.dataNum(want.monthly) && card.dataset.monthly !== before, `monthly after apply ${card.dataset.monthly}, expected ${SubUI.dataNum(want.monthly)} (before ${before})`);
    expect($(`#modelTable tr[data-model="${HAIKU}"]`).dataset.monthly === SubUI.dataNum(want.monthly), 'model table not recomputed');
    expect(SubCore.MODELS.find((m) => m.id === 'deepseek-v4-pro').ctx === 1000000, 'an unselected change was applied');
    expect(document.body.dataset.prices === 'openrouter' && /^Zaktualizowane z OpenRouter \d{4}-\d{2}-\d{2}$/.test($('#priceStatus').textContent), 'status after apply');
    const store = JSON.parse(localStorage.getItem(STORE));
    expect(store.version === 1 && store.changes['claude-haiku-4-5-20251001'].pout === 5.5 && !('deepseek-v4-pro' in store.changes) && store.added.length === 0, `store ${localStorage.getItem(STORE)}`);
    click('#priceClose');
    expect(!panel().open && document.activeElement === $('#pricesBtn'), 'focus not returned to the button');
    // restore
    click('#pricesBtn');
    click('#priceRestore');
    expect(localStorage.getItem(STORE) === null && document.body.dataset.prices === 'builtin' && panel().dataset.state === 'idle', 'restore did not clear the store');
    expect(card.dataset.monthly === before, `restore monthly ${card.dataset.monthly}, expected ${before}`);
    expect(/Przywrócono/.test($('#priceMsg').textContent), 'restore message');
    // English labels
    click('#priceClose');
    click('[data-lang="en"]');
    expect($('#pricesBtn').textContent === 'Model prices' && $('#priceFetch').textContent === 'Fetch current prices and rate', 'EN labels');
    click('[data-lang="pl"]');
    setField('model', defaults.model);
    expect(card.dataset.monthly === '487.64', 'built-in number not back');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""
AGENT_PRICES_ERROR_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const card = $('#agentCard');
    click('#pricesBtn');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'error', `state ${panel().dataset.state}`);
    expect($('#priceMsg').textContent === 'Nie udało się pobrać cen z OpenRouter ani kursu z NBP. Spróbuj później.', `error message ${$('#priceMsg').textContent}`);
    expect(card.dataset.monthly === '487.64' && localStorage.getItem(STORE) === null && document.body.dataset.prices === 'builtin', 'error path changed something');
    expect($('#priceApply').closest('.pp-foot').hidden, 'apply shown on error');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""
# A store saved by an earlier visit (the reload case): applied before the first render.
PRICES_STORE = {"version": 1, "updatedAt": "2026-11-06T08:00:00.000Z", "changes": {"gpt-5.6-luna": {"pout": 2.4, "checkedAt": "2026-11-06"}, "no-such-model": {"pin": 1, "checkedAt": "2026-11-06"}},
                "added": [{"id": "gpt-6-luna", "name": "OpenAI GPT-6 Luna", "openrouter": "openai/gpt-6-luna", "family": "openai", "cls": "standard", "alwaysThinks": False,
                           "pin": 0.1, "pout": 0.5, "ctx": 1050000, "maxOutput": 128000, "checkedAt": "2026-11-06", "source": "https://openrouter.ai/openai/gpt-6-luna", "note": "Dodany z OpenRouter, sprawdź cenę u dostawcy."}]}
PRICES_PLANT_HEAD = "<script>try { localStorage.setItem('edulab-aicalc-prices-v1', " + json.dumps(json.dumps(PRICES_STORE)) + "); } catch (e) {}</script>"
AGENT_PRICES_STORED_FLOW = r"""
<script>
(() => {
""" + PRICES_PRELUDE + r"""
  try {
    const card = $('#agentCard');
    const defaults = SubCore.defaultsOf(SubCore.SHARED_FIELDS, SubCore.AGENT_FIELDS);
    expect(document.body.dataset.prices === 'openrouter', 'stored prices not reported');
    expect(SubCore.MODELS.length === 12 && SubCore.MODELS[11].name === 'OpenAI GPT-6 Luna', 'added model missing or duplicated');
    expect(SubCore.MODELS[0].pout === 2.4, 'stored change not applied');
    const want = SubCore.computeAgentResults(defaults, SubCore.MODELS);
    expect(card.dataset.monthly === SubUI.dataNum(want.monthly) && card.dataset.monthly !== '487.64', `stored monthly ${card.dataset.monthly}`);
    expect($('[data-field="model"] option[value="OpenAI GPT-6 Luna"]'), 'added model not in the select');
    expect($('#modelTable').querySelectorAll('tbody tr').length === 12, 'model table without the added model');
    expect($('#priceStatus').textContent === 'Zaktualizowane z OpenRouter 2026-11-06', `status ${$('#priceStatus').textContent}`);
    // restore brings back the built-in list
    click('#pricesBtn');
    click('#priceRestore');
    expect(SubCore.MODELS.length === 11 && card.dataset.monthly === '487.64' && !$('[data-field="model"] option[value="OpenAI GPT-6 Luna"]'), 'restore did not bring back the built-in list');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""
PRICES_CORRUPT_HEAD = """<script>try { localStorage.setItem('edulab-aicalc-prices-v1', '{"version":1,"changes":{"gpt-5.6-luna":{"pin":-5}}}'); } catch (e) {}</script>"""
AGENT_PRICES_CORRUPT_FLOW = r"""
<script>
(() => {
""" + PRICES_PRELUDE + r"""
  try {
    expect(document.body.dataset.prices === 'builtin' && localStorage.getItem(STORE) === null, 'corrupt store not removed');
    expect($('#agentCard').dataset.monthly === '487.64', 'corrupt store changed the numbers');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""
SEATS_PRICES_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const api = () => $('#seatCards [data-option="api"]').dataset.monthly;
    expect(Math.abs(Number(api()) - 835.70) < 0.011, `built-in api ${api()}`);
    expect($('#h-model').nextElementSibling === $('#pricesBtn'), 'button not under the model field');
    click('#pricesBtn');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.changes === '5', `state ${panel().dataset.state}`);
    const box = [...document.querySelectorAll('#priceNew input')].find((b) => b.closest('tr').dataset.openrouter === 'openai/gpt-6.1-terra');
    box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
    // prices only: the rate has its own flow
    const rate = $('#priceFx input'); rate.checked = false; rate.dispatchEvent(new Event('change', { bubbles: true }));
    click('#priceApply');
    expect(SubCore.MODELS.some((m) => m.id === 'gpt-6.1-terra') && $('[data-field="model"] option[value="OpenAI GPT-6.1 Terra"]'), 'added model not offered');
    expect(SubCore.MODELS.filter((m) => m.family === 'gemini').length === 1, 'Gemini 3.8 Flash stays the only Gemini model');
    expect(Math.abs(Number(api()) - 835.70) < 0.011, 'seats default model changed by unrelated updates');
    setField('model', 'OpenAI GPT-6.1 Terra');
    expect(api() !== '' && api() !== '835.7', `api with the new model ${api()}`);
    click('#priceClose');
    click('#pricesBtn');
    click('#priceRestore');
    expect($('[data-field="model"]').value === SubCore.SEAT_FIELDS.model.def && Math.abs(Number(api()) - 835.70) < 0.011, 'restore did not fall back to the default model');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""

# Narrow phones: the agent page in an iframe 360 / 320 px wide. Tables may scroll inside .table-wrap, the page may not.
# ─── USD/PLN rate (NBP) in the price panel ───
# The rate is fixtures/nbp-usd.json next to the feed: the real NBP answer of 2026-12-12 (4.1325, table 241/A/NBP/2026).
PRICES_NO_FEED_QUERY = "?pricesUrl=fixtures/missing.json"
PRICES_NO_RATE_QUERY = "?pricesUrl=fixtures/no-rate/openrouter-models.json"
AGENT_FX_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const card = $('#agentCard');
    const defaults = SubCore.defaultsOf(SubCore.SHARED_FIELDS, SubCore.AGENT_FIELDS);
    const fxField = () => $('[data-field="fx"]').value;
    const uncheck = (b) => { b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); };
    click('#pricesBtn');
    expect($('#priceFetch').textContent === 'Pobierz aktualne ceny i kurs' && $('#priceRestore').textContent === 'Przywróć ceny wbudowane', 'labels before a fetch');
    expect(/Kurs USD\/PLN to kurs średni NBP \(tabela A\), pobierany razem z cenami\./.test($('.pp-intro').textContent), 'intro does not name NBP');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.fx === 'changed' && panel().dataset.pricesFailed === 'false' && panel().dataset.changes === '5', `ready ${panel().dataset.state} fx ${panel().dataset.fx}`);
    const row = $('#priceFx tr[data-fx-row]');
    expect(row && row.querySelector('input').checked && /3,73 → 4,1325/.test(row.textContent) && /\+10,8%/.test(row.textContent) && !row.querySelector('[data-flag="big"]'), `rate row ${row && row.textContent}`);
    expect($('#priceFx .hint').textContent === 'Kurs średni NBP z 2026-12-11, tabela 241/A/NBP/2026.', `rate source ${$('#priceFx .hint').textContent}`);
    expect(/Kurs NBP: 3,73 → 4,1325\.$/.test($('#priceMsg').textContent), `message ${$('#priceMsg').textContent}`);
    expect($('#priceFx').compareDocumentPosition($('#priceChanges')) & Node.DOCUMENT_POSITION_FOLLOWING, 'the rate is not above the price changes');
    expect(panel().getBoundingClientRect().right <= window.innerWidth + 0.5, 'panel wider than the viewport');
    // the rate alone
    document.querySelectorAll('#priceChanges input:checked').forEach(uncheck);
    expect(!$('#priceApply').disabled, 'apply disabled although the rate is selected');
    click('#priceApply');
    expect(panel().dataset.state === 'applied' && $('#priceMsg').textContent === 'Zastosowano zaznaczone zmiany: 1.', `applied ${panel().dataset.state}: ${$('#priceMsg').textContent}`);
    const want = SubCore.computeAgentResults(Object.assign({}, defaults, { fx: 4.1325 }), SubCore.MODELS);
    expect(fxField() === '4.1325' && card.dataset.monthly === SubUI.dataNum(want.monthly) && card.dataset.monthly !== '487.64', `rate ${fxField()}, monthly ${card.dataset.monthly}`);
    const store = JSON.parse(localStorage.getItem(STORE));
    expect(store.fx.rate === 4.1325 && store.fx.date === '2026-12-11' && store.fx.no === '241/A/NBP/2026' && Object.keys(store.changes).length === 0 && store.added.length === 0, `store ${localStorage.getItem(STORE)}`);
    expect(localStorage.getItem('edulab-aicalc-fx-seen-agent') === store.fx.appliedAt, 'this page did not mark the rate as taken');
    expect(JSON.parse(localStorage.getItem('edulab-aicalc-agent-v1')).fx === 4.1325, 'page state saved without the rate');
    expect(document.body.dataset.prices === 'builtin', 'a rate-only store is reported as updated prices');
    expect($('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13 · kurs NBP 4,1325 z 2026-12-11', `status ${$('#priceStatus').textContent}`);
    expect($('#priceRestore').textContent === 'Przywróć ceny i kurs wbudowane' && !$('#priceRestore').disabled, 'restore label with a stored rate');
    // a second fetch: nothing to change
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'second fetch');
    expect(panel().dataset.fx === 'same' && !$('#priceFx input') && $('#priceFx .pp-ok').textContent === 'Kurs USD/PLN jest aktualny: 4,1325.', `second fetch ${panel().dataset.fx}`);
    click('#priceCancel');
    // English
    click('[data-lang="en"]');
    click('#pricesBtn');
    expect($('#priceFetch').textContent === 'Fetch current prices and rate' && $('#priceStatus').textContent === 'Built-in prices, checked 2026-09-13 · NBP rate 4.1325 of 2026-12-11', `EN ${$('#priceStatus').textContent}`);
    click('[data-lang="pl"]');
    // restore takes the rate back too
    click('#priceRestore');
    expect(fxField() === '3.73' && card.dataset.monthly === '487.64' && localStorage.getItem(STORE) === null, `restore: rate ${fxField()}, monthly ${card.dataset.monthly}`);
    expect($('#priceMsg').textContent === 'Przywrócono ceny i kurs wbudowane.' && $('#priceRestore').textContent === 'Przywróć ceny wbudowane', 'restore message or label');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""
# OpenRouter is down, NBP answers: the rate can still be applied and the price failure is said out loud.
AGENT_FX_ONLY_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    click('#pricesBtn');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.pricesFailed === 'true' && panel().dataset.fx === 'changed', `state ${panel().dataset.state} ${panel().dataset.pricesFailed} ${panel().dataset.fx}`);
    expect($('#priceChanges .pp-err').textContent === 'Nie udało się pobrać cen z OpenRouter. Spróbuj później.' && !$('#priceChanges .pp-ok'), 'the price failure is not shown in the results');
    expect($('#priceMsg').textContent === 'Nie udało się pobrać cen z OpenRouter. Spróbuj później. Kurs NBP: 3,73 → 4,1325.', `message ${$('#priceMsg').textContent}`);
    expect(!$('#priceApply').disabled, 'apply disabled');
    click('#priceApply');
    expect($('[data-field="fx"]').value === '4.1325' && document.body.dataset.prices === 'builtin' && $('#agentCard').dataset.monthly !== '487.64', 'the rate was not applied');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""
# NBP is down, the list answers: prices work, the rate stays and the panel says so.
AGENT_FX_FAILED_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    click('#pricesBtn');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.pricesFailed === 'false' && panel().dataset.fx === 'failed', `state ${panel().dataset.state} ${panel().dataset.pricesFailed} ${panel().dataset.fx}`);
    expect($('#priceFx .pp-err').textContent === 'Nie udało się pobrać kursu z NBP. Kurs zostaje bez zmian: 3,73.', `rate failure ${$('#priceFx') && $('#priceFx').textContent}`);
    expect(/Nie udało się pobrać kursu z NBP\. Kurs zostaje bez zmian: 3,73\.$/.test($('#priceMsg').textContent), `message ${$('#priceMsg').textContent}`);
    expect(!$('#priceFx input') && $('#priceApply').disabled, 'a failed rate can be applied');
    expect($('[data-field="fx"]').value === '3.73' && localStorage.getItem(STORE) === null && $('#agentCard').dataset.monthly === '487.64', 'the failure changed something');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
});
</script>
"""
# A rate accepted on another page: taken once on load, over this page's saved rate.
FX_STORE_TEXT = '{"version":1,"updatedAt":"2026-12-12T09:00:00.000Z","changes":{},"added":[],"fx":{"rate":4.1325,"date":"2026-12-11","no":"241/A/NBP/2026","appliedAt":"2026-12-12T09:00:00.000Z"}}'
FX_PLANT_HEAD = ("<script>try { localStorage.setItem('edulab-aicalc-prices-v1', " + json.dumps(FX_STORE_TEXT) + "); "
                 "localStorage.setItem('edulab-aicalc-seats-v1', '{\"fx\":3.9}'); } catch (e) {}</script>")
SEATS_FX_STORED_FLOW = r"""
<script>
(() => {
""" + PRICES_PRELUDE + r"""
  try {
    const defaults = SubCore.defaultsOf(SubCore.SHARED_FIELDS, SubCore.SEAT_FIELDS);
    const want = SubCore.computeSeatResults(Object.assign({}, defaults, { fx: 4.1325 }), SubCore.MODELS);
    expect($('[data-field="fx"]').value === '4.1325', `rate on load ${$('[data-field="fx"]').value}`);
    expect($('#seatCards [data-option="api"]').dataset.monthly === SubUI.dataNum(want.api.monthly), `api ${$('#seatCards [data-option="api"]').dataset.monthly}`);
    expect(document.body.textContent.includes('kurs 4,1325'), 'the subscription breakdown does not show the rate with four decimals');
    expect(localStorage.getItem('edulab-aicalc-fx-seen-seats') === '2026-12-12T09:00:00.000Z' && JSON.parse(localStorage.getItem('edulab-aicalc-seats-v1')).fx === 4.1325, 'the taken rate was not saved');
    expect(document.body.dataset.prices === 'builtin', 'a rate-only store is reported as updated prices');
    click('#pricesBtn');
    expect($('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13 · kurs NBP 4,1325 z 2026-12-11' && $('#priceRestore').textContent === 'Przywróć ceny i kurs wbudowane', `status ${$('#priceStatus').textContent}`);
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""
# The same store, already taken by this page, and the rate edited by hand afterwards: the edit stays.
FX_SEEN_HEAD = FX_PLANT_HEAD.replace("} catch (e) {}", "localStorage.setItem('edulab-aicalc-fx-seen-seats', '2026-12-12T09:00:00.000Z'); } catch (e) {}")
SEATS_FX_SEEN_FLOW = r"""
<script>
(() => {
""" + PRICES_PRELUDE + r"""
  try {
    expect($('[data-field="fx"]').value === '3.9', `a manual rate was overwritten: ${$('[data-field="fx"]').value}`);
    click('#pricesBtn');
    expect($('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13' && $('#priceRestore').textContent === 'Przywróć ceny wbudowane', `status ${$('#priceStatus').textContent}`);
    click('#priceRestore');
    expect($('[data-field="fx"]').value === '3.9' && localStorage.getItem(STORE) === null && $('#priceMsg').textContent === 'Przywrócono ceny wbudowane.', 'restore touched a manual rate');
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""
PAY_FX_HEAD = "<script>try { localStorage.setItem('edulab-aicalc-prices-v1', " + json.dumps(FX_STORE_TEXT) + "); } catch (e) {}</script>"
PAY_FX_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    const app = $('[data-price="app"]');
    const cheapest = SubCore.SEAT_PLANS.slice().sort((a, b) => a.usd - b.usd)[0];
    expect(app.textContent.includes('przy kursie 4,1325') && app.textContent.includes(SubUI.money(cheapest.usd * 4.1325)), `app price ${app.textContent}`);
    finish({ ok: true, assertions: assertions.n, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""

NARROW_VIEWPORTS = ((360, 800), (320, 700))
NARROW_FRAME_PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<div id="probe"></div><iframe src="{page}?pricesUrl=fixtures/openrouter-models.json" width="{w}" height="{h}" style="border:0;display:block"></iframe>
</body></html>"""
NARROW_SCRIPT = r"""
<script>
window.addEventListener('load', async () => {
  const failures = [];
  const rp = document.querySelector('#resultsPanel');
  const de = document.documentElement;
  if (de.scrollWidth > window.innerWidth) failures.push(`page scrolls sideways: ${de.scrollWidth} > ${window.innerWidth}`);
  if (rp.scrollWidth > rp.clientWidth + 1) failures.push(`#resultsPanel scrolls sideways: ${rp.scrollWidth} > ${rp.clientWidth}`);
  const edge = rp.getBoundingClientRect().right;
  const outside = [...rp.querySelectorAll('*')].filter((n) => !n.closest('.table-wrap') && n.getClientRects().length && n.getBoundingClientRect().right > edge + 0.5);
  outside.slice(0, 5).forEach((n) => failures.push(`${n.tagName.toLowerCase()}#${n.id || n.className} runs past the panel edge`));
  const wraps = [...rp.querySelectorAll('.table-wrap')];
  if (wraps.length !== 3) failures.push(`expected 3 table wrappers, found ${wraps.length}`);
  wraps.forEach((w) => { if (getComputedStyle(w).overflowX !== 'auto') failures.push('a table wrapper does not scroll'); if (w.getBoundingClientRect().right > edge + 0.5) failures.push('a table wrapper is wider than the panel'); });
  // On a phone the model table is stacked, so every pick button is visible without scrolling the table sideways.
  const picks = [...rp.querySelectorAll('#modelTable button[data-pick]')];
  if (!picks.length) failures.push('no Wybierz buttons in the model table');
  picks.forEach((btn) => { if (btn.getBoundingClientRect().right > edge + 0.5) failures.push(`Wybierz for ${btn.dataset.pick} is off-screen`); });
  const mtWrap = rp.querySelector('#modelTable').closest('.table-wrap');
  if (mtWrap && mtWrap.scrollWidth > mtWrap.clientWidth + 1) failures.push('the model table still scrolls sideways on a phone');
  // the price panel at this width: open, load the fixture, nothing outside the viewport except inside .pp-wrap
  document.getElementById('pricesBtn').click();
  document.getElementById('priceFetch').click();
  for (let i = 0; i < 300 && document.getElementById('pricePanel').dataset.state === 'loading'; i++) await new Promise((r) => setTimeout(r, 25));
  const pp = document.getElementById('pricePanel');
  if (pp.dataset.state !== 'ready') failures.push(`price panel state ${pp.dataset.state}`);
  const ppRect = pp.getBoundingClientRect();
  if (ppRect.left < 0 || ppRect.right > window.innerWidth + 0.5) failures.push(`price panel ${Math.round(ppRect.left)}-${Math.round(ppRect.right)} outside ${window.innerWidth}px`);
  [...pp.querySelectorAll('*')].filter((n) => !n.closest('.pp-wrap') && n.getClientRects().length && n.getBoundingClientRect().right > ppRect.right + 0.5)
    .slice(0, 5).forEach((n) => failures.push(`price panel: ${n.tagName.toLowerCase()}#${n.id || n.className} runs past the panel edge`));
  window.parent.document.getElementById('probe').setAttribute('data-narrow-smoke', encodeURIComponent(JSON.stringify({
    ok: failures.length === 0, failures, width: window.innerWidth,
    scrolling: wraps.filter((w) => w.scrollWidth > w.clientWidth).length,
  })));
});
</script>
"""


def run_narrow(browser, page: str, lines: list[str]) -> None:
    with page_fixture(page, NARROW_SCRIPT) as root:
        for w, h in NARROW_VIEWPORTS:
            (root / f"frame-{w}.html").write_text(NARROW_FRAME_PAGE.format(page=page, w=w, h=h), encoding="utf-8")
        with bs.local_server(root) as server:
            for width, height in NARROW_VIEWPORTS:
                label = f"{page} narrow {width}px"
                url = f"http://127.0.0.1:{server.server_port}/frame-{width}.html"
                bs.probe_http(url)
                probe = parse(bs.run_browser(browser, url, label, window_size=(max(width, 500), height + 100), virtual_time_ms=15000), label).get("#probe", {})
                encoded = probe.get("data-narrow-smoke", "")
                if not encoded:
                    raise SmokeFailure(f"{label}: the narrow probe emitted nothing")
                payload = json.loads(unquote(encoded))
                if int(payload.get("width", 0)) != width:
                    raise SmokeFailure(f"{label}: viewport is {payload.get('width')}px, expected {width}px")
                if payload.get("ok") is not True:
                    raise SmokeFailure(f"{label}: " + "; ".join(payload.get("failures") or ["unknown failure"]))
                lines.append(f"{label}: no sideways scroll ({payload.get('scrolling')} tables scroll inside their wrapper), price panel fits")


# ─── DOM parsing ───
class AttrParser(HTMLParser):
    """Collect attributes of <body>, <html> and every element with an id."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: dict[str, dict[str, str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag in ("body", "html"):
            self.nodes.setdefault(tag, a)
        if a.get("id"):
            self.nodes.setdefault("#" + a["id"], a)

    handle_startendtag = handle_starttag


def parse(dom: str, label: str) -> dict[str, dict[str, str]]:
    parser = AttrParser()
    try:
        parser.feed(dom)
        parser.close()
    except Exception as error:
        raise SmokeFailure(f"{label}: could not parse DOM: {error}") from error
    return parser.nodes


def check_verify(dom: str, label: str, page: str) -> tuple[int, int]:
    nodes = parse(dom, label)
    body = nodes.get("body", {})
    if body.get("data-page") != page:
        raise SmokeFailure(f"{label}: body data-page={body.get('data-page')!r}, expected {page!r}")
    if body.get("data-state") != "ready":
        raise SmokeFailure(f"{label}: body data-state={body.get('data-state')!r}, expected 'ready'")
    panel = nodes.get("#checksPanel")
    if not panel:
        raise SmokeFailure(f"{label}: no #checksPanel")
    try:
        passed, total = int(panel.get("data-passed", "")), int(panel.get("data-total", ""))
    except ValueError as error:
        raise SmokeFailure(f"{label}: #checksPanel has no numeric data-passed/data-total") from error
    if panel.get("data-state") != "pass" or total <= 0 or passed != total:
        raise SmokeFailure(f"{label}: checks {passed}/{total}, data-state={panel.get('data-state')!r}")
    return passed, total


def check_flow(dom: str, label: str) -> int:
    body = parse(dom, label).get("body", {})
    encoded = body.get(SMOKE_MARKER, "")
    if not encoded:
        raise SmokeFailure(f"{label}: the injected flow emitted no {SMOKE_MARKER} (page script error?)")
    payload = json.loads(unquote(encoded))
    if payload.get("ok") is not True:
        raise SmokeFailure(f"{label}: {payload.get('error')} (after {payload.get('assertions')} assertions)")
    vp = payload["viewport"]
    if int(vp["scrollWidth"]) > int(vp["width"]) + 1:
        raise SmokeFailure(f"{label}: horizontal overflow ({vp['scrollWidth']}px > {vp['width']}px)")
    return int(payload["assertions"])


@contextmanager
def page_fixture(page: str, flow: str, head: str = ""):
    """Yield a temporary copy of the repo's sub pages with ``flow`` injected into ``page``."""

    source = (ROOT / page).read_text(encoding="utf-8")
    if "</body>" not in source:
        raise SmokeFailure(f"{page}: no </body> to inject the flow before")
    with tempfile.TemporaryDirectory(prefix="aicalc-sub-fixture-") as directory:
        root = Path(directory)
        text = source.replace("</body>", flow + "\n</body>", 1)
        if head:
            text = text.replace("</head>", head + "\n</head>", 1)
        (root / page).write_text(text, encoding="utf-8")
        shutil.copytree(ROOT / "sub", root / "sub")
        # Flows check hand-computed numbers, so they run at the rate those were computed with.
        core = root / "sub" / "core.js"
        core.write_text(baseline_rate(core.read_text(encoding="utf-8"), RATE_PATTERN), encoding="utf-8")
        if (ROOT / "assets").is_dir():
            shutil.copytree(ROOT / "assets", root / "assets")
        shutil.copytree(ROOT / "tests" / "fixtures", root / "fixtures")
        yield root


PAY_FLOW = r"""
<script>
(() => {
""" + PRELUDE + r"""
  try {
    const core = SubCore;
    expect(document.body.dataset.page === 'pay', 'body[data-page] is not pay');
    expect(document.body.dataset.state === 'ready', 'body[data-state] is not ready on load');
    expect($('nav a[aria-current="page"]').getAttribute('href') === 'jak-placimy.html', 'nav current link wrong');
    expect(document.querySelectorAll('.sub-nav a').length === 4, 'nav has four links');
    expect(!$('#settingsToggle') && !$('#resetBtn'), 'explainer page shows settings or reset buttons');
    // three options in the diagram, each linked to its card
    const nodes = [...document.querySelectorAll('#payDiagram .pay-node[data-accent]')];
    expect(nodes.length === 3, 'diagram does not have three options');
    nodes.forEach((n) => { const a = n.querySelector('a[href^="#"]'); expect(a && $(a.getAttribute('href')), 'diagram link has no target card'); });
    // prices come from the shared core
    const cheapestPlan = core.SEAT_PLANS.slice().sort((a, b) => a.usd - b.usd)[0];
    expect($('[data-price="app"]').dataset.minUsd === SubUI.dataNum(cheapestPlan.usd), 'app price does not match SEAT_PLANS');
    expect($('[data-price="app"]').textContent.includes(cheapestPlan.name), 'app price does not name the plan');
    const m = core.MODELS.find((x) => x.name === core.SEAT_FIELDS.model.def);
    const chat = core.chatCost(m, { docLang: 'pl', fx: core.SHARED_FIELDS.fx.def }, 3000, 700).perCall;
    expect($('[data-price="api"]').dataset.chatPln === SubUI.dataNum(chat, 4), 'API example chat does not match the core');
    expect(Number($('[data-price="infra"]').dataset.gbMonthly) > 0, 'GB10 monthly cost missing');
    // language switch re-renders the prices and the copy
    const plText = $('[data-price="api"]').textContent;
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'l', bubbles: true }));
    expect(document.documentElement.lang === 'en', 'L did not switch to English');
    expect($('.app-title').textContent === 'How we pay for AI', 'title did not translate');
    expect($('[data-price="api"]').textContent !== plText && $('[data-price="api"]').textContent.includes('per million'), 'prices did not translate');
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'l', bubbles: true }));
    expect(document.documentElement.lang === 'pl', 'L did not switch back to Polish');
    // the comparison table scrolls inside its wrapper; the page itself does not
    const vp = viewport();
    expect(vp.scrollWidth <= vp.width + 1, 'page scrolls sideways');
    finish({ ok: true, assertions: assertions.n, viewport: vp });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions: assertions.n });
  }
})();
</script>
"""


# ─── Runner ───
def run_page(browser, page: str, key: str, flow: str, query: str, lines: list[str], head_flows=()) -> None:
    """Verify (http desktop/mobile, file://), then the injected flow(s) over the same transports."""

    if not (ROOT / page).is_file():
        raise SmokeFailure(f"Repository has no {page}")
    with bs.local_server(ROOT) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        for name, size in VIEWPORTS.items():
            url = f"{base}/{page}?verify=1"
            bs.probe_http(url)
            label = f"{page} verify http {name}"
            passed, total = check_verify(bs.run_browser(browser, url, label, window_size=size), label, key)
            lines.append(f"{label}: checks {passed}/{total}")

    file_url = f"{(ROOT / page).resolve().as_uri()}?verify=1"
    label = f"{page} verify file://"
    passed, total = check_verify(bs.run_browser(browser, file_url, label), label, key)
    lines.append(f"{label}: checks {passed}/{total}")

    for tag, flow_text, head in [("flow", flow, "")] + list(head_flows):
        with page_fixture(page, flow_text, head) as root:
            with bs.local_server(root) as server:
                for name, size in VIEWPORTS.items():
                    label = f"{page} {tag} http {name}"
                    url = f"http://127.0.0.1:{server.server_port}/{page}{query if tag == 'flow' else ''}"
                    bs.probe_http(url)
                    n = check_flow(bs.run_browser(browser, url, label, window_size=size), label)
                    lines.append(f"{label}: {n} assertions")
            label = f"{page} {tag} file://"
            n = check_flow(bs.run_browser(browser, (root / page).resolve().as_uri() + (query if tag == 'flow' else ''), label), label)
            lines.append(f"{label}: {n} assertions")



# ─── Price flows run on the frozen built-in list the OpenRouter fixtures were captured against ───
BASELINE = Path(__file__).resolve().parent / "fixtures" / "baseline"


# The default models of that day, pinned because today's defaults are not on the frozen list.
BASELINE_SEAT_MODEL = "OpenAI GPT-5.6 Terra"
BASELINE_AGENT_MODEL = "OpenAI GPT-5.6 Luna"
BASELINE_INDEX_MODEL = "OpenAI GPT-5.6 Terra"


def _pin_default(text: str, block: str, model: str) -> str:
    import re
    pattern = re.compile(r"(" + re.escape(block) + r"[\s\S]*?model:\s*\{ def: ')[^']*(')")
    out, n = pattern.subn(lambda m: m.group(1) + model + m.group(2), text, count=1)
    if n != 1:
        raise SmokeFailure(f"baseline: no default model in {block}")
    return out


def baseline_core(core_js: str) -> str:
    models = (BASELINE / "core-models.js").read_text(encoding="utf-8").split("\n", 1)[1].rstrip()
    i = core_js.index("const MODELS = [")
    j = core_js.index("];", i) + 2
    out = core_js[:i] + models + core_js[j:]
    out = _pin_default(out, "const SEAT_FIELDS = {", BASELINE_SEAT_MODEL)
    return baseline_rate(_pin_default(out, "const AGENT_FIELDS = {", BASELINE_AGENT_MODEL), RATE_PATTERN)


# The USD/PLN rate of that day: the built-in rate follows NBP, the frozen numbers (487.64, 835.70, 6839.25) do not.
BASELINE_FX = "3.73"
RATE_PATTERN = r"(\bfx:\s*num\()[0-9.]+"


def baseline_rate(text: str, pattern: str) -> str:
    import re
    out, n = re.subn(pattern, lambda m: m.group(1) + BASELINE_FX, text, count=1)
    if n != 1:
        raise SmokeFailure("baseline: no built-in rate to pin")
    return out


def baseline_index(html: str) -> str:
    import re
    csv = (BASELINE / "models.csv").read_text(encoding="utf-8")
    html = re.sub(r'(<script id="csvData"[^>]*>)[\s\S]*?(</script>)', lambda m: m.group(1) + csv + m.group(2), html, count=1)
    html, n = re.subn(r"(const DEFAULTS = \{[\s\S]*?\n  model: ')[^']*(')", lambda m: m.group(1) + BASELINE_INDEX_MODEL + m.group(2), html, count=1)
    if n != 1:
        raise SmokeFailure("baseline: no default model in index.html DEFAULTS")
    return html


def run_prices(browser, lines: list[str]) -> None:
    """Price panel flows over http (the fetch needs a server); async flows get a virtual-time budget."""

    cases = [
        ("agent.html", "prices", AGENT_PRICES_FLOW, "", PRICES_QUERY),
        ("agent.html", "prices-error", AGENT_PRICES_ERROR_FLOW, "", PRICES_BAD_QUERY),
        ("agent.html", "prices-stored", AGENT_PRICES_STORED_FLOW, PRICES_PLANT_HEAD, ""),
        ("agent.html", "prices-corrupt", AGENT_PRICES_CORRUPT_FLOW, PRICES_CORRUPT_HEAD, ""),
        ("seats.html", "prices", SEATS_PRICES_FLOW, "", PRICES_QUERY),
        ("agent.html", "rate", AGENT_FX_FLOW, "", PRICES_QUERY),
        ("agent.html", "rate-only", AGENT_FX_ONLY_FLOW, "", PRICES_NO_FEED_QUERY),
        ("agent.html", "rate-failed", AGENT_FX_FAILED_FLOW, "", PRICES_NO_RATE_QUERY),
        ("seats.html", "rate-stored", SEATS_FX_STORED_FLOW, FX_PLANT_HEAD, ""),
        ("seats.html", "rate-seen", SEATS_FX_SEEN_FLOW, FX_SEEN_HEAD, ""),
    ]
    for page, tag, flow, head, query in cases:
        with page_fixture(page, flow, head) as root:
            core = root / "sub" / "core.js"
            core.write_text(baseline_core(core.read_text(encoding="utf-8")), encoding="utf-8")
            with bs.local_server(root) as server:
                for name, size in VIEWPORTS.items():
                    label = f"{page} {tag} http {name}"
                    url = f"http://127.0.0.1:{server.server_port}/{page}{query}"
                    bs.probe_http(url)
                    n = check_flow(bs.run_browser(browser, url, label, window_size=size, virtual_time_ms=15000), label)
                    lines.append(f"{label}: {n} assertions")


def run() -> list[str]:
    browser = bs.find_browser()
    lines: list[str] = []
    run_page(browser, "seats.html", "seats", SEATS_FLOW, "", lines, head_flows=[("stale-state", SEATS_PLANT_FLOW, SEATS_PLANT_HEAD)])
    run_page(browser, "agent.html", "agent", AGENT_FLOW, "", lines, head_flows=[("old-save", AGENT_PLANT_FLOW, AGENT_PLANT_HEAD)])
    run_narrow(browser, "agent.html", lines)
    run_prices(browser, lines)
    run_page(browser, "jak-placimy.html", "pay", PAY_FLOW, "", lines, head_flows=[("stored-rate", PAY_FX_FLOW, PAY_FX_HEAD)])
    return lines


def main() -> int:
    try:
        lines = run()
    except SmokeFailure as error:
        print(f"sub-smoke: FAIL: {error}", file=sys.stderr)
        return 1
    print("sub-smoke: PASS")
    for line in lines:
        print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
