import {api} from '../api.js';
import {h, badge, empty, pct, num, table, TRUST_KIND} from '../dom.js';
import {chart} from '../charts.js';

export async function render(root) {
  const [s, tl] = await Promise.all([api('/sources'), api('/demo/timeline')]);
  const rows = s.sources.map(x => ({cells: [h('b', {}, x.id), x.lineage, badge(x.trust, TRUST_KIND[x.trust]),
    `${pct(x.se, 0)} (prior ${pct(x.prior_se, 0)}, floor ${pct(x.floor_se, 0)})`, `${pct(x.sp, 0)} (prior ${pct(x.prior_sp, 0)}, floor ${pct(x.floor_sp, 0)})`,
    x.probe.n ? pct(x.probe.p_any_below, 1) + ` over ${x.probe.n} probes` : 'no probes yet']}));
  const ev = s.breaker_events.slice(-12).reverse().map(e => ({cells: [`day ${(e.t / 86400).toFixed(2)}`, e.source_id, `${e.from} → ${e.to}`, e.p_any_below != null ? pct(e.p_any_below, 1) : (e.note || '')]}));
  const inc = (s.incidents || []).map(i => ({cells: [h('b', {}, i.source_id), `day ${(i.start / 86400).toFixed(2)}`,
    i.end == null ? badge('open', 'bad') : `day ${(i.end / 86400).toFixed(2)}`, i.transitions, i.failed_retests]}));
  const cv = h('canvas');
  root.replaceChildren(
    h('div', {class: 'card'}, h('h3', {}, 'Source trust'), h('p', {class: 'muted small'}, 'Probes with known answers measure each source continuously. A source is quarantined only when we are very sure it is below its contract; its evidence then counts as nothing until it passes a fresh re-test.'),
      table(['source', 'upstream', 'trust', 'sensitivity', 'specificity', 'P(below contract)'], rows)),
    h('div', {class: 'grid', style: 'margin-top:14px'},
      h('div', {class: 'card'}, h('h3', {}, `${(s.incidents || []).length} incident${(s.incidents || []).length === 1 ? '' : 's'} (${s.n_transitions || 0} trust transitions)`), inc.length ? table(['source', 'started', 'ended', 'transitions', 'failed retests'], inc) : '', h('h3', {style: 'margin-top:12px'}, 'Recent trust transitions'), ev.length ? table(['when', 'source', 'change', 'confidence'], ev) : h('p', {class: 'muted'}, 'None. Every source is behaving.')),
      h('div', {class: 'card'}, h('h3', {}, 'Blocked share per day'), tl.daily ? cv : h('p', {class: 'muted'}, 'Load a scenario to see the timeline.'),
        tl.faults && tl.faults.length ? h('p', {class: 'small muted'}, 'Planted faults: ' + tl.faults.map(f => `${f.type} on ${f.target} (day ${(f.start / 86400).toFixed(0)}–${(f.end / 86400).toFixed(0)})`).join('; ')) : '')));
  if (tl.daily) chart(cv, {type: 'bar', data: {labels: tl.daily.map(d => 'day ' + d.day), datasets: [
    {label: 'blocked share', data: tl.daily.map(d => d.n ? d.blocked / d.n : 0), backgroundColor: '#1f6feb99'},
    {label: 'fraud share', data: tl.daily.map(d => d.n ? d.fraud / d.n : 0), backgroundColor: '#c4281c99'}]},
    options: {responsive: true, scales: {y: {ticks: {callback: v => (v * 100).toFixed(0) + '%'}}}}});
}
