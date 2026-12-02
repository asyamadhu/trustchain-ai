const tokenKey = 'tc_admin_token';
const getToken = () => { try { return sessionStorage.getItem(tokenKey) || ''; } catch (e) { return ''; } };
const setToken = (t) => { try { sessionStorage.setItem(tokenKey, t); } catch (e) { /* storage blocked */ } };

export async function api(path, opts = {}, retried = false) {
  const headers = {'content-type': 'application/json'};
  const tok = getToken();
  if (tok) headers['x-admin-token'] = tok;
  const init = opts.body ? {method: 'POST', headers, body: JSON.stringify(opts.body)} : {...opts, headers: {...(opts.headers || {}), ...(tok ? {'x-admin-token': tok} : {})}};
  const r = await fetch('/api' + path, init);
  let data = null;
  try { data = await r.json(); } catch (e) { /* no body */ }
  if (r.status === 403 && !retried) {          // write endpoints need the server's ADMIN_TOKEN (or a local connection)
    const t = window.prompt('This action needs the admin token (ADMIN_TOKEN on the server). Cancel to skip.');
    if (t) { setToken(t); return api(path, opts, true); }
  }
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || r.statusText || ('HTTP ' + r.status));
  return data;
}
export const post = (path, body) => api(path, body ? {body} : {method: 'POST'});
