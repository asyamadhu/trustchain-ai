import {api, post} from '../api.js';
import {h, badge, empty, pct, table, ACTION_KIND} from '../dom.js';

const LABEL_KIND = {necessary: 'bad', individually_sufficient: 'bad', interacting: 'warn', contributing: 'warn', unidentified: 'n'};

export async function render(root) {
  const f = await api('/failures?limit=25');
  if (!f.length) return root.replaceChildren(empty('No wrong-side decisions among matured cases yet. Load a scenario with a fault (e.g. silent_wrong).'));
  const out = h('div', {}, h('p', {class: 'muted'}, 'Select a failed decision to see which evidence it hinged on.'));
  const rows = f.map(r => ({id: r.package_id, cells: [r.case_id, badge(r.action, ACTION_KIND[r.action]), r.label ? 'was fraud' : 'was legitimate', pct(r.p, 2), '₹' + r.amount.toFixed(0)]}));
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'Decisions that landed on the wrong side'), table(['case', 'action', 'truth', 'P(fraud)', 'amount'], rows, r => explain(out, r.id))),
    h('div', {class: 'card'}, out)));
}

async function explain(out, id) {
  out.replaceChildren(h('p', {class: 'muted'}, 'Re-running the decision with each source removed or corrected…'));
  const r = await post('/attribute/' + encodeURIComponent(id));
  const rows = Object.entries(r.sources || {}).map(([s, v]) => ({cells: [s, badge(v.label.replaceAll('_', ' '), LABEL_KIND[v.label]),
    v.neutralize_repairs ? 'yes' : 'no', v.correct_repairs ? 'yes' : 'no']}));
  out.replaceChildren(h('h3', {}, r.headline), r.details.length ? h('ul', {class: 'small'}, r.details.map(d => h('li', {}, d))) : '',
    rows.length ? table(['source', 'role', 'removing it repairs?', 'correcting it repairs?'], rows) : '',
    h('p', {class: 'muted small'}, 'Shows which evidence, if different, would have prevented this failure. That is not the same as finding a broken source: in tests against planted faults it did not locate them better than chance. Broken sources are found by the probes on the Sources tab.'));
}
