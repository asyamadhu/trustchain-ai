import {api, post} from '../api.js';
import {h, badge, table} from '../dom.js';
import {go} from '../app.js';

export async function render(root) {
  const i = await api('/integrity');
  const cps = table(['covers entries up to', 'result'], i.checkpoints.map(c => ({cells: [c.seq, c.ok ? badge('matches chain', 'ok') : badge(c.detail, 'bad')]})));
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'Audit chain'),
      h('p', {}, badge(i.chain_ok ? 'chain intact' : 'TAMPERING DETECTED', i.chain_ok ? 'ok' : 'bad'), ' ', i.entries + ' entries'),
      i.chain_ok ? '' : h('p', {class: 'small'}, `${i.message} (first bad entry: ${i.first_bad_seq})`),
      h('p', {class: 'small muted'}, 'Every decision, outcome, trust change and model update is hash-linked to the one before it. Editing or deleting any entry breaks every link after it.'),
      h('button', {class: 'primary', onclick: async () => { await post('/checkpoint'); go('integrity'); }}, 'Sign a new checkpoint')),
    h('div', {class: 'card'}, h('h3', {}, 'Signed checkpoints'),
      i.checkpoints.length ? cps : h('p', {class: 'muted'}, 'None yet.'),
      h('p', {class: 'small muted'}, 'A checkpoint commits to a Merkle root of the whole chain with an ed25519 signature. Publish them outside this system and even a full rewrite of the chain is detectable.'))));
}
