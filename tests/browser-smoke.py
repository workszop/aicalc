#!/usr/bin/env python3
"""Run the permanent browser contract check for the standalone calculator.

The runner deliberately uses only Python's standard library and the browser's
``--dump-dom`` mode.  It does not use CDP, install a browser, or require a
JavaScript package manager.
"""

from __future__ import annotations

import argparse
import functools
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from urllib.parse import unquote
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen


BROWSER_TIMEOUT_SECONDS = 45
MAX_DIAGNOSTIC_CHARS = 2_000
BROWSER_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
)
CAPACITY_SMOKE_MARKER = "data-capacity-smoke"
HEADER_SMOKE_MARKER = "data-header-smoke"
# Narrow phones where the mobile header once clipped and overlapped the title.
# Headless Chrome will not make a window narrower than 500 px, so the page is
# loaded into an iframe of the exact size and the probe reports to the parent.
HEADER_VIEWPORTS = ((360, 800), (320, 700))
HEADER_FRAME_PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<div id="probe"></div><iframe src="index.html" width="{w}" height="{h}" style="border:0;display:block"></iframe>
</body></html>"""


# This script is appended to a temporary copy of index.html.  Keeping the
# flow here, rather than in the application, exercises the real event
# listeners and render path without making the shipped file test-aware.
CAPACITY_SMOKE_SCRIPT = r"""
<script>
(() => {
  const MARKER = 'data-capacity-smoke';
  let assertions = 0;
  const expect = (condition, message) => {
    assertions += 1;
    if (!condition) throw new Error(message);
  };
  const blank = (value) => value == null || value === '';
  const app = document.querySelector('#app');
  const cardId = (key) => '#opt' + key[0].toUpperCase() + key.slice(1);
  const cards = ['cloud', 'own', 'small'];
  const fieldNames = ['units', 'utilization', 'supportedUsers', 'remainingUsers', 'status', 'note'];
  const datasetNames = ['units', 'utilization', 'utilizationLimit', 'supportedUsers', 'remainingUsers', 'capacityStatus'];
  const readCard = (key, requireCapacity = true, requireFields = true) => {
    const node = document.querySelector(cardId(key));
    expect(node, `${key}: result card missing`);
    const box = node.querySelector('.opt-capacity');
    if (requireCapacity) {
      expect(box, `${key}: .opt-capacity missing`);
      expect(!box.hidden && getComputedStyle(box).display !== 'none', `${key}: capacity is hidden`);
      expect(!box.closest('details'), `${key}: capacity is inside collapsed details`);
      for (const field of requireFields ? fieldNames : ['status']) {
        const matches = node.querySelectorAll(`[data-capacity-field="${field}"]`);
        expect(matches.length === 1, `${key}: capacity field ${field} is not unique`);
        // What drives the decision stays on the card; the rest may be folded.
        if (!requireFields || ['units', 'utilization', 'remainingUsers'].includes(field)) expect(!matches[0].closest('details'), `${key}: ${field} is folded away`);
      }
    }
    const dataset = Object.fromEntries(datasetNames.map((name) => [name, node.dataset[name] ?? null]));
    const fields = Object.fromEntries(fieldNames.map((name) => [name, node.querySelector(`[data-capacity-field="${name}"]`)?.textContent.trim() ?? '']));
    return { node, box, dataset, fields };
  };
  const setInput = (id, value) => {
    const node = document.getElementById(id);
    expect(node, `input #${id} missing`);
    node.value = String(value);
    node.dispatchEvent(new Event('input', { bubbles: true }));
  };
  const click = (selector) => {
    const node = document.querySelector(selector);
    expect(node, `control ${selector} missing`);
    node.click();
  };
  const numeric = (card, name) => {
    const value = Number(card.dataset[name]);
    expect(Number.isFinite(value), `${name} must be numeric, got ${card.dataset[name]}`);
    return value;
  };
  const assertSized = (key, units, users, limit = 0.8) => {
    const card = readCard(key);
    expect(card.dataset.capacityStatus === 'sized', `${key}: expected sized status`);
    expect(card.dataset.units === String(units), `${key}: expected ${units} unit(s), got ${card.dataset.units}`);
    expect(Math.abs(numeric(card, 'utilizationLimit') - limit) < 1e-9, `${key}: wrong utilization limit`);
    const utilization = numeric(card, 'utilization');
    expect(utilization >= -1e-9 && utilization <= limit + 1e-9, `${key}: utilization exceeds ceiling`);
    const supported = numeric(card, 'supportedUsers');
    const remaining = numeric(card, 'remainingUsers');
    expect(supported >= users, `${key}: selected users exceed supported users`);
    expect(remaining >= 0, `${key}: remaining users is negative`);
    expect(card.fields.units && card.fields.utilization, `${key}: visible capacity values are empty`);
    return card;
  };
  const assertUnavailable = (key) => {
    const card = readCard(key, true, false);
    expect(card.dataset.capacityStatus === 'unavailable', `${key}: expected unavailable status`);
    for (const name of ['units', 'utilization', 'utilizationLimit', 'supportedUsers', 'remainingUsers']) {
      expect(blank(card.dataset[name]), `${key}: unavailable ${name} dataset must be blank`);
    }
    expect(card.fields.status, `${key}: unavailable status text is empty`);
    // Cumulative chart: a takeaway naming the cheapest total, every line named at its end, a scale that fits the data.
    const svg = document.querySelector('#chartTime svg');
    const lines = [...svg.querySelectorAll('path[data-series]')].map((n) => n.dataset.series).sort();
    const named = [...svg.querySelectorAll('text[data-end]')].map((n) => n.dataset.end).sort();
    expect(lines.length >= 2 && lines.join() === named.join(), `chart lines ${lines} are not all named at their ends (${named})`);
    const heavy = [...svg.querySelectorAll('path[data-series]')].filter((n) => n.getAttribute('stroke-width') === '3.5');
    expect(heavy.length === 1, 'exactly one line is emphasised');
    expect(document.querySelector('#chartTakeaway').textContent.includes({ api: 'API', cloud: 'Chmura GPU', small: 'Dell GB10', own: 'Własny serwer' }[heavy[0].dataset.series]), 'the takeaway does not name the emphasised line');
    const plot = svg.querySelector('rect[tabindex]');
    plot.dispatchEvent(new FocusEvent('focus'));
    const tip = document.querySelector('#chartTime .tip'), tipBox = tip.getBoundingClientRect();
    expect(tip.querySelectorAll('.row').length === lines.length && [...tip.querySelectorAll('.row > *')].every((n) => n.getBoundingClientRect().right <= tipBox.right + 0.5 && n.getBoundingClientRect().height < 30), 'the hover box does not hold one line per option');
    plot.dispatchEvent(new FocusEvent('blur'));
    expect(document.querySelectorAll('#crossList li').length === JSON.parse(app.dataset.crossovers).length, 'crossing list does not match the crossings');
    // Task 6: an unavailable option stays in the summary bars and the chart legend, marked as such.
    const bar = document.querySelector(`#bars .bar-row[data-path="${key}"]`);
    expect(bar && bar.dataset.unavailable === 'true', `${key}: unavailable bar row missing`);
    expect(bar.querySelector('.bar-fill') === null, `${key}: unavailable bar must not draw a fill`);
    expect(document.querySelector(`#legendTime [data-series="${key}"][data-unavailable="true"]`), `${key}: legend entry missing`);
    // Task 11: the unavailable card keeps its structure and offers a way back.
    expect(card.node.dataset.eligible === 'false' && card.node.querySelector('.opt-note button[data-focus="users"]'), `${key}: unavailable card lacks the change-users link`);
    expect(card.node.querySelector('.opt-lines .line'), `${key}: unavailable card keeps its breakdown lines`);
    return card;
  };
  const assertInvalid = (key) => {
    const card = readCard(key, false);
    expect(card.dataset.capacityStatus === 'invalid', `${key}: expected invalid status`);
    for (const name of ['units', 'utilization', 'utilizationLimit', 'supportedUsers', 'remainingUsers']) {
      expect(blank(card.dataset[name]), `${key}: invalid ${name} dataset must be blank`);
    }
    if (card.box) expect(card.box.hidden || getComputedStyle(card.box).display === 'none', `${key}: invalid capacity is visible`);
    return card;
  };
  const assertSizedSet = (users, units, limit = 0.8) => {
    setInput('users', users);
    assertSized('cloud', units.cloud, users, limit);
    assertSized('own', units.own, users, limit);
    if (units.small == null) assertUnavailable('small');
    else assertSized('small', units.small, users, limit);
  };
  const finish = (payload) => {
    const target = app || document.documentElement;
    target.setAttribute(MARKER, encodeURIComponent(JSON.stringify({
      ...payload,
      assertions,
      viewport: { width: window.innerWidth, scrollWidth: document.documentElement.scrollWidth },
    })));
  };
  try {
    expect(app, '#app missing');
    const ceiling = document.querySelector('#maxUtilization');
    expect(ceiling, '#maxUtilization missing');
    expect(ceiling.value === '80', `default max utilization is ${ceiling.value}, expected 80`);
    expect(ceiling.min === '1' && ceiling.max === '100' && ceiling.step === '1', 'max utilization input bounds');
    expect(app.dataset.maxUtilization === '80', '#app max utilization dataset');

    // Default workload and automatic instance sizing.
    assertSizedSet(20, { cloud: 1, own: 1, small: 1 });
    assertSizedSet(100, { cloud: 1, own: 1, small: 2 });
    setInput('users', 400);
    assertSized('cloud', 2, 400);
    assertSized('own', 2, 400);
    assertUnavailable('small');

    // A 100% ceiling can fit the same cloud/own workload on one unit.
    setInput('maxUtilization', 100);
    assertSized('cloud', 1, 400, 1);
    assertSized('own', 1, 400, 1);
    assertUnavailable('small');

    // Non-binary ceilings must survive the DOM contract's raw fraction math.
    setInput('maxUtilization', 57);
    assertSizedSet(20, { cloud: 1, own: 1, small: 1 }, 0.57);
    const ceiling57Checks = checkDomContract(document, App.results);
    expect(ceiling57Checks.every((check) => check.pass), 'DOM contract at 57% ceiling');

    // GB10 remains unavailable at 101+ users, while 100 is still eligible. Where it wins (90 users; at 100 it needs a
    // second unit and the API is cheaper) it recommends the next option.
    setInput('maxUtilization', 80);
    setInput('users', 100);
    assertSized('small', numeric(readCard('small'), 'units'), 100);
    const optData = (key) => document.querySelector(cardId(key)).dataset;
    expect(optData('small').eligible === 'true' && optData('api').winner === 'true' && app.dataset.recommended === '', 'GB10 eligible at 100 users, API cheapest');
    setInput('users', 90);
    expect(optData('small').winner === 'true' && app.dataset.recommended === 'api' && optData('api').recommended === 'true' && document.querySelector(cardId('api') + ' .chip-rec'), 'API recommended while GB10 wins at 90 users');
    setInput('users', 49);
    expect(optData('small').winner === 'true' && app.dataset.recommended === '' && optData('api').recommended === 'false' && !document.querySelector('.chip-rec'), 'no recommendation below 50 users');
    setInput('users', 101);
    assertUnavailable('small');
    expect(app.dataset.recommended === '', 'no recommendation when GB10 is unavailable');

    // Zero request workload is idle: cloud/own do not invent a user capacity.
    setInput('users', 20);
    setInput('reqPerDay', 0);
    for (const key of ['cloud', 'own']) {
      const card = readCard(key);
      expect(card.dataset.capacityStatus === 'idle', `${key}: zero workload should be idle`);
      expect(card.dataset.units === '1', `${key}: idle workload should keep one unit`);
      expect(Math.abs(numeric(card, 'utilization')) < 1e-9, `${key}: idle utilization should be zero`);
      expect(blank(card.dataset.supportedUsers) && blank(card.dataset.remainingUsers), `${key}: idle user capacity must be blank`);
    }
    const idleSmall = readCard('small');
    expect(idleSmall.dataset.capacityStatus === 'idle', 'small: zero workload should be idle');
    if (!blank(idleSmall.dataset.supportedUsers)) expect(numeric(idleSmall, 'supportedUsers') >= 100, 'small: idle user cap');
    setInput('reqPerDay', 20);

    // Presets and language toggles keep the original behavior.
    click('[data-lang="en"]');
    expect(document.documentElement.lang === 'en' && app.dataset.lang === 'en', 'English toggle');
    click('[data-lang="pl"]');
    expect(document.documentElement.lang === 'pl' && app.dataset.lang === 'pl', 'Polish toggle');
    // Regression: the S1/S2/S3 card amounts at the built-in prices of 2026-11-06 (default GPT-6.1 Terra).
    const expectMonthly = (label, want) => Object.entries(want).forEach(([key, value]) => {
      const node = document.querySelector(cardId(key));
      if (value === null) expect(node.dataset.eligible === 'false' && node.dataset.monthly === '', `${label} ${key}: expected unavailable`);
      else expect(node.dataset.monthly === value.toFixed(2), `${label} ${key}: data-monthly ${node.dataset.monthly}, expected ${value.toFixed(2)}`);
    });
    // No answer compares the cost with a person's working time.
    const expectNoLabour = (label) => expect(!/minut[ay]? pracy|minute of (staff )?(time|work)/i.test(document.querySelector('#answers').textContent), `${label}: answers still compare with a minute of work`);
    click('[data-preset="S2"]');
    expect(document.querySelector('#users').value === '100', 'S2 preset users');
    assertSized('small', 2, 100);
    expectMonthly('S2', { api: 8020.42, cloud: 15000, small: 8127.99, own: 13434.42 });
    expectNoLabour('S2');
    click('[data-preset="S3"]');
    expect(document.querySelector('#users').value === '300', 'S3 preset users');
    assertUnavailable('small');
    expectMonthly('S3', { api: 12061.25, cloud: 15000, small: null, own: 13434.42 });
    click('[data-preset="S1"]');
    expect(document.querySelector('#users').value === '20', 'S1 preset users');
    assertSized('small', 1, 20);
    expectMonthly('S1', { api: 6404.08, cloud: 15000, small: 6980.66, own: 13434.42 });
    expectNoLabour('S1');
    const answerCount = document.querySelectorAll('#answers li:not(.hint)').length;
    expect(answerCount === 5, `S1: ${answerCount} answers, expected 5 (three break-evens, two paybacks)`);

    // Save, serialize/import and apply the scenario with a non-default ceiling.
    setInput('maxUtilization', 73);
    expect(state.maxUtilization === 73 && app.dataset.maxUtilization === '73', 'max utilization input event');
    const savedText = localStorage.getItem(LS_SCENARIO);
    expect(savedText && JSON.parse(savedText).values.maxUtilization === 73, 'scenario autosaved to localStorage');
    expect(parseScenario(savedText).values.maxUtilization === 73, 'autosaved scenario parses');
    setInput('maxUtilization', 80);
    assertSizedSet(20, { cloud: 1, own: 1, small: 1 });

    // Invalid ceilings clear capacity data and hide the capacity panel; recovery works.
    setInput('maxUtilization', 0);
    cards.forEach(assertInvalid);
    setInput('maxUtilization', 101);
    cards.forEach(assertInvalid);
    setInput('maxUtilization', 80);
    assertSizedSet(20, { cloud: 1, own: 1, small: 1 });

    // The app's own DOM contract must detect both data and visible-value corruption.
    const baselineChecks = checkDomContract(document, App.results);
    expect(baselineChecks.length > 0 && baselineChecks.every((check) => check.pass), 'baseline DOM contract');
    const cloud = readCard('cloud');
    const oldUnits = cloud.node.dataset.units;
    cloud.node.dataset.units = '999';
    expect(checkDomContract(document, App.results).some((check) => !check.pass), 'DOM contract misses dataset corruption');
    cloud.node.dataset.units = oldUnits;
    const unitsField = cloud.box.querySelector('[data-capacity-field="units"]');
    const oldUnitsText = unitsField.textContent;
    unitsField.textContent = 'BROKEN';
    expect(checkDomContract(document, App.results).some((check) => !check.pass), 'DOM contract misses visible corruption');
    unitsField.textContent = oldUnitsText;
    expect(checkDomContract(document, App.results).every((check) => check.pass), 'DOM contract does not recover');

    // Task 5: validation banner links jump to and focus the broken field.
    setInput('users', 0);
    const jump = document.querySelector('#validationStatus button[data-focus="users"]');
    expect(jump, 'validation banner has a jump button for #users');
    document.querySelector('#workloadDetails').open = false;
    jump.click();
    expect(document.activeElement && document.activeElement.id === 'users', 'jump button focuses #users');
    expect(document.querySelector('#workloadDetails').open === true, 'jump button opens the enclosing details');
    if (window.matchMedia('(max-width: 768px)').matches) expect(app.dataset.settings === 'open', 'jump button opens the mobile drawer');
    setInput('users', 20);
    expect(document.querySelector('#validationStatus').hidden === true, 'banner hides after recovery');

    click('[data-preset="S1"]');
    // Deferred minors: singular grammar at one user; software-off copy swap; unavailable stack shows a dash.
    setInput('users', 1);
    expect(/Przy 1 użytkowniku/.test(document.querySelector('#verdict').textContent), 'singular user phrase: ' + document.querySelector('#verdict').textContent);
    setInput('users', 20);
    document.querySelector('#softwareOn').checked = false; document.querySelector('#softwareOn').dispatchEvent(new Event('input', { bubbles: true }));
    expect(!/Zagłoba/.test(document.querySelector('#modelNote').textContent) && document.querySelector('[data-t="modelsNote"]').textContent === T.pl.modelsNoteNoSoft, 'models note swaps when software is off');
    document.querySelector('#softwareOn').checked = true; document.querySelector('#softwareOn').dispatchEvent(new Event('input', { bubbles: true }));
    setInput('users', 300);
    expect(document.querySelector('#optSmall .opt-stack').textContent === '–', 'unavailable stack shows a dash');
    setInput('users', 20);
    // Sidebar redesign: collapsed section summaries show the current setting.
    expect(document.querySelector('[data-meta="apiSettings"]').textContent === state.model, 'API summary shows the model');
    expect(/100/.test(document.querySelector('[data-meta="workloadDetails"]').textContent) === false && /20/.test(document.querySelector('[data-meta="workloadDetails"]').textContent), 'workload summary shows the user count');

    // The header nav links the three calculators.
    expect(document.querySelectorAll('.sub-nav a').length === 4, 'nav has four links');
    click('[data-preset="S1"]');
    setInput('users', 100);
    click('[data-lang="en"]');
    expect(document.querySelector('.sub-nav [data-nav="seats"]').textContent === 'Seats vs API', 'nav translates to English');
    expect(document.querySelector('.sub-nav').getAttribute('aria-label') === 'Calculators', 'nav aria-label translates to English');
    click('[data-lang="pl"]');
    expect(document.querySelector('.sub-nav').getAttribute('aria-label') === 'Kalkulatory', 'nav aria-label is Polish');
    setInput('users', 20);

    expect(document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1, 'horizontal overflow');
    finish({ ok: true });
  } catch (error) {
    finish({ ok: false, error: String(error && (error.stack || error)) });
  }
})();
</script>
"""


# Appended to a temporary copy of index.html: the mobile header must fit its
# content, sit above the results, and never widen the page.
HEADER_SMOKE_SCRIPT = r"""
<script>
window.addEventListener('load', () => {
  const app = document.querySelector('#app');
  const failures = [];
  const header = document.querySelector('header.edu-header');
  const hb = header.getBoundingClientRect();
  const inside = (r) => r.left >= hb.left - 0.5 && r.right <= hb.right + 0.5 && r.top >= hb.top - 0.5 && r.bottom <= hb.bottom + 0.5;
  const visible = (n) => n.getClientRects().length > 0 && getComputedStyle(n).visibility !== 'hidden';
  const inner = header.querySelector('.edu-header-inner');
  // Nav links may run past the edge only inside a horizontally scrollable nav strip; then they must still fit vertically.
  const nav = header.querySelector('.sub-nav');
  const navScrolls = ['auto', 'scroll'].includes(getComputedStyle(nav).overflowX);
  const kids = [...inner.children, ...header.querySelectorAll('.sub-nav a, .edu-seg button')].filter(visible);
  kids.forEach((n) => {
    const r = n.getBoundingClientRect();
    const scrollable = navScrolls && n.parentElement === nav;
    const ok = scrollable ? r.top >= hb.top - 0.5 && r.bottom <= hb.bottom + 0.5 : inside(r);
    if (!ok) failures.push(`header child ${n.tagName.toLowerCase()}.${n.className || n.id || ''} clipped: ${Math.round(r.left)},${Math.round(r.top)}-${Math.round(r.right)},${Math.round(r.bottom)} vs header ${Math.round(hb.left)},${Math.round(hb.top)}-${Math.round(hb.right)},${Math.round(hb.bottom)}`);
  });
  const results = document.querySelector('#resultsPanel');
  const verdict = document.querySelector('#verdict');
  [['#resultsPanel', results], ['#verdict', verdict]].forEach(([name, n]) => {
    const top = n.getBoundingClientRect().top;
    if (hb.bottom > top + 0.5) failures.push(`header bottom ${Math.round(hb.bottom)} overlaps ${name} top ${Math.round(top)}`);
  });
  // The results panel scrolls inside the viewport; the page itself does not grow past it.
  const rb = results.getBoundingClientRect().bottom;
  if (rb > window.innerHeight + 0.5) failures.push(`#resultsPanel bottom ${Math.round(rb)} runs past the viewport ${window.innerHeight}`);
  const settings = document.querySelector('#settingsPanel');
  if (visible(settings) && getComputedStyle(settings).position !== 'fixed' && hb.bottom > settings.getBoundingClientRect().top + 0.5) failures.push('header overlaps the settings panel');
  const scrollWidth = document.documentElement.scrollWidth;
  if (scrollWidth > window.innerWidth) failures.push(`page scrolls horizontally: ${scrollWidth} > ${window.innerWidth}`);
  const target = window.parent !== window ? window.parent.document.getElementById('probe') : app;
  target.setAttribute('data-header-smoke', encodeURIComponent(JSON.stringify({
    ok: failures.length === 0, failures, width: window.innerWidth, headerHeight: Math.round(hb.height), checked: kids.length,
  })));
});
</script>
"""


class SmokeFailure(RuntimeError):
    """An actionable smoke-test failure."""


class BrowserUnavailable(SmokeFailure):
    """No supported browser executable is available."""


class ContractParser(HTMLParser):
    """Collect only the attributes needed by the DOM contract."""

    TARGET_IDS = {
        "app",
        "checksPanel",
        "settingsPanel",
        "resultsPanel",
        "options",
        "presets",
        "advancedPanel",
        "settingsToggle",
        "settingsClose",
        "settingsBackdrop",
        "scenarioReset",
    }
    VOID_TAGS = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: dict[str, dict[str, str]] = {}
        self.records: list[dict[str, object]] = []
        self.stack: list[dict[str, object]] = []

    def _start(self, tag: str, attrs: list[tuple[str, str | None]], self_closing: bool = False) -> None:
        attributes = {name: value or "" for name, value in attrs}
        record: dict[str, object] = {
            "tag": tag.lower(),
            "attrs": attributes,
            "ancestors": tuple(self.stack),
        }
        self.records.append(record)
        node_id = attributes.get("id")
        if node_id and node_id not in self.nodes:
            self.nodes[node_id] = {
                **attributes,
                "__tag": tag.lower(),
            }
        if not self_closing and tag.lower() not in self.VOID_TAGS:
            self.stack.append(record)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._start(tag, attrs, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                del self.stack[index:]
                break


class QuietHandler(SimpleHTTPRequestHandler):
    """Serve the repository without filling CI logs with request lines."""

    def log_message(self, _format: str, *_args: object) -> None:
        return


@contextmanager
def local_server(root: Path):
    """Serve ``root`` on an ephemeral loopback port and always stop it."""

    handler = functools.partial(QuietHandler, directory=str(root))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.05},
        name="aicalc-http-server",
        daemon=True,
    )
    thread.start()
    try:
        yield server
    finally:
        # ``shutdown`` must be called from a thread other than serve_forever.
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def find_browser() -> str:
    """Find a pre-installed Chrome/Chromium executable, without installing it."""

    configured = os.environ.get("AICALC_BROWSER", "").strip()
    if configured:
        path = shutil.which(configured) or (configured if Path(configured).is_file() else None)
        if path:
            return path
        raise BrowserUnavailable(
            f"AICALC_BROWSER={configured!r} does not point to an executable. "
            "Set it to google-chrome or chromium."
        )

    for candidate in BROWSER_CANDIDATES:
        path = shutil.which(candidate)
        if path:
            return path

    names = ", ".join(BROWSER_CANDIDATES[:4])
    raise BrowserUnavailable(
        "Google Chrome/Chromium was not found (looked for "
        f"{names}). Install a supported browser and rerun "
        "python3 tests/browser-smoke.py; this script does not install browsers."
    )


def terminate_process(process: subprocess.Popen[str]) -> None:
    """Stop the browser and its process group, even after an exception."""

    if os.name != "posix" and process.poll() is not None:
        return

    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    else:
        process.terminate()

    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass

    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
    else:
        process.kill()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        # There is no safe stronger action in the standard library here.  The
        # caller still gets the original timeout/error with useful context.
        pass


def run_browser(
    browser: str,
    url: str,
    label: str,
    window_size: tuple[int, int] | None = None,
    virtual_time_ms: int | None = None,
) -> str:
    """Dump one URL's post-JavaScript DOM with a fresh temporary profile."""

    with tempfile.TemporaryDirectory(prefix="aicalc-browser-profile-") as profile:
        command = [
            browser,
            "--headless",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            f"--user-data-dir={profile}",
            "--dump-dom",
            url,
        ]
        if window_size:
            command.insert(-1, f"--window-size={window_size[0]},{window_size[1]}")
        if virtual_time_ms:
            # Lets async flows (fetch, timers) finish before the DOM is dumped.
            command.insert(-1, f"--virtual-time-budget={virtual_time_ms}")
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=(os.name == "posix"),
            )
        except OSError as error:
            raise SmokeFailure(f"{label}: could not start {browser}: {error}") from error

        try:
            stdout, stderr = process.communicate(timeout=BROWSER_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired as error:
            terminate_process(process)
            # Drain pipes after killing the process so no child keeps the file
            # descriptors open while TemporaryDirectory is being removed.
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", "Browser descendants kept output pipes open after cleanup."
            detail = (stderr or stdout).strip()[-MAX_DIAGNOSTIC_CHARS:]
            suffix = f" Output: {detail}" if detail else ""
            raise SmokeFailure(
                f"{label}: browser timed out after {BROWSER_TIMEOUT_SECONDS}s.{suffix}"
            ) from error
        finally:
            # Covers exceptions from communicate and also makes cleanup
            # explicit on successful runs (where poll() is already non-null).
            terminate_process(process)

        if process.returncode != 0:
            detail = (stderr or stdout).strip()[-MAX_DIAGNOSTIC_CHARS:]
            raise SmokeFailure(
                f"{label}: browser exited with code {process.returncode}. "
                f"{detail or 'No browser diagnostics were emitted.'}"
            )
        return stdout


def check_dom_contract(dom: str, label: str) -> tuple[int, int]:
    """Validate the stable DOM contract emitted by ``?verify=1``."""

    parser = ContractParser()
    try:
        parser.feed(dom)
        parser.close()
    except Exception as error:  # HTMLParser should be forgiving, but report it.
        raise SmokeFailure(f"{label}: could not parse dumped DOM: {error}") from error

    app = parser.nodes.get("app")
    panel = parser.nodes.get("checksPanel")
    if not app:
        raise SmokeFailure(f"{label}: dumped DOM has no #app element")
    if not panel:
        raise SmokeFailure(f"{label}: dumped DOM has no #checksPanel element")

    state = app.get("data-state", "")
    if state != "ready":
        raise SmokeFailure(
            f"{label}: #app data-state={state!r}, expected 'ready'"
        )

    passed_text = panel.get("data-passed", "")
    total_text = panel.get("data-total", "")
    try:
        passed = int(passed_text)
        total = int(total_text)
    except ValueError as error:
        raise SmokeFailure(
            f"{label}: #checksPanel has invalid data-passed/data-total "
            f"({passed_text!r}/{total_text!r})"
        ) from error

    if total <= 0 or passed != total:
        raise SmokeFailure(
            f"{label}: calculator checks failed ({passed}/{total}); "
            "expected equal values and total > 0"
        )

    check_layout_contract(parser, label)
    return passed, total


def copy_shared(source_root: Path, fixture_root: Path) -> None:
    """index.html loads sub/prices.js, sub/prices-ui.js and sub/prices.css; fixtures need them too."""

    if (source_root / "sub").is_dir():
        shutil.copytree(source_root / "sub", fixture_root / "sub")
    if (source_root / "tests" / "fixtures").is_dir():
        shutil.copytree(source_root / "tests" / "fixtures", fixture_root / "fixtures")


# Flows that check hand-computed numbers or a boundary case (6839.25; at 100 users two GB10 units cost more than
# the API) run at the USD/PLN rate those were worked out with. The built-in rate follows NBP and changes.
BASELINE_FX = "3.73"


def pin_rate(html: str) -> str:
    import re
    html, n = re.subn(r"(const DEFAULTS = \{[\s\S]*?\bfx: )[0-9.]+", lambda m: m.group(1) + BASELINE_FX, html, count=1)
    if n != 1:
        raise SmokeFailure("no built-in rate in index.html DEFAULTS")
    return html


@contextmanager
def capacity_fixture(index: Path):
    """Yield a temporary app copy with the real-browser capacity flow appended."""

    try:
        source = index.read_text(encoding="utf-8")
    except OSError as error:
        raise SmokeFailure(f"Could not read {index} for capacity smoke: {error}") from error
    marker = "</body>"
    if marker not in source:
        raise SmokeFailure(f"Could not inject capacity smoke into {index}: no </body>")

    with tempfile.TemporaryDirectory(prefix="aicalc-capacity-fixture-") as directory:
        fixture_root = Path(directory)
        fixture_index = fixture_root / "index.html"
        fixture_index.write_text(
            pin_rate(source.replace(marker, CAPACITY_SMOKE_SCRIPT + "\n" + marker, 1)),
            encoding="utf-8",
        )
        assets = index.parent / "assets"
        if assets.is_dir():
            shutil.copytree(assets, fixture_root / "assets")
        copy_shared(index.parent, fixture_root)
        yield fixture_root, fixture_index


def check_capacity_smoke(dom: str, label: str) -> dict[str, object]:
    """Read and validate the result marker emitted by the temporary fixture."""

    parser = ContractParser()
    try:
        parser.feed(dom)
        parser.close()
    except Exception as error:  # HTMLParser should be forgiving, but report it.
        raise SmokeFailure(f"{label}: could not parse capacity smoke DOM: {error}") from error

    app = parser.nodes.get("app")
    encoded = app.get(CAPACITY_SMOKE_MARKER, "") if app else ""
    if not encoded:
        raise SmokeFailure(f"{label}: temporary fixture did not emit {CAPACITY_SMOKE_MARKER}")
    try:
        payload = json.loads(unquote(encoded))
    except (TypeError, ValueError) as error:
        raise SmokeFailure(f"{label}: invalid capacity smoke marker: {encoded!r}") from error
    if not isinstance(payload, dict):
        raise SmokeFailure(f"{label}: capacity smoke marker is not an object")
    if payload.get("ok") is not True:
        detail = str(payload.get("error") or "unknown capacity assertion failure")
        raise SmokeFailure(f"{label}: {detail}")
    assertions = payload.get("assertions")
    viewport = payload.get("viewport")
    if not isinstance(assertions, int) or assertions <= 0:
        raise SmokeFailure(f"{label}: capacity smoke emitted no assertions")
    if not isinstance(viewport, dict):
        raise SmokeFailure(f"{label}: capacity smoke omitted viewport details")
    try:
        width = int(viewport["width"])
        scroll_width = int(viewport["scrollWidth"])
    except (KeyError, TypeError, ValueError) as error:
        raise SmokeFailure(f"{label}: invalid capacity viewport details: {viewport!r}") from error
    if scroll_width > width + 1:
        raise SmokeFailure(
            f"{label}: horizontal overflow ({scroll_width}px content > {width}px viewport)"
        )
    return payload


def check_layout_contract(parser: ContractParser, label: str) -> None:
    """Validate the sidebar/results containment and mobile drawer contract."""

    def required(node_id: str) -> dict[str, str]:
        node = parser.nodes.get(node_id)
        if not node:
            raise SmokeFailure(f"{label}: dumped DOM has no #{node_id} element")
        return node

    def records_with_id(node_id: str) -> list[dict[str, object]]:
        return [
            record
            for record in parser.records
            if (record["attrs"] or {}).get("id") == node_id
        ]

    def is_descendant(record: dict[str, object], ancestor_id: str) -> bool:
        return any(
            (ancestor["attrs"] or {}).get("id") == ancestor_id
            for ancestor in record["ancestors"]  # type: ignore[index]
        )

    def tag(node: dict[str, str]) -> str:
        return node.get("__tag", "")

    settings = required("settingsPanel")
    results = required("resultsPanel")
    options = required("options")
    if tag(settings) != "aside":
        raise SmokeFailure(f"{label}: #settingsPanel must be an <aside>")
    if not results or not options:
        raise SmokeFailure(f"{label}: results layout contract is incomplete")

    option_records = records_with_id("options")
    if len(option_records) != 1 or not is_descendant(option_records[0], "resultsPanel"):
        raise SmokeFailure(f"{label}: #resultsPanel must contain #options")

    editable = [
        record
        for record in parser.records
        if record["tag"] in {"input", "select"}
    ]
    outside_settings = [
        (record["attrs"] or {}).get("id") or record["tag"]
        for record in editable
        if not is_descendant(record, "settingsPanel")
    ]
    if outside_settings:
        raise SmokeFailure(
            f"{label}: input/select controls outside #settingsPanel: "
            + ", ".join(str(value) for value in outside_settings)
        )

    option_controls = [
        (record["attrs"] or {}).get("id") or record["tag"]
        for record in editable
        if is_descendant(record, "options")
    ]
    if option_controls:
        raise SmokeFailure(
            f"{label}: result cards contain editable controls: "
            + ", ".join(str(value) for value in option_controls)
        )

    for node_id in ("presets", "advancedPanel"):
        records = records_with_id(node_id)
        if len(records) != 1 or not is_descendant(records[0], "settingsPanel"):
            raise SmokeFailure(f"{label}: #{node_id} must be inside #settingsPanel")

    titles = records_with_id("appTitle")
    if len(titles) != 1 or is_descendant(titles[0], "resultsPanel"):
        raise SmokeFailure(f"{label}: the app title must be in the bar, not above the results")

    toggle = required("settingsToggle")
    if tag(toggle) != "button" or toggle.get("type") != "button":
        raise SmokeFailure(f"{label}: #settingsToggle must be a type=button control")
    if toggle.get("aria-controls") != "settingsPanel":
        raise SmokeFailure(f"{label}: #settingsToggle must control #settingsPanel")
    if toggle.get("aria-expanded") not in {"true", "false"}:
        raise SmokeFailure(f"{label}: #settingsToggle needs aria-expanded")

    for node_id in ("settingsClose", "settingsBackdrop"):
        control = required(node_id)
        if tag(control) != "button" or control.get("type") != "button":
            raise SmokeFailure(f"{label}: #{node_id} must be a type=button control")

    app = required("app")
    if app.get("data-settings") not in {"open", "closed"}:
        raise SmokeFailure(f"{label}: #app data-settings must be open or closed")
    expected_expanded = "true" if app.get("data-settings") == "open" else "false"
    if toggle.get("aria-expanded") != expected_expanded:
        raise SmokeFailure(
            f"{label}: #app data-settings and #settingsToggle aria-expanded disagree"
        )


def probe_http(url: str) -> None:
    """Confirm the ephemeral server is reachable before launching Chrome."""

    try:
        with urlopen(url, timeout=5) as response:
            if response.status != 200:
                raise SmokeFailure(f"HTTP probe returned status {response.status}")
            response.read()
    except SmokeFailure:
        raise
    except Exception as error:
        raise SmokeFailure(f"Could not reach local test server at {url}: {error}") from error


@contextmanager
def header_fixture(index: Path):
    """Yield a temporary app copy with the header layout probe appended."""

    source = index.read_text(encoding="utf-8")
    if "</body>" not in source:
        raise SmokeFailure(f"Could not inject the header probe into {index}: no </body>")
    with tempfile.TemporaryDirectory(prefix="aicalc-header-fixture-") as directory:
        fixture_root = Path(directory)
        (fixture_root / "index.html").write_text(source.replace("</body>", HEADER_SMOKE_SCRIPT + "\n</body>", 1), encoding="utf-8")
        for w, h in HEADER_VIEWPORTS:
            (fixture_root / f"frame-{w}.html").write_text(HEADER_FRAME_PAGE.format(w=w, h=h), encoding="utf-8")
        assets = index.parent / "assets"
        if assets.is_dir():
            shutil.copytree(assets, fixture_root / "assets")
        copy_shared(index.parent, fixture_root)
        yield fixture_root


def run_header_smoke(browser: str, index: Path) -> list[str]:
    """Check the mobile header at narrow phone widths (no clipping, no overlap, no sideways scroll)."""

    lines: list[str] = []
    with header_fixture(index) as fixture_root:
        with local_server(fixture_root) as server:
            for width, height in HEADER_VIEWPORTS:
                label = f"header {width}px"
                url = f"http://127.0.0.1:{server.server_port}/frame-{width}.html"
                probe_http(url)
                parser = ContractParser()
                parser.feed(run_browser(browser, url, label, window_size=(max(width, 500), height + 100)))
                parser.close()
                probe = parser.nodes.get("probe") or {}
                encoded = probe.get(HEADER_SMOKE_MARKER, "")
                if not encoded:
                    raise SmokeFailure(f"{label}: the header probe emitted no {HEADER_SMOKE_MARKER}")
                payload = json.loads(unquote(encoded))
                if int(payload.get("width", 0)) != width:
                    raise SmokeFailure(f"{label}: viewport is {payload.get('width')}px, expected {width}px")
                if payload.get("ok") is not True:
                    raise SmokeFailure(f"{label}: " + "; ".join(payload.get("failures") or ["unknown failure"]))
                lines.append(f"{label}: header {payload['headerHeight']}px, {payload['checked']} children inside, no overlap or sideways scroll")
    return lines


def run_capacity_smoke(browser: str, index: Path) -> list[tuple[str, int, int]]:
    """Exercise capacity sizing in a temporary copy over HTTP and file://."""

    results: list[tuple[str, int, int]] = []
    with capacity_fixture(index) as (fixture_root, fixture_index):
        with local_server(fixture_root) as server:
            cases = [
                (
                    "capacity HTTP desktop",
                    f"http://127.0.0.1:{server.server_port}/?verify=1",
                    (1280, 900),
                ),
                (
                    "capacity HTTP mobile",
                    f"http://127.0.0.1:{server.server_port}/?verify=1",
                    (390, 844),
                ),
            ]
            for label, url, window_size in cases:
                probe_http(url)
                dom = run_browser(browser, url, label, window_size=window_size)
                passed, total = check_dom_contract(dom, label)
                check_capacity_smoke(dom, label)
                results.append((label, passed, total))

        # Keep the file:// promise covered by the same injected flow.  A fresh
        # browser profile gives it an independent localStorage origin.
        label = "capacity file://"
        file_dom = run_browser(browser, f"{fixture_index.resolve().as_uri()}?verify=1", label)
        passed, total = check_dom_contract(file_dom, label)
        check_capacity_smoke(file_dom, label)
        results.append((label, passed, total))
    return results


# ─── Price panel (sub/prices-ui.js) on index.html ───
# Flows run against a temporary copy; the feed is tests/fixtures/openrouter-models.json served next to it,
# creator endpoints are fixtures/endpoints/ (real data except the Haiku 4.5 creator output, 5.5 instead of 5).
PRICES_MARKER = "data-prices-smoke"
PRICES_QUERY = "?pricesUrl=fixtures/openrouter-models.json"
PRICES_PRELUDE = r"""
  const MARKER = 'data-prices-smoke';
  let assertions = 0;
  const expect = (cond, msg) => { assertions += 1; if (!cond) throw new Error(msg); };
  const $ = (sel) => document.querySelector(sel);
  const click = (sel) => { const n = $(sel); expect(n, `control ${sel} missing`); n.click(); };
  const until = async (fn, label, ms = 8000) => {
    const t0 = performance.now();
    while (!fn()) { if (performance.now() - t0 > ms) throw new Error('timed out: ' + label); await new Promise((r) => setTimeout(r, 25)); }
  };
  const finish = (payload) => document.body.setAttribute(MARKER, encodeURIComponent(JSON.stringify(payload)));
  const panel = () => $('#pricePanel');
  const api = () => $('#optApi').dataset.monthly;
  const STORE = 'edulab-aicalc-prices-v1';
  const viewport = () => ({ width: window.innerWidth, scrollWidth: document.documentElement.scrollWidth });
"""
PRICES_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const HAIKU = 'Anthropic Claude Haiku 4.5';
    expect(document.body.dataset.prices === 'builtin', `body data-prices ${document.body.dataset.prices}`);
    expect(api() === '6839.25', `S1 api ${api()}`);
    expect($('#priceStatusLine').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13', `status line ${$('#priceStatusLine').textContent}`);
    expect($('#priceUpdate').textContent === 'Aktualizuj z OpenRouter' && $('#priceUpdate').parentElement === $('#csvReset').parentElement, 'update button not next to the CSV buttons');
    const sel = $('#model');
    sel.value = HAIKU; sel.dispatchEvent(new Event('input', { bubbles: true }));
    const before = api();
    expect(before && state.model === HAIKU, 'model select did not switch');
    click('#priceUpdate');
    expect(panel().open, 'panel did not open');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.changes === '5' && panel().dataset.new === '2' && panel().dataset.noCreator === '0' && panel().dataset.progress === '17/17', `ready ${panel().dataset.state} ${panel().dataset.changes}/${panel().dataset.new}/${panel().dataset.noCreator} ${panel().dataset.progress}`);
    expect(!$('#priceChanges [data-flag="big"]'), 'nothing is flagged big on real creator data');
    expect(!$('#priceNew tr[data-openrouter="google/gemini-3.8-flash"]'), 'Gemini 3.8 Flash is built in, not a candidate');
    // prices only: the rate has its own flow
    document.querySelectorAll('#priceResults input:checked').forEach((b) => { b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
    const box = $('#priceChanges tr[data-model-id="claude-haiku-4-5-20251001"][data-field="pout"] input');
    box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
    click('#priceApply');
    expect(panel().dataset.state === 'applied' && document.body.dataset.prices === 'openrouter', 'not applied');
    const mods = modelsFromCsv($('#csvData').textContent).map((m) => m.name === HAIKU ? Object.assign({}, m, { pout: 5.5 }) : m);
    const want = computeResults(Object.assign({}, state), mods).api.monthly.toFixed(2);
    expect(api() === want && api() !== before, `api after apply ${api()}, expected ${want} (before ${before})`);
    expect($(`#modelTable tr[data-model="${HAIKU}"]`).dataset.monthly === want, 'model table not recomputed');
    expect(state.models.find((m) => m.id === 'deepseek-v4-pro').ctx === 1000000, 'unselected change applied');
    expect(state.models.find((m) => m.name === HAIKU).note === 'Cena twórcy modelu (z OpenRouter).', 'CSV note of an updated model');
    const saved = JSON.parse(localStorage.getItem('edulab-aicalc-scenario-v3'));
    expect(saved && modelsFromCsv(saved.csvText).find((m) => m.name === HAIKU).pout === 5.5, 'scenario save does not carry the update');
    expect(parseScenario(JSON.stringify(saved)).models.length === 11, 'saved scenario does not parse');
    expect(/^Zaktualizowane z OpenRouter/.test($('#priceStatusLine').textContent), 'status line after apply');
    click('#priceRestore');
    expect(localStorage.getItem(STORE) === null && document.body.dataset.prices === 'builtin' && api() === before, `restore: api ${api()}, expected ${before}`);
    click('#priceClose');
    sel.value = 'OpenAI GPT-5.6 Terra'; sel.dispatchEvent(new Event('input', { bubbles: true }));
    expect(api() === '6839.25', `S1 api not back: ${api()}`);
    finish({ ok: true, assertions, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions });
  }
});
</script>
"""
PRICES_ERROR_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    click('#priceUpdate');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'error' && $('#priceMsg').textContent === 'Nie udało się pobrać cen z OpenRouter ani kursu z NBP. Spróbuj później.', `error state ${panel().dataset.state}: ${$('#priceMsg').textContent}`);
    expect(api() === '6839.25' && localStorage.getItem(STORE) === null, 'error path changed something');
    finish({ ok: true, assertions, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions });
  }
});
</script>
"""
# The USD/PLN rate is fixtures/nbp-usd.json next to the feed: the real NBP answer of 2026-12-12 (4.1325).
PRICES_FX_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    const before = api();
    const fxRow = () => JSON.stringify(buildAssumptions()).match(/Kurs USD\/PLN[^\]]*/)[0];
    expect($('#fx').value === '3.73' && /Wartość wbudowana to kurs średni NBP z 11\.12\.2026/.test(fxRow()), `built-in rate ${$('#fx').value}`);
    click('#priceUpdate');
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'fetch');
    expect(panel().dataset.state === 'ready' && panel().dataset.fx === 'changed', `ready ${panel().dataset.state} fx ${panel().dataset.fx}`);
    const row = $('#priceFx tr[data-fx-row]');
    expect(row && row.querySelector('input').checked && /3,73 → 4,1325/.test(row.textContent), `rate row ${row && row.textContent}`);
    // the rate alone
    document.querySelectorAll('#priceChanges input:checked').forEach((b) => { b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
    click('#priceApply');
    expect(panel().dataset.state === 'applied' && state.fx === 4.1325 && $('#fx').value === '4.1325', `applied ${panel().dataset.state}, rate ${state.fx} / ${$('#fx').value}`);
    const want = computeResults(Object.assign({}, state, { fx: 4.1325 }), state.models).api.monthly.toFixed(2);
    expect(api() === want && api() !== before, `api with the NBP rate ${api()}, expected ${want} (before ${before})`);
    expect(JSON.parse(localStorage.getItem('edulab-aicalc-scenario-v3')).values.fx === 4.1325, 'scenario saved without the rate');
    expect(localStorage.getItem('edulab-aicalc-fx-seen-index') === JSON.parse(localStorage.getItem(STORE)).fx.appliedAt, 'this page did not mark the rate as taken');
    expect(document.body.dataset.prices === 'builtin' && $('#priceStatusLine').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13', `page status line ${$('#priceStatusLine').textContent}`);
    expect($('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13 · kurs NBP 4,1325 z 2026-12-11', `panel status ${$('#priceStatus').textContent}`);
    expect(/4,1325/.test(fxRow()) && /Kurs średni NBP z 2026-12-11 \(tabela 241\/A\/NBP\/2026\)/.test(fxRow()) && /nbpLive/.test(fxRow()), `assumptions row ${fxRow()}`);
    expect(/4,1325/.test($('[data-meta="advancedPanel"]').textContent), `advanced summary ${$('[data-meta="advancedPanel"]').textContent}`);
    // restore takes the rate back while the field still holds it
    expect($('#priceRestore').textContent === 'Przywróć ceny i kurs wbudowane', 'restore label with the rate in use');
    click('#priceRestore');
    expect(state.fx === 3.73 && $('#fx').value === '3.73' && api() === before && localStorage.getItem(STORE) === null, `restore: rate ${state.fx}, api ${api()}`);
    // a rate edited by hand after the apply is the user's: restore leaves it
    click('#priceFetch');
    await until(() => panel().dataset.state !== 'loading', 'second fetch');
    document.querySelectorAll('#priceChanges input:checked').forEach((b) => { b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
    click('#priceApply');
    click('#priceClose');
    const fx = $('#fx');
    fx.value = '4'; fx.dispatchEvent(new Event('input', { bubbles: true }));
    expect(state.fx === 4 && /Wartość wbudowana to kurs średni NBP z 11\.12\.2026/.test(fxRow()), 'a manual rate is still described as the NBP one');
    click('#priceUpdate');
    expect($('#priceRestore').textContent === 'Przywróć ceny wbudowane' && $('#priceStatus').textContent === 'Ceny wbudowane, sprawdzone 2026-09-13', `after a manual edit: ${$('#priceStatus').textContent}`);
    click('#priceRestore');
    expect(state.fx === 4 && $('#priceMsg').textContent === 'Przywrócono ceny wbudowane.', `restore changed a manual rate: ${state.fx}`);
    finish({ ok: true, assertions, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions });
  }
});
</script>
"""
# A rate accepted on another page is taken once on load, before the first render.
PRICES_FX_STORE = {"version": 1, "updatedAt": "2026-12-12T09:00:00.000Z", "changes": {}, "added": [],
                   "fx": {"rate": 4.1325, "date": "2026-12-11", "no": "241/A/NBP/2026", "appliedAt": "2026-12-12T09:00:00.000Z"}}
PRICES_FX_PLANT_HEAD = "<script>try { localStorage.setItem('edulab-aicalc-prices-v1', " + json.dumps(json.dumps(PRICES_FX_STORE)) + "); } catch (e) {}</script>"
PRICES_FX_STORED_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    expect(state.fx === 4.1325 && $('#fx').value === '4.1325', `rate on load ${state.fx} / ${$('#fx').value}`);
    const want = computeResults(Object.assign({}, state), state.models).api.monthly.toFixed(2);
    expect(api() === want && api() !== '6839.25', `api ${api()}, expected ${want}`);
    expect(localStorage.getItem('edulab-aicalc-fx-seen-index') === '2026-12-12T09:00:00.000Z', 'the rate was not marked as taken');
    expect(JSON.parse(localStorage.getItem('edulab-aicalc-scenario-v3')).values.fx === 4.1325, 'the taken rate was not saved with the scenario');
    expect(document.body.dataset.prices === 'builtin', 'a rate-only store is reported as updated prices');
    finish({ ok: true, assertions, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions });
  }
});
</script>
"""
PRICES_STORE = {"version": 1, "updatedAt": "2026-11-06T08:00:00.000Z", "changes": {"gpt-5.6-terra": {"pout": 14, "checkedAt": "2026-11-06"}},
                "added": [{"id": "gpt-6-luna", "name": "OpenAI GPT-6 Luna", "openrouter": "openai/gpt-6-luna", "family": "openai", "cls": "standard", "alwaysThinks": False,
                           "pin": 0.1, "pout": 0.5, "ctx": 1050000, "maxOutput": 128000, "checkedAt": "2026-11-06", "source": "https://openrouter.ai/openai/gpt-6-luna", "note": "Dodany z OpenRouter, sprawdź cenę u dostawcy."}]}
PRICES_PLANT_HEAD = "<script>try { localStorage.setItem('edulab-aicalc-prices-v1', " + json.dumps(json.dumps(PRICES_STORE)) + "); } catch (e) {}</script>"
PRICES_STORED_FLOW = r"""
<script>
window.addEventListener('load', async () => {
""" + PRICES_PRELUDE + r"""
  try {
    expect(document.body.dataset.prices === 'openrouter', 'stored prices not reported');
    expect(state.models.length === 12 && $('#model option[value="OpenAI GPT-6 Luna"]'), 'added model missing');
    expect(state.models.find((m) => m.id === 'gpt-5.6-terra').pout === 14, 'stored change not applied before the first render');
    const want = computeResults(Object.assign({}, state), state.models).api.monthly.toFixed(2);
    expect(api() === want && api() !== '6839.25', `stored api ${api()}, expected ${want}`);
    expect($('#priceStatusLine').textContent === 'Zaktualizowane z OpenRouter 2026-11-06', 'status line with a store');
    click('#csvReset');
    expect(state.models.find((m) => m.id === 'gpt-5.6-terra').pout === 14, 'Cennik wbudowany dropped the stored prices');
    click('#priceUpdate');
    click('#priceRestore');
    expect(state.models.length === 11 && api() === '6839.25', `restore: ${state.models.length} models, api ${api()}`);
    finish({ ok: true, assertions, viewport: viewport() });
  } catch (error) {
    finish({ ok: false, error: String(error && error.message || error), assertions });
  }
});
</script>
"""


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
    return _pin_default(out, "const AGENT_FIELDS = {", BASELINE_AGENT_MODEL)


def baseline_index(html: str) -> str:
    import re
    csv = (BASELINE / "models.csv").read_text(encoding="utf-8")
    html = re.sub(r'(<script id="csvData"[^>]*>)[\s\S]*?(</script>)', lambda m: m.group(1) + csv + m.group(2), html, count=1)
    html, n = re.subn(r"(const DEFAULTS = \{[\s\S]*?\n  model: ')[^']*(')", lambda m: m.group(1) + BASELINE_INDEX_MODEL + m.group(2), html, count=1)
    if n != 1:
        raise SmokeFailure("baseline: no default model in index.html DEFAULTS")
    return pin_rate(html)


@contextmanager
def prices_fixture(index: Path, script: str, head: str = ""):
    source = index.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="aicalc-prices-fixture-") as directory:
        fixture_root = Path(directory)
        text = source.replace("</body>", script + "\n</body>", 1)
        if head:
            text = text.replace("</head>", head + "\n</head>", 1)
        (fixture_root / "index.html").write_text(baseline_index(text), encoding="utf-8")
        if (index.parent / "assets").is_dir():
            shutil.copytree(index.parent / "assets", fixture_root / "assets")
        copy_shared(index.parent, fixture_root)
        core = fixture_root / "sub" / "core.js"
        core.write_text(baseline_core(core.read_text(encoding="utf-8")), encoding="utf-8")
        yield fixture_root


def run_prices_smoke(browser: str, index: Path) -> list[str]:
    lines: list[str] = []
    cases = [
        ("prices", PRICES_FLOW, "", PRICES_QUERY),
        ("prices-error", PRICES_ERROR_FLOW, "", "?pricesUrl=fixtures/none/missing.json"),
        ("rate", PRICES_FX_FLOW, "", PRICES_QUERY),
        ("rate-stored", PRICES_FX_STORED_FLOW, PRICES_FX_PLANT_HEAD, ""),
        ("prices-stored", PRICES_STORED_FLOW, PRICES_PLANT_HEAD, ""),
    ]
    for tag, script, head, query in cases:
        with prices_fixture(index, script, head) as root:
            with local_server(root) as server:
                for name, size in (("desktop", (1280, 900)), ("mobile", (390, 844))):
                    label = f"index {tag} http {name}"
                    url = f"http://127.0.0.1:{server.server_port}/index.html{query}"
                    probe_http(url)
                    parser = ContractParser()
                    parser.feed(run_browser(browser, url, label, window_size=size, virtual_time_ms=15000))
                    parser.close()
                    body = next((r["attrs"] for r in parser.records if r["tag"] == "body"), {})
                    encoded = body.get(PRICES_MARKER, "")
                    if not encoded:
                        raise SmokeFailure(f"{label}: the flow emitted no {PRICES_MARKER} (page script error?)")
                    payload = json.loads(unquote(encoded))
                    if payload.get("ok") is not True:
                        raise SmokeFailure(f"{label}: {payload.get('error')} (after {payload.get('assertions')} assertions)")
                    vp = payload["viewport"]
                    if int(vp["scrollWidth"]) > int(vp["width"]) + 1:
                        raise SmokeFailure(f"{label}: horizontal overflow ({vp['scrollWidth']}px > {vp['width']}px)")
                    lines.append(f"{label}: {payload['assertions']} assertions")
    return lines


def run_smoke(root: Path) -> list[tuple[str, int, int]]:
    browser = find_browser()
    index = root / "index.html"
    if not index.is_file():
        raise SmokeFailure(f"Repository has no {index}")

    results: list[tuple[str, int, int]] = []
    with local_server(root) as server:
        http_url = f"http://127.0.0.1:{server.server_port}/?verify=1"
        probe_http(http_url)
        http_dom = run_browser(browser, http_url, "HTTP smoke")
        http_passed, http_total = check_dom_contract(http_dom, "HTTP smoke")
        results.append(("http://", http_passed, http_total))

        # Chromium accepts a query component on a file URI.  Keep this check
        # because the app promises to remain usable when opened without a server.
        file_url = f"{index.resolve().as_uri()}?verify=1"
        file_dom = run_browser(browser, file_url, "file:// smoke")
        file_passed, file_total = check_dom_contract(file_dom, "file:// smoke")
        results.append(("file://", file_passed, file_total))

    results.extend(run_capacity_smoke(browser, index))
    HEADER_LINES.extend(run_header_smoke(browser, index))
    HEADER_LINES.extend(run_prices_smoke(browser, index))

    return results


HEADER_LINES: list[str] = []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="repository root (default: directory containing this tests/ folder)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = args.root.resolve()
    try:
        results = run_smoke(root)
    except BrowserUnavailable as error:
        print(f"browser-smoke: unavailable: {error}", file=sys.stderr)
        return 1
    except SmokeFailure as error:
        print(f"browser-smoke: FAIL: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("browser-smoke: interrupted", file=sys.stderr)
        return 130
    except Exception as error:
        print(f"browser-smoke: FAIL: unexpected error: {error}", file=sys.stderr)
        return 1

    browser = os.environ.get("AICALC_BROWSER") or "Chrome/Chromium"
    print(f"browser-smoke: PASS ({browser})")
    for protocol, passed, total in results:
        print(f"  {protocol} #app ready; calculator checks {passed}/{total}")
    for line in HEADER_LINES:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
