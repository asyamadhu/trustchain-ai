import {api, post} from '../api.js';
import {h, badge, table} from '../dom.js';
import {go} from '../app.js';

export async function render(root) {
  const i = await api('/integrity');
  const cps = table(['covers entries up to', 'result'], i.checkpoints.map(c => ({cells: [c.seq, c.ok ? badge('matches chain', 'ok') : badge(c.detail, 'bad')]})));
  const mut = h('div', {class: 'card'}, h('h3', {}, 'Tamper test of the verifier'),
    h('p', {class: 'small muted'}, 'Takes recent genuine packages, alters them in known ways, fixes the hashes, and counts how many forgeries are caught.'));
  const mutBtn = h('button', {class: 'primary', onclick: async () => {
    mutBtn.disabled = true; mutBtn.textContent = 'Running…';
    try {
      const m = await api('/mutation'); const g = m.groups || {};
      const row = (label, x) => x && x.applied != null ? h('li', {}, `${label}: `, badge(`caught ${x.caught_by_replay + x.caught_by_anchors} of ${x.applied}`, x.survived ? 'bad' : 'ok'),
        h('span', {class: 'muted small'}, `  (${x.caught_by_replay} by recomputation, ${x.caught_by_anchors} by chain anchors${x.survived ? ', ' + x.survived + ' SURVIVED' : ''})`)) : '';
      mut.append(m.note ? h('p', {class: 'muted'}, m.note) : h('ul', {class: 'small'},
        row('Fields the verifier recomputes', g.verified), row('Display fields it does not recompute', g.display), row('A different genuine package passed off as this one', g.coordinated)));
    } catch (e) { mut.append(h('p', {class: 'muted'}, 'Failed: ' + (e.message || 'unavailable'))); }
    mutBtn.remove();
  }}, 'Run tamper sweep');
  mut.append(mutBtn);
  const pin = i.key_pinned ? h('p', {class: 'small'}, badge('key pinned', 'ok'), ' checkpoints verified against ', h('code', {}, (i.pinned_public_key || '').slice(0, 16) + '…'))
    : h('p', {class: 'small'}, badge('UNPINNED', 'warn'), ' set CHECKPOINT_PUBKEY to verify against a key published elsewhere.');
  root.replaceChildren(h('div', {class: 'grid'},
    h('div', {class: 'card'}, h('h3', {}, 'Audit chain'),
      h('p', {}, badge(i.chain_ok ? 'chain intact' : 'TAMPERING DETECTED', i.chain_ok ? 'ok' : 'bad'), ' ', i.entries + ' entries'),
      i.chain_ok ? '' : h('p', {class: 'small'}, `${i.message} (first bad entry: ${i.first_bad_seq})`),
      h('p', {class: 'small muted'}, 'Every decision, outcome, trust change and model update is hash-linked to the one before it. Editing or deleting any entry breaks every link after it.'),
      h('button', {class: 'primary', onclick: async () => { await post('/checkpoint'); go('integrity'); }}, 'Sign a new checkpoint')),
    h('div', {class: 'card'}, h('h3', {}, 'Signed checkpoints'),
      pin,
      i.checkpoints.length ? cps : h('p', {class: 'muted'}, 'None yet.'),
      h('p', {class: 'small muted'}, 'A checkpoint commits to a Merkle root of the whole chain with an ed25519 signature. Publish them outside this system and even a full rewrite of the chain is detectable.')),
    mut));
}
