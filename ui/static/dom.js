// Tiny DOM helper. Text is always inserted with textContent, never as HTML.
export function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
}
export const badge = (text, kind = 'n') => h('span', {class: 'badge b-' + kind}, text);
export const empty = (msg) => h('div', {class: 'card'}, h('p', {class: 'muted'}, msg));
export const pct = (x, d = 1) => (x == null || Number.isNaN(x)) ? 'n/a' : (100 * x).toFixed(d) + '%';
// Probabilities: never print a tiny non-zero value as 0.00%.
export const prob = (x, d = 2) => (x == null || Number.isNaN(x)) ? 'n/a' : (x > 0 && x < 0.0001 ? '<0.01%' : pct(x, d));
export const num = (x, d = 3) => (x == null || Number.isNaN(x)) ? 'n/a' : Number(x).toFixed(d);
export const ACTION_KIND = {ALLOW: 'ok', STEP_UP: 'warn', HOLD: 'bad', ESCALATE: 'bad'};
export const STATE_KIND = {used: 'ok', fetched_unused: 'n', fetched_rejected: 'bad', available_not_fetched: 'warn', not_available: 'n'};
export const TRUST_KIND = {trusted: 'ok', quarantined: 'bad', retesting: 'warn'};
export function table(head, rows, onClick) {
  return h('table', {}, h('thead', {}, h('tr', {}, head.map(x => h('th', {}, x)))),
    h('tbody', {}, rows.map(r => { const tr = h('tr', {class: onClick ? 'click' : ''}, r.cells.map(c => h('td', {}, c))); if (onClick) tr.addEventListener('click', () => onClick(r)); return tr; })));
}
