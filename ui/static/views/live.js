// Control Room: a live simulation you can poke. Everything the backend is doing is on this one page.
import {api, post} from '../api.js';
import {h, badge, prob, pct, num, ACTION_KIND, TRUST_KIND} from '../dom.js';
import {chart} from '../charts.js';
import {show as showDecision} from './decision.js';

const SRC_COLORS = ['#1f6feb', '#c4281c', '#18794e', '#b25e09', '#8250df', '#0a8ea0'];
const KIND_DOT = {gate: '#c4281c', bug: '#c4281c', fault: '#c4281c', breaker: '#b25e09', learning: '#8250df', tamper: '#c4281c', info: '#657080', error: '#c4281c'};
const FAULT_HELP = {
  silent_wrong: 'The source keeps answering but quietly misses fraud. The hardest failure to notice.',
  false_alarm: 'The source starts flagging innocent customers.',
  stale: 'The source returns old data.',
  outage: 'The source stops answering.',
  shared_upstream: 'The source’s upstream data vendor shifts, so every source that shares it goes wrong together.',
};

let S = null;                 // latest state from the server
let timer = null, busy = false, lastHist = 0, seen = new Set();
let story = {running: false, abort: false};
let ui = {};                  // references to DOM pieces updated in place
let hist = [];                // history points kept for the chart
let chartObj = null;

const clock = (t) => `day ${Math.floor(t / 86400)} ${String(Math.floor((t % 86400) / 3600)).padStart(2, '0')}:${String(Math.floor((t % 3600) / 60)).padStart(2, '0')}`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function teardown() {
  if (timer) clearInterval(timer);
  timer = null; story.abort = true; chartObj = null;
}

export async function render(root) {
  teardown(); story = {running: false, abort: false}; lastHist = 0; hist = []; seen = new Set(); ui = {};
  const st = await api('/live/state');
  if (!st.started) { root.replaceChildren(intro(root)); return; }
  build(root);
  S = st; hist = st.history.slice(); lastHist = st.hist_n; ui.speed.value = st.cps; ui.speedLabel.textContent = Math.round(st.cps) + ' cases/s'; paint();
  timer = setInterval(poll, 1000);
}

function intro(root) {
  return h('div', {class: 'card hero'},
    h('h2', {}, 'Control Room'),
    h('p', {}, 'A live, simulated stream of payment decisions runs through the real engine. You can break a data source while it runs and watch the system notice, contain the damage, and prove what it did.'),
    h('p', {class: 'muted small'}, 'All traffic here is simulated. The system is never told which faults you plant: it only sees evidence and probe answers.'),
    h('button', {class: 'primary', onclick: async (e) => { e.currentTarget.disabled = true; await post('/live/start?cps=6'); render(root); }}, 'Start the live simulation'));
}

// ---------------- layout ----------------
function build(root) {
  ui.story = h('div', {class: 'story hidden'});
  ui.clock = h('b', {}, '');
  ui.run = h('button', {class: 'primary', onclick: toggleRun}, 'Pause');
  ui.speed = h('input', {type: 'range', min: 1, max: 25, value: 6, oninput: (e) => { ui.speedLabel.textContent = e.target.value + ' cases/s'; debounceSpeed(e.target.value); }});
  ui.speedLabel = h('span', {class: 'muted small'}, '6 cases/s');
  ui.storyBtn = h('button', {onclick: toggleStory}, 'Run guided story');
  const controls = h('div', {class: 'card controls-row'},
    h('div', {}, ui.run, ' ', h('button', {onclick: reset}, 'Reset')), h('div', {class: 'speed'}, 'Speed ', ui.speed, ' ', ui.speedLabel),
    h('div', {}, 'Simulated time: ', ui.clock), h('div', {}, ui.storyBtn));

  ui.kpis = h('div', {class: 'kpis'});
  ui.flow = h('div', {class: 'flow'});
  const pipeline = h('div', {class: 'card'}, h('h3', {}, 'How a decision is made, live'),
    h('p', {class: 'muted small'}, 'Every case goes left to right. Each box shows what that step is doing right now.'), ui.flow);

  ui.tiles = h('div', {class: 'tiles'});
  const cv = h('canvas');
  ui.chartNote = h('p', {class: 'muted small'}, 'Each line is the system’s confidence that a source has fallen below its contract. Crossing the dashed line quarantines the source.');
  const health = h('div', {class: 'card'}, h('h3', {}, 'Source health (from probes with known answers)'), ui.chartNote, h('div', {class: 'chartbox'}, cv));
  chartObj = makeChart(cv);

  ui.kind = h('select', {onchange: helpText}, Object.keys(FAULT_HELP).map(k => h('option', {value: k}, k.replaceAll('_', ' '))));
  ui.target = h('select', {});
  ui.sev = h('input', {type: 'range', min: 0, max: 100, value: 10, oninput: (e) => { ui.sevLabel.textContent = e.target.value + '%'; }});
  ui.sevLabel = h('span', {class: 'muted small'}, '10%');
  ui.aware = h('input', {type: 'checkbox'});
  ui.help = h('p', {class: 'muted small'}, FAULT_HELP.silent_wrong);
  const inject = h('div', {class: 'card', id: 'inject'}, h('h3', {}, 'Break something'),
    h('p', {class: 'muted small'}, 'The system is not told. Watch the health chart and the event log.'),
    h('div', {class: 'form'},
      h('label', {}, 'Fault', ui.kind), h('label', {}, 'Source', ui.target),
      h('label', {}, 'Remaining ability (lower is worse)', h('div', {}, ui.sev, ' ', ui.sevLabel)),
      h('label', {class: 'check'}, ui.aware, ' Source recognises probes and answers them honestly (probe-aware adversary)')),
    ui.help,
    h('div', {}, h('button', {class: 'danger', onclick: doInject}, 'Inject fault'), ' ', h('button', {onclick: async () => { await post('/live/clear'); poll(); }}, 'Clear all faults')),
    h('hr'), h('h3', {}, 'Break the decision code itself'),
    h('p', {class: 'muted small'}, 'A software bug, not a data fault: the fusion step starts ignoring its strongest source. The independent verifier disagrees with the engine, and every affected decision is held instead of released.'),
    h('div', {}, h('button', {class: 'danger', onclick: async () => { await post('/live/bug'); poll(); }}, 'Inject a bug into the engine'), ' ',
      h('button', {onclick: async () => { await post('/live/fixbug'); poll(); }}, 'Fix the bug')));

  ui.ticker = h('div', {class: 'ticker'});
  ui.detail = h('div', {}, h('p', {class: 'muted small'}, 'Click a decision to open its evidence and verify it independently.'));
  const decisions = h('div', {class: 'grid2'},
    h('div', {class: 'card'}, h('h3', {}, 'Decisions as they happen'),
      h('p', {class: 'muted small'}, '“Truth” is known only because this is a simulation. A tick means the system was right.'), ui.ticker),
    h('div', {class: 'card'}, ui.detail));

  ui.audit = h('div', {});
  ui.events = h('ul', {class: 'events'});
  const lower = h('div', {class: 'grid2'},
    h('div', {class: 'card'}, h('h3', {}, 'Self-audit and tamper-evidence'), ui.audit),
    h('div', {class: 'card'}, h('h3', {}, 'What the system just did'), ui.events));

  root.replaceChildren(ui.story, controls, ui.kpis, pipeline, h('div', {class: 'grid2'}, health, h('div', {}, h('div', {class: 'card'}, h('h3', {}, 'Sources'), ui.tiles), inject)), decisions, lower);
}

function makeChart(cv) {
  const marks = {
    id: 'marks',
    afterDraw(c) {
      const {ctx, chartArea: a, scales: {x}} = c; if (!a) return;
      ctx.save(); ctx.lineWidth = 1.5;
      for (const m of (ui.markers || [])) {
        const idx = hist.findIndex(p => p.i >= m.i); if (idx < 0) continue;
        const px = x.getPixelForValue(idx); if (px < a.left || px > a.right) continue;
        ctx.strokeStyle = m.color; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(px, a.top); ctx.lineTo(px, a.bottom); ctx.stroke();
        ctx.setLineDash([]); ctx.fillStyle = m.color; ctx.font = '11px system-ui'; ctx.fillText(m.label, Math.min(px + 3, a.right - 60), a.top + 11 + (m.row || 0) * 12);
      }
      ctx.restore();
    }};
  return chart(cv, {type: 'line', data: {labels: [], datasets: []}, plugins: [marks],
    options: {animation: false, responsive: true, maintainAspectRatio: false, interaction: {mode: 'index', intersect: false},
      scales: {y: {min: 0, max: 1, title: {display: true, text: 'P(source below contract)'}}, x: {ticks: {maxTicksLimit: 6}}},
      plugins: {legend: {position: 'bottom', labels: {boxWidth: 10}}}}});
}

// ---------------- polling ----------------
async function poll() {
  if (busy) return; busy = true;
  try {
    const st = await api('/live/state?since=' + lastHist);
    if (!st.started) return;
    S = st;
    if (st.history.length) { hist.push(...st.history); hist = hist.slice(-240); lastHist = st.hist_n; }
    paint();
  } catch (e) { /* server busy or restarting; try again next tick */ } finally { busy = false; }
}

function paint() {
  if (!S || !ui.flow || !ui.flow.isConnected) return;
  ui.clock.textContent = clock(S.t);
  ui.run.textContent = S.paused ? (S.capped ? 'Cap reached' : 'Resume') : 'Pause';
  ui.run.disabled = S.capped;
  paintKpis(); paintFlow(); paintTiles(); paintChart(); paintTicker(); paintAudit(); paintEvents();
  if (ui.target.options.length !== S.sources.length) ui.target.replaceChildren(...S.sources.map(s => h('option', {value: s.id}, s.id)));
  if (S.error) ui.chartNote.textContent = 'Simulation stopped: ' + S.error;
}

function paintKpis() {
  const c = S.counts, legit = c.cases - c.fraud;
  const card = (label, value, sub) => h('div', {class: 'kpi'}, h('div', {class: 'muted small'}, label), h('div', {class: 'big'}, value), h('div', {class: 'muted small'}, sub));
  ui.kpis.replaceChildren(
    card('Decisions made', c.cases, `${c.blocked} held or escalated`),
    card('Fraud stopped', c.fraud ? pct(c.fraud_blocked / c.fraud, 0) : 'n/a', `${c.fraud_blocked} of ${c.fraud} fraud cases · ${c.fraud_allowed} got through`),
    card('Innocent customers held', legit ? pct(c.legit_blocked / legit, 1) : 'n/a', `${c.legit_blocked} of ${legit}`),
    card('Outcomes learned', S.labels.matured || 0, `${S.labels.pending || 0} still pending`));
}

function paintFlow() {
  const srcs = S.sources, q = srcs.filter(s => s.trust === 'quarantined').length, rt = srcs.filter(s => s.trust === 'retesting').length;
  const last = S.decisions[0], sc = S.selfcheck;
  const fresh = last && !seen.has(last.package_id);
  const stage = (n, title, body, metric, cls = '') => h('div', {class: 'stage ' + cls}, h('div', {class: 'sn'}, n), h('div', {class: 'st'}, title), h('div', {class: 'muted small'}, body), h('div', {class: 'sm'}, metric));
  const arrow = () => h('div', {class: 'arrow' + (fresh ? ' pulse' : '')}, '→');
  ui.flow.replaceChildren(
    h('div', {class: 'stage srcs'}, h('div', {class: 'st'}, 'Evidence sources'), h('div', {class: 'muted small'}, 'Six outside signals vote on each case'),
      h('div', {class: 'chips'}, srcs.map(s => h('span', {class: 'chip t-' + s.trust + (s.fault ? ' faulty' : ''), title: s.id + ': ' + s.trust}, s.id.replaceAll('_', ' '))))),
    arrow(), stage(1, 'Weigh', 'Skip quarantined or stale sources; count shared upstreams once', `${srcs.length - q - rt} trusted · ${q} quarantined · ${rt} retesting`, q ? 'warnflow' : ''),
    arrow(), stage(2, 'Fuse', 'Combine evidence three ways and take the cautious interval', last ? `last P(fraud) ${prob(last.p, 2)}` : '…'),
    arrow(), stage(3, 'Check conflict', 'Do the sources disagree?', last ? `conflict ${num(last.conflict, 2)}` : '…'),
    arrow(), stage(4, 'Decide', 'Pick the cheapest action', last ? last.action : '…', last ? 'act-' + last.action : ''),
    arrow(), stage(5, 'Record', 'Hash-link the decision to the audit chain', `${S.chain.head_seq} entries · ${S.chain.head_hash}…`),
    arrow(), stage(6, 'Verify, then release', 'A separate verifier re-computes every decision first', S.gate ? `${S.gate.checked - S.gate.held} released · ${S.gate.held} held` : 'warming up', (S.gate && S.gate.held) || sc.failed ? 'warnflow' : ''));
}

function paintTiles() {
  ui.tiles.replaceChildren(...S.sources.map((s, i) => {
    const bad = s.p_below > 0.9, mid = s.p_below > 0.3;
    return h('div', {class: 'tile' + (s.fault ? ' faulty' : '')},
      h('div', {class: 'trow'}, h('b', {}, s.id), badge(s.trust, TRUST_KIND[s.trust])),
      h('div', {class: 'muted small'}, `upstream: ${s.lineage}`),
      h('div', {class: 'bar'}, h('i', {style: `width:${Math.max(2, s.p_below * 100)}%;background:${bad ? 'var(--bad)' : mid ? 'var(--warn)' : 'var(--ok)'}`})),
      h('div', {class: 'small'}, `P(below contract) ${prob(s.p_below, 1)} · catches ${pct(s.se, 0)} of fraud (needs ${pct(s.floor_se, 0)})`),
      s.fault ? h('div', {class: 'small planted'}, `Planted fault: ${s.fault.type.replaceAll('_', ' ')}${s.fault.probe_honest ? ' (probe-aware)' : ''}. Hidden from the system.`) : '',
      h('div', {}, h('button', {class: 'mini', onclick: () => { ui.target.value = s.id; document.getElementById('inject').scrollIntoView({behavior: 'smooth', block: 'center'}); }}, 'Break this source')));
  }));
}

function paintChart() {
  if (!chartObj) return;
  const ids = S.sources.map(s => s.id);
  chartObj.data.labels = hist.map(p => clock(p.t));
  chartObj.data.datasets = ids.map((id, k) => ({label: id, data: hist.map(p => p.p[id]), borderColor: SRC_COLORS[k % 6], backgroundColor: SRC_COLORS[k % 6], borderWidth: 2, pointRadius: 0, tension: 0.2}))
    .concat([{label: 'quarantine line', data: hist.map(() => 0.99), borderColor: '#657080', borderDash: [6, 4], borderWidth: 1, pointRadius: 0}]);
  const marks = [];
  for (const e of S.events) {
    const p = hist.find(x => x.t >= e.t); if (!p) continue;
    if (e.kind === 'fault') marks.push({i: p.i, color: '#c4281c', label: e.text.startsWith('FAULT') ? 'fault planted' : 'fault cleared', row: 0});
    if (e.kind === 'breaker' && e.text.includes('to quarantined')) marks.push({i: p.i, color: '#b25e09', label: 'quarantined', row: 1});
    if (e.kind === 'breaker' && e.text.includes('to trusted')) marks.push({i: p.i, color: '#18794e', label: 'trusted again', row: 2});
  }
  ui.markers = marks;
  chartObj.update('none');
}

function paintTicker() {
  const rows = S.decisions.map(d => {
    const blocked = d.action === 'HOLD' || d.action === 'ESCALATE';
    const right = blocked === (d.truth === 1);
    const isNew = !seen.has(d.package_id);
    return h('div', {class: 'tick' + (isNew ? ' new' : ''), onclick: () => { ui.sel = d.package_id; showDecision(ui.detail, d.package_id); }},
      h('span', {class: 'muted small tt'}, clock(d.t)), badge(d.action, ACTION_KIND[d.action]), d.gated ? badge('held by self-check', 'bad') : '', h('span', {class: 'tp'}, prob(d.p, 1)),
      h('span', {class: 'muted small'}, '₹' + d.amount.toFixed(0)), h('span', {class: 'truth ' + (d.truth ? 'fr' : 'lg')}, d.truth ? 'fraud' : 'legit'),
      h('span', {class: right ? 'okmark' : 'badmark'}, right ? '✓' : '✗'));
  });
  ui.ticker.replaceChildren(...rows);
  S.decisions.forEach(d => seen.add(d.package_id));
}

function invariantsBlock() {
  const iv = S.invariants || {runs: 0, checked: 0, failed: 0, last: []};
  return h('div', {class: 'small'},
    h('p', {}, `Sanity checks: ${iv.checked - iv.failed} of ${iv.checked} passed `, iv.failed ? badge(iv.failed + ' FAILED', 'bad') : badge('all good', 'ok'),
      h('span', {class: 'muted'}, `  (every 5th decision is re-run with changes that must not matter)`)),
    h('ul', {class: 'inv'}, (iv.last || []).map(c => h('li', {}, c.ok ? '✓ ' : '✗ ', c.label, c.detail ? h('span', {class: 'muted'}, ' · ' + c.detail) : ''))));
}

function paintAudit() {
  const c = S.chain, sc = S.selfcheck, t = S.tampered;
  ui.audit.replaceChildren(
    h('p', {}, badge(c.ok ? 'chain intact' : 'TAMPERING DETECTED', c.ok ? 'ok' : 'bad'), ` ${c.entries} entries checked${c.ok ? '' : `; first bad entry ${c.first_bad_seq}`}`),
    S.engine_bug || (S.gate && S.gate.held) ? h('div', {class: 'tampered'}, h('p', {class: 'small'}, h('b', {}, S.engine_bug ? 'The decision code is faulty. ' : 'Earlier, the self-check stopped a faulty engine. '),
      `${S.gate.held} of ${S.gate.checked} decisions were held for review because the independent verifier disagreed with the engine.`)) : '',
    h('p', {class: 'small'}, `Release gate: every decision is re-computed by the independent verifier before it is released. ${S.gate ? S.gate.checked : 0} checked, ${S.gate ? S.gate.held : 0} held.`),
    h('p', {class: 'small'}, `Self-checks: ${sc.ok} of ${sc.checked} sampled decisions re-computed by the independent verifier and anchored to the chain` + (sc.failed ? `, ${sc.failed} FAILED` : '.')),
    invariantsBlock(),
    h('p', {class: 'muted small'}, 'Every decision, label, trust change and model update is hash-linked to the one before. Editing any entry breaks every link after it. Nobody, including the operator, can quietly rewrite history.'),
    h('div', {}, h('button', {class: 'danger', disabled: !!t, onclick: async () => { await post('/live/tamper'); poll(); }}, 'Tamper with a recorded decision'), ' ',
      h('button', {disabled: !t, onclick: async () => { await post('/live/restore'); ui.tamperOut = null; poll(); }}, 'Restore it')),
    t ? h('div', {class: 'tampered'}, h('p', {class: 'small'}, `Entry ${t.seq}: decision ${t.case_id} was changed from ${t.from} to ${t.to}.`),
      h('button', {onclick: () => verifyTampered(t)}, 'Verify that decision'), h('div', {id: 'tout'})) : '');
}

async function verifyTampered(t) {
  const out = document.getElementById('tout'); out.replaceChildren(h('p', {class: 'muted small'}, 'Checking…'));
  const v = await post('/verify/' + encodeURIComponent(t.package_id));
  const bad = (v.anchors.checks || []).filter(c => !c.ok);
  out.replaceChildren(h('p', {class: 'small'}, 'Recomputed from its own contents: ', badge(v.ok ? 'consistent' : 'inconsistent', v.ok ? 'ok' : 'bad'),
    ' · Matches the audit chain: ', badge(v.anchors.ok ? 'yes' : 'NO', v.anchors.ok ? 'ok' : 'bad')),
    bad.length ? h('p', {class: 'small muted'}, 'Failed anchor check: ' + bad.map(c => c.name + (c.detail ? ' (' + c.detail + ')' : '')).join('; ')) : '');
}

function paintEvents() {
  ui.events.replaceChildren(...S.events.slice(0, 14).map(e => h('li', {}, h('span', {class: 'dot', style: 'background:' + (KIND_DOT[e.kind] || '#657080')}), h('span', {class: 'muted small'}, clock(e.t) + '  '), e.text)));
  if (!S.events.length) ui.events.replaceChildren(h('li', {class: 'muted small'}, 'Nothing yet. Break a source to see the system react.'));
}

// ---------------- actions ----------------
let speedT = null;
function debounceSpeed(v) { clearTimeout(speedT); speedT = setTimeout(() => post('/live/speed?cps=' + v), 250); }
async function toggleRun() { await post(S.paused ? '/live/start?cps=' + ui.speed.value : '/live/pause'); poll(); }
async function reset() { story.abort = true; await post('/live/start?reset=true&cps=' + ui.speed.value); lastHist = 0; hist = []; seen = new Set(); poll(); }
function helpText() { ui.help.textContent = FAULT_HELP[ui.kind.value] || ''; }
async function doInject() {
  await post('/live/fault', {kind: ui.kind.value, source_id: ui.target.value, severity: ui.sev.value / 100, probe_aware: ui.aware.checked}); poll();
}

// ---------------- guided story ----------------
function caption(n, total, text) {
  ui.story.classList.remove('hidden');
  ui.story.replaceChildren(h('div', {class: 'sstep'}, `Step ${n} of ${total}`), h('div', {class: 'stext'}, text));
}
async function waitFor(cond, ms) {
  const t0 = Date.now();
  while (!story.abort && Date.now() - t0 < ms) { if (S && cond(S)) return true; await sleep(500); }
  return false;
}
const src = (id) => (st) => st.sources.find(s => s.id === id);

async function toggleStory() {
  if (story.running) { story.abort = true; return; }
  story = {running: true, abort: false}; ui.storyBtn.textContent = 'Stop story';
  try { await runStory(); } finally {
    story.running = false; if (ui.storyBtn && ui.storyBtn.isConnected) ui.storyBtn.textContent = 'Run guided story';
  }
}

async function runStory() {
  const T = 10, id = 'device_risk';
  await post('/live/start?reset=true&cps=8'); lastHist = 0; hist = []; seen = new Set(); await sleep(800); await poll();
  caption(1, T, 'Everything is healthy. Six outside sources vote on every payment. Meanwhile the system keeps quizzing each source with questions whose answers it already knows. Those are the probes behind the health chart.');
  await waitFor(s => s.counts.cases >= 80, 30000); if (story.abort) return;

  caption(2, T, `Now we secretly break ${id}. It will keep answering every request, but it will miss almost all fraud. Nothing tells the system. This is a silent failure.`);
  await post('/live/fault', {kind: 'silent_wrong', source_id: id, severity: 0.1, probe_aware: false});
  await waitFor(s => src(id)(s).p_below > 0.3, 30000); if (story.abort) return;

  caption(3, T, 'The probes are failing. Watch the line for the broken source climb: the system is becoming sure this source is no longer doing its job.');
  await waitFor(s => src(id)(s).trust === 'quarantined', 60000); if (story.abort) return;

  caption(4, T, 'Contained. The source is quarantined and its evidence now counts for nothing. Click any new decision below: it shows the source as “quarantined” and not used. Nobody had to notice by hand.');
  await sleep(9000); if (story.abort) return;

  caption(5, T, 'Now the source is repaired. The system does not simply trust it again. It waits, re-tests it on fresh probes, and restores it only when it is clearly healthy.');
  await post('/live/clear');
  await waitFor(s => src(id)(s).trust === 'trusted', 120000); if (story.abort) return;

  caption(6, T, 'Back to normal. Now a different problem: someone with database access quietly edits a stored decision, releasing a payment the system had held…');
  await sleep(2500); await post('/live/tamper'); await waitFor(s => !s.chain.ok, 15000); if (story.abort) return;

  caption(7, T, 'Caught. The audit chain is broken at the edited entry. Press “Verify that decision” in the self-audit panel: the decision is internally consistent, but it no longer matches the chain.');
  document.querySelector('.tampered')?.scrollIntoView({behavior: 'smooth', block: 'center'});
  await sleep(14000); if (story.abort) return;

  caption(8, T, 'Restored. One more failure, the nastiest: a bug in the decision code itself. No data is wrong; the engine is. Watch the engine.');
  await post('/live/restore'); await sleep(3500); if (story.abort) return;
  await post('/live/bug');
  caption(9, T, 'The engine now ignores its strongest source. A separate verifier re-computes every decision before release, sees the disagreement, and the system holds the case for a person instead of acting on a wrong answer.');
  await waitFor(s => s.gate.held >= 5, 30000); if (story.abort) return; await sleep(6000); if (story.abort) return;
  await post('/live/fixbug');
  caption(10, T, 'Fixed. In about two and a half minutes: a silent data failure contained without human help, a re-test before trust returned, a forged record exposed, and a software bug stopped before it could act. All on simulated data.');
}
