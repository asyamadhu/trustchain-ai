import {api, post} from '../api.js';
import {h, badge, empty, pct, num, table} from '../dom.js';
import {go} from '../app.js';

export async function render(root) {
  const [d, snaps] = await Promise.all([api('/preview'), api('/snapshots')]);
  const out = h('div', {});
  const sn = table(['version', 'note', 'active', ''], snaps.map(s => ({cells: [s.version, s.note, s.active ? badge('active', 'ok') : '',
    s.active ? '' : h('button', {onclick: async () => { await post('/rollback?version=' + s.version); go('preview'); }}, 'roll back')]})));
  const diff = d.empty ? h('p', {class: 'muted'}, d.note) : h('div', {},
    h('dl', {class: 'kv small'},
      h('dt', {}, 'Cases replayed'), h('dd', {}, d.cases), h('dt', {}, 'Decisions that would change'), h('dd', {}, `${d.flips} (${pct(d.flip_rate, 1)})`),
      h('dt', {}, 'Cost change on cases with known outcome'), h('dd', {}, num(d.exact_cost_delta_on_revealed, 2) + '  (negative = cheaper)'),
      h('dt', {}, 'Population estimate (propensity-weighted)'), h('dd', {}, num(d.ips_cost_delta_population_estimate, 2)),
      h('dt', {}, 'Changes we cannot judge (label unknown)'), h('dd', {}, d.unknown_label_flips),
      h('dt', {}, 'Cases not estimable (zero audit chance)'), h('dd', {}, d.not_estimable_cases)),
    d.flip_details.length ? table(['case', 'from', 'to', 'truth'], d.flip_details.slice(0, 8).map(f => ({cells: [f.case_id, f.from, f.to, f.label == null ? 'unknown' : (f.label ? 'fraud' : 'legit')]}))) : '');
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'Decision diff: what would the new parameters change?'),
      h('p', {class: 'muted small'}, 'Before any update is applied, replay recent cases under the candidate and see exactly which decisions flip. Unknown outcomes are reported separately, never guessed.'), diff,
      h('div', {style: 'margin-top:10px'}, h('button', {class: 'primary', onclick: async () => {
        out.replaceChildren(h('p', {class: 'muted'}, 'Running the update gate…'));
        const r = await post('/learn');
        out.replaceChildren(badge(r.accepted ? 'accepted' : 'rejected', r.accepted ? 'ok' : 'bad'), ' ', (r.reasons || []).join('; ') || 'Candidate beat the current parameters on held-out cases.',
          h('p', {class: 'small muted'}, `held-out log-loss ${num(r.metrics.logloss_current, 4)} → ${num(r.metrics.logloss_candidate, 4)}; cost ${num(r.metrics.cost_current, 3)} → ${num(r.metrics.cost_candidate, 3)}`));
      }}, 'Try an update through the gate'), out)),
    h('div', {class: 'card'}, h('h3', {}, 'Parameter snapshots'), sn)));
}
