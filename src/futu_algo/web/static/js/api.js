// Every state-changing request carries X-Futu-Algo: 1 (the server's CSRF guard). When the
// console is served with a token, it rides as a Bearer header from this tab's session.

export class ApiError extends Error {
  constructor(status, detail, body) {
    super(detail || `HTTP ${status}`);
    this.status = status;
    this.body = body;
  }
}

let token = sessionStorage.getItem('futu-algo.token');

export function setToken(value) {
  token = value || null;
  if (token) sessionStorage.setItem('futu-algo.token', token);
  else sessionStorage.removeItem('futu-algo.token');
}

function headers(method) {
  const out = { Accept: 'application/json' };
  if (method !== 'GET') {
    out['X-Futu-Algo'] = '1';
    out['Content-Type'] = 'application/json';
  }
  if (token) out.Authorization = `Bearer ${token}`;
  return out;
}

export async function api(path, { method = 'GET', body, signal } = {}) {
  const res = await fetch(path, {
    method, signal, headers: headers(method), body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data = text;
  try { data = text ? JSON.parse(text) : null; } catch { /* plain text */ }
  if (!res.ok) {
    const detail = data && typeof data === 'object' ? data.detail : data;
    throw new ApiError(res.status, typeof detail === 'string' ? detail : `HTTP ${res.status}`, data);
  }
  return data;
}

export async function download(path, fallbackName) {
  const res = await fetch(path, { headers: headers('GET') });
  if (!res.ok) throw new ApiError(res.status, await res.text());
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = /filename\*=UTF-8''([^;]+)/.exec(disposition);
  const name = match ? decodeURIComponent(match[1]) : fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
