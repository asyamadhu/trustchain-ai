import {api} from '../api.js';
import {h, badge, pct, num, table, prob} from '../dom.js';
import {chart} from '../charts.js';

export async function render(root) {
  const l = await api('/ledger');
  const c = l.counts, cal = l.calibration;
  const rel = l.reliability || {bands: []};
  const bandRows = rel.bands.map(b => ({cells: [`${prob(b.lo, 0)} to ${prob(b.hi, 0)}`, b.n, b.mean_p == null ? 'n/a' : prob(b.mean_p, 2), b.observed == null ? 'n/a' : prob(b.observed, 2)]}));
  const cv = h('canvas');
  const act = Object.entries(l.by_action).map(([a, v]) => ({cells: [a, v.decided, v.observable, v.matured, pct(v.decided ? v.observable / v.decided : 0, 0)]}));
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'What do we actually know?'),
      h('p', {}, badge(c.matured + ' matured', 'ok'), ' ', badge(c.pending + ' pending', 'warn'), ' ', badge(c.unobservable + ' unobservable', 'n')),
      h('p', {class: 'muted small'}, l.note),
      h('dl', {class: 'kv small'}, h('dt', {}, 'Label coverage'), h('dd', {}, pct(l.label_coverage, 1)),
        h('dt', {}, 'Calibration (ECE)'), h('dd', {}, cal.ece == null ? 'n/a' : `${num(cal.ece, 4)} over ${cal.n} cases`),
        h('dt', {}, 'Brier score'), h('dd', {}, cal.brier == null ? 'n/a' : num(cal.brier, 4)))),
    h('div', {class: 'card'}, h('h3', {}, 'Why blocked cases are the problem'),
      h('p', {class: 'small'}, 'When money is held, we never learn if the case was really fraud, unless we audit it. Audits are random, and each audited case is weighted by 1 ÷ its chance of being audited, so learning is not biased toward cases we allowed.'),
      table(['action', 'decided', 'label observable', 'matured', 'observable'], act)),
    h('div', {class: 'card'}, h('h3', {}, 'Reliability by risk band'),
      h('p', {class: 'muted small'}, 'Predicted vs observed fraud rate in each band (labels weighted as above). Brier skill vs prior alone: ' + (rel.brier_skill_vs_prior == null ? 'n/a' : num(rel.brier_skill_vs_prior, 3)) + ' (positive = the evidence beat the scorer alone).'),
      table(['band', 'cases', 'mean predicted', 'observed'], bandRows))));
}
