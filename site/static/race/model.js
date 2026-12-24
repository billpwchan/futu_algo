// A sentence and a model decide for the visitor: the question every public model gets, sent from this page to
// OpenRouter on the visitor's own account. There is no server of ours in between.

import { worth } from './account.js';

const AUTH = 'https://openrouter.ai/auth';
const API = 'https://openrouter.ai/api/v1';
const KEY = 'futu-algo.openrouter';
const WAITING = 'futu-algo.race.asking';

/** Name, what one question costs in US$ (about 16,000 tokens in and 2,500 out, December 2026), and what to ask for. */
export const MODELS = [
  ['GLM 5.3', 0, ['z-ai/glm-5.3:free', 'google/gemma-4-31b-it:free', 'openrouter/free']],
  ['DeepSeek V4 Pro', 0.02, ['deepseek/deepseek-v4-pro']],
  ['Kimi K3.1 Pro', 0.02, ['moonshotai/kimi-k3.1-pro']],
  ['Qwen4 Max', 0.03, ['qwen/qwen4-max']],
  ['Gemini Helium', 0.04, ['google/gemini-helium']],
  ['Grok 4.7', 0.05, ['x-ai/grok-4.7']],
  ['GPT-6.2 Sol', 0.06, ['openai/gpt-6.2-sol']],
  ['Claude Opus 5.6', 0.11, ['anthropic/claude-opus-5.6']],
];

/** A model's own name for the one OpenRouter says answered. */
export const nameOf = (id) => MODELS.find(([, , ids]) => ids.includes(id))?.[0] ?? String(id).split('/').at(-1).replace(/:free$/, '');

export class ModelError extends Error {
  constructor(code, detail = '') { super(detail || code); this.code = code; this.detail = detail; }
}

const store = {
  get key() { try { return localStorage.getItem(KEY); } catch { return null; } },
  set key(v) { try { if (v) localStorage.setItem(KEY, v); else localStorage.removeItem(KEY); } catch { /* asked again next time */ } },
};
export const signedIn = () => Boolean(store.key);
export const signOut = () => { store.key = null; };

const base64 = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

/** Off to OpenRouter and back to this page. `asking` is kept for the way back. */
export async function signIn(asking) {
  const verifier = base64(crypto.getRandomValues(new Uint8Array(48)));
  const state = base64(crypto.getRandomValues(new Uint8Array(12)));
  const challenge = base64(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier)));
  sessionStorage.setItem(WAITING, JSON.stringify({ verifier, state, asking }));
  // The visitor can change the limit and the year on OpenRouter's page.
  location.assign(`${AUTH}?${new URLSearchParams({ callback_url: location.origin + location.pathname, state, code_challenge: challenge, code_challenge_method: 'S256',
    key_label: 'Do Nothing race', limit: '2', expiration: '1-year' })}`);
}

/** Back from OpenRouter: takes the key, clears the address, and gives what was being asked. Null when that is not where we come from. */
export async function comeBack() {
  const here = new URLSearchParams(location.search);
  const code = here.get('code');
  if (!code) return null;
  const was = JSON.parse(sessionStorage.getItem(WAITING) ?? 'null');
  sessionStorage.removeItem(WAITING);
  history.replaceState(null, '', location.pathname);
  // A code nobody here asked for is not used.
  if (!was || here.get('state') !== was.state) return null;
  const r = await fetch(`${API}/auth/keys`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code, code_verifier: was.verifier, code_challenge_method: 'S256' }) });
  const d = await r.json().catch(() => ({}));
  if (!d.key) throw new ModelError('signin');
  store.key = d.key;
  return was.asking;
}

const pct = (x) => `${(x * 100).toFixed(1)}%`;
const money = (x, digits = 0) => x.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** The question of futu_algo.race.material.prompt for this account. `question` has what is the same for everybody. */
export function ask({ question, words, account, row }) {
  const price = (s) => row.get(s)?.[3] ?? 0;
  const whole = worth(account, price);
  const held = Object.entries(account.shares).sort((a, b) => b[1] * price(b[0]) - a[1] * price(a[0]));
  return [question.rules, '', question.session, '', question.market,
    `YOUR ACCOUNT, US$${money(whole)}`, 'symbol | name | shares | close | value US$ | share of account',
    ...held.map(([s, n]) => `${s} | ${row.get(s)?.[1] ?? s} | ${n} | ${price(s).toFixed(2)} | ${money(n * price(s))} | ${pct((n * price(s)) / whole)}`),
    `cash | | | | ${money(account.cash, 2)} | ${pct(account.cash / whole)}`, '',
    ...(account.fills.length ? ['YOUR LAST TRADES', ...account.fills.slice(-20).map((f) => `${f.day} ${f.side} ${f.shares} ${f.symbol} at ${f.price.toFixed(2)}`), ''] : []),
    question.line, '', ...(words ? [question.words, words, ''] : []), question.end].join('\n');
}

/** The last JSON object in the text that has orders. */
export function answerIn(text) {
  for (let at = text.lastIndexOf('{'); at >= 0; at = at ? text.lastIndexOf('{', at - 1) : -1) {
    for (let end = text.lastIndexOf('}'); end > at; end = text.lastIndexOf('}', end - 1)) {
      try {
        const d = JSON.parse(text.slice(at, end + 1));
        if (Array.isArray(d.orders)) return { ...d, orders: d.orders.filter((o) => o && typeof o === 'object') };
        break;
      } catch { /* a longer or an earlier one */ }
    }
  }
  throw new ModelError('unreadable');
}

export async function decide({ models, content, signal }) {
  let r;
  try {
    r = await fetch(`${API}/chat/completions`, { method: 'POST', signal,
      headers: { Authorization: `Bearer ${store.key}`, 'Content-Type': 'application/json', 'HTTP-Referer': 'https://billpwchan.github.io/futu_algo/race/', 'X-Title': 'Do Nothing race' },
      body: JSON.stringify({ ...(models.length > 1 ? { models } : { model: models[0] }), messages: [{ role: 'user', content }] }) });
  } catch (err) {
    if (signal?.aborted) throw err;
    throw new ModelError('network');
  }
  const d = await r.json().catch(() => ({}));
  const error = d.error ?? d.choices?.[0]?.error;
  if (!r.ok || error) {
    const code = r.ok ? error.code : r.status;
    if (code === 401) { store.key = null; throw new ModelError('signin'); }
    throw new ModelError({ 402: 'money', 404: 'privacy', 429: 'busy' }[code] ?? 'failed', String(error?.message ?? code).slice(0, 200));
  }
  return { answer: answerIn(d.choices?.[0]?.message?.content ?? ''), model: nameOf(d.model ?? models[0]) };
}
