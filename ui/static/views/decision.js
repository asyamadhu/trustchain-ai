import {api, post} from '../api.js';
import {h, badge, empty, pct, num, table, ACTION_KIND, STATE_KIND, TRUST_KIND, prob} from '../dom.js';

export async function render(root) {
  const list = await api('/packages?limit=40');
  if (!list.length) return root.replaceChildren(empty('No decisions yet. Click "Load simulated scenario" at the top, or POST to /api/decide.'));
  const detail = h('div', {}, h('p', {class: 'muted'}, 'Select a decision.'));
  const rows = list.map(p => ({id: p.package_id, cells: [p.case_id, badge(p.action, ACTION_KIND[p.action]), prob(p.p, 2), '₹' + p.amount.toFixed(0)]}));
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'Recent decisions'), table(['case', 'action', 'P(fraud)', 'amount'], rows, r => show(detail, r.id))),
    h('div', {class: 'card'}, detail)));
  show(detail, rows[0].id);
}

export async function show(el, id) {
  el.replaceChildren(h('p', {class: 'muted'}, 'Loading…'));
  const p = await api('/packages/' + encodeURIComponent(id));
  const c = p.confidence, u = c.prediction_uncertainty;
  const ev = table(['source', 'said', 'state', 'why', 'LR'], p.evidence.map(r => ({cells: [
    r.source_id, r.fired ? 'fraud signal' : 'quiet', badge(r.state.replaceAll('_', ' '), STATE_KIND[r.state]), r.reason || '', r.log_lr ? Math.exp(r.log_lr).toFixed(2) : '—']})));
  const un = p.unfetched.length ? table(['not fetched', 'state', 'worth fetching?'], p.unfetched.map(r => ({cells: [
    r.source_id, badge(r.state.replaceAll('_', ' '), STATE_KIND[r.state]),
    r.voi ? (r.voi.fetch ? badge('yes, net +' + r.voi.net.toFixed(2), 'warn') : (r.voi.note || 'no')) : '—']}))) : h('p', {class: 'muted small'}, 'Every registered source was fetched.');
  const out = h('div', {id: 'verifyout'});
  let rel = null;
  try { rel = await api('/release/' + encodeURIComponent(id)); } catch (e) { /* older than this session's memory */ }
  const gate = rel && rel.gated ? h('div', {class: 'tampered'}, h('b', {}, 'Held for review: the self-check failed before release. '),
    h('span', {class: 'small'}, `The engine said ${rel.engine_action}, but the independent verifier disagreed (${rel.failed.join(', ')}), so the case was held instead.`)) : '';
  el.replaceChildren(gate,
    h('div', {style: 'display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap'},
      h('div', {}, h('span', {class: 'big'}, p.action), ' ', badge(prob(p.p, 2) + ' fraud', ACTION_KIND[p.action])),
      h('button', {class: 'primary', onclick: () => verify(out, id)}, 'Verify independently')),
    h('dl', {class: 'kv small'},
      h('dt', {}, 'Probability'), h('dd', {}, `${prob(c.probability, 2)}  (range ${prob(u.lo, 1)} to ${prob(u.hi, 1)})`),
      h('dt', {}, 'Evidence quality'), h('dd', {}, pct(c.evidence_quality, 0) + ' of the registry’s informativeness was used'),
      h('dt', {}, 'Calibration'), h('dd', {}, c.calibration.ece == null ? 'no matured labels yet' : `ECE ${num(c.calibration.ece)} over ${c.calibration.n} matured cases`),
      h('dt', {}, 'Conflict'), h('dd', {}, num(p.conflict.mass, 2) + (p.guard && p.guard.triggered ? ` — guard raised ${p.guard.cost_optimal_action} to ${p.guard.final_action}` : '')),
      h('dt', {}, 'Methods'), h('dd', {}, `A ${prob(p.methods.A.p, 2)} · B ${prob(p.methods.B.p, 2)} · C ${prob(p.methods.C.p, 2)} (used: ${p.selected_method})`),
      h('dt', {}, 'Package hash'), h('dd', {}, h('code', {}, p.package_hash.slice(0, 20) + '…'))),
    h('h3', {style: 'margin-top:12px'}, 'Evidence'), ev, h('h3', {style: 'margin-top:12px'}, 'Evidence not used'), un, out);
}

function anchorBadge(a) {
  if (!a) return badge('n/a', 'n');
  return a.ok ? badge('ANCHORED', 'ok') : badge('NOT ANCHORED', 'bad');
}

async function verify(out, id) {
  out.replaceChildren(h('p', {class: 'muted'}, 'Re-computing from the package alone…'));
  const v = await post('/verify/' + encodeURIComponent(id));
  const checks = v.replay.checks.map(c => h('li', {}, badge(c.ok ? 'pass' : 'FAIL', c.ok ? 'ok' : 'bad'), ' ', c.name, c.detail ? h('span', {class: 'muted small'}, ' · ' + c.detail) : ''));
  const abl = v.ablation.rows.map(r => ({cells: [r.removed, prob(r.p_without, 2), r.flips_action ? badge('flips to ' + r.action_without, 'bad') : 'no change']}));
  const om = v.omissions.rows.map(r => ({cells: [r.source_id, r.state.replaceAll('_', ' '), r.could_flip == null ? 'n/a' : (r.could_flip ? badge('could change the decision', 'warn') : 'no')]}));
  out.replaceChildren(h('h3', {style: 'margin-top:12px'}, 'Independent verification: ', badge(v.ok ? 'VERIFIED' : 'NOT VERIFIED', v.ok ? 'ok' : 'bad')),
    h('ul', {class: 'small'}, checks),
    h('h3', {style: 'margin-top:8px'}, 'Anchored to the audit chain: ', anchorBadge(v.anchors)),
    h('ul', {class: 'small'}, ((v.anchors && v.anchors.checks) || []).map(c => h('li', {}, badge(c.ok ? 'pass' : 'FAIL', c.ok ? 'ok' : 'bad'), ' ', c.name, c.detail ? h('span', {class: 'muted small'}, ' · ' + c.detail) : ''))),
    h('p', {class: 'muted small'}, 'Not recomputed by the verifier: ' + (v.not_verified || []).join('; ') + '.'),
    h('h3', {}, 'What if each used item were removed?'), abl.length ? table(['removed', 'P without', 'effect'], abl) : h('p', {class: 'muted small'}, 'No evidence was used.'),
    h('h3', {style: 'margin-top:8px'}, 'Could unused evidence have mattered?'), om.length ? table(['source', 'state', 'could flip?'], om) : '');
}
