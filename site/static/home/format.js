// Money, dates and names as the reader's language writes them.

import { lang, isZh } from '../js/ui.js';

const MINUS = '−';
const SIGNS = { HKD: 'HK$', USD: 'US$', CNY: '¥', SGD: 'S$', AUD: 'A$', CAD: 'C$', EUR: '€', GBP: '£', MYR: 'RM', JPY: 'JP¥' };
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const symbol = (ccy) => SIGNS[ccy] ?? `${ccy} `;

export function cash(x, ccy, { sign = true } = {}) {
  const a = Math.abs(x);
  const body = a >= 100 || a < 0.005 ? Math.round(a).toLocaleString('en-US') : a.toFixed(2);
  const mark = !sign || body === '0' ? '' : x < 0 ? MINUS : '+';
  return `${mark}${symbol(ccy)}${body}`;
}

/** An axis figure: 100k, 20 万, never a currency sign. */
export function axis(v) {
  const mark = v < 0 ? MINUS : '+';
  const a = Math.abs(v);
  const trim = (n) => String(Number(n.toFixed(2)));
  if (isZh()) return a >= 1e4 ? `${mark}${trim(a / 1e4)} ${lang === 'zh-Hant' ? '萬' : '万'}` : `${mark}${trim(a)}`;
  return a >= 1e6 ? `${mark}${trim(a / 1e6)}m` : a >= 1e3 ? `${mark}${trim(a / 1e3)}k` : `${mark}${trim(a)}`;
}

export const month = (m) => (isZh() ? `${m + 1} 月` : MONTHS[m]);

export function date(iso) {
  const [, m, d] = iso.split('-').map(Number);
  return isZh() ? `${m} 月 ${d} 日` : `${d} ${MONTHS[m - 1]}`;
}

export function priceOf(x) {
  return x >= 1000 ? x.toLocaleString('en-US', { maximumFractionDigits: 1 }) : x >= 10 ? x.toFixed(2) : x.toFixed(3);
}

export const count = (n) => Number(n.toFixed(4)).toLocaleString('en-US', { maximumFractionDigits: 4 });

/** 00700.HK reads 0700; options and US tickers read as they are. */
export const code = (key) => (/^\d{5}\.HK$/.test(key) ? key.slice(0, 5).replace(/^0/, '') : key);
