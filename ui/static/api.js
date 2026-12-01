export async function api(path, opts = {}) {
  const r = await fetch('/api' + path, opts.body ? {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(opts.body)} : opts);
  let data = null;
  try { data = await r.json(); } catch (e) { /* no body */ }
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || r.statusText);
  return data;
}
export const post = (path, body) => api(path, body ? {body} : {method: 'POST'});
