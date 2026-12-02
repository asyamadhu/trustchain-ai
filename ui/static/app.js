import {api, post} from './api.js';
import {h, badge, empty} from './dom.js';
import * as decision from './views/decision.js';
import * as sources from './views/sources.js';
import * as ledger from './views/ledger.js';
import * as failure from './views/failure.js';
import * as preview from './views/preview.js';
import * as integrity from './views/integrity.js';
import * as live from './views/live.js';

const TABS = [['live', 'Control Room', live], ['decision', 'Decisions', decision], ['sources', 'Sources & trust', sources], ['ledger', 'Outcome ledger', ledger],
              ['failure', 'Failure attribution', failure], ['preview', 'Learning & preview', preview], ['integrity', 'Integrity', integrity]];
let current = 'live';
const view = document.getElementById('view');
const tabs = document.getElementById('tabs');

function renderTabs() {
  tabs.replaceChildren(...TABS.map(([id, label]) => h('button', {class: id === current ? 'active' : '', onclick: () => go(id)}, label)));
}
export async function go(id) {
  if (current !== id) { const prev = TABS.find(t => t[0] === current); if (prev && prev[2].teardown) prev[2].teardown(); }
  current = id; renderTabs();
  view.replaceChildren(h('p', {class: 'muted'}, 'Loading…'));
  try { await TABS.find(t => t[0] === id)[2].render(view); }
  catch (e) { view.replaceChildren(h('div', {class: 'card'}, h('h3', {}, 'Could not load this view'), h('p', {class: 'muted'}, String(e.message || e)))); }
}

let loading = false;
function toast(text) {
  if (loading) return;
  const box = document.getElementById('toasts');
  while (box.children.length >= 4) box.firstChild.remove();
  const t = h('div', {class: 'toast'}, text);
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), 6000);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

document.getElementById('load').addEventListener('click', async (ev) => {
  const btn = ev.currentTarget, status = document.getElementById('status');
  loading = true; btn.disabled = true; status.textContent = 'Starting simulation…';
  try {
    await post('/demo/load?scenario=' + encodeURIComponent(document.getElementById('scenario').value) + '&n=600');
    for (;;) {                       // the server runs it in the background; poll until it finishes
      await sleep(2000);
      const j = await api('/demo/status');
      if (j.status === 'running') { status.textContent = `Running simulation… ${Math.round(j.elapsed_s)} s`; continue; }
      if (j.status === 'error') throw new Error(j.error);
      const r = j.result;
      status.textContent = `Loaded ${r.loaded}: ${r.cases} cases, ${r.breaker_events} trust transitions.`;
      break;
    }
    await go(current);
  } catch (e) { status.textContent = 'Failed: ' + (e.message || 'server did not answer (it may be waking up; try again)'); }
  loading = false; btn.disabled = false;
});

function connect() {
  try {
    const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
    ws.onmessage = (m) => {
      const e = JSON.parse(m.data);
      if (e.type === 'breaker') toast(`${e.source_id}: ${e.from} → ${e.to}`);
      if (e.type === 'learning') toast(e.accepted ? 'Parameter update accepted' : 'Parameter update rejected by gate');
    };
    ws.onclose = () => setTimeout(connect, 5000);
  } catch (e) { /* websocket unavailable */ }
}
connect();
go('live');
