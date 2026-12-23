// What a stock did in the last thirteen weeks, and what stocks that had moved like it did in the
// next. The same sums as src/futu_algo/nothing, held to it by tests/test_nothing.py.

import { dayNumber } from '../review/table.js';

export const WEEKS = 13;

/** AAPL, BRK.B, 00700.HK out of what somebody types; null when it is no code. */
export function keyOf(text) {
  const x = text.trim().toUpperCase().replace(/^(?:HK|US)\./, '');
  const hk = /^(\d{1,5})(?:\.HK)?$/.exec(x);
  if (hk) return `${hk[1].padStart(5, '0')}.HK`;
  const us = /^([A-Z]{1,5})(?:[ .-]([A-Z]))?$/.exec(x);
  return us ? us[1] + (us[2] ? `.${us[2]}` : '') : null;
}

const scale = (tb, key, day) => tb.splits(key).reduce((a, [d, r]) => (d > day && d <= tb.end ? a * r : a), 1);

/** The total return of the last thirteen weeks over one or two years' tables, before tax; null without prices,
 *  or when it has not traded lately. */
export function moved(tables, key) {
  const since = dayNumber(tables.at(-1).end) - WEEKS * 7;
  const at = tables.findIndex((x) => x.days[0] <= since && since <= x.days.at(-1));
  if (at < 0 || !tables[at].has(key) || !tables.at(-1).has(key) || tables.at(-1).head.stale?.[key]) return null;
  let j = 0;
  tables[at].days.forEach((d, i) => { if (Math.abs(d - since) < Math.abs(tables[at].days[j] - since)) j = i; });
  const then = tables[at].closes(key)[j];
  let [shares, income] = [1, 0];
  for (const [i, tb] of tables.slice(at).entries()) {
    const start = i ? tb.start : tb.grid[j];
    const held = shares * scale(tb, key, start);
    for (const [d, a] of [...tb.dividends(key), ...tb.spins(key)]) if (d > start && d <= tb.end) income += (held * a) / scale(tb, key, d);
    shares = held;
  }
  const now = tables.at(-1).last(key);
  return then > 0 && now > 0 ? (shares * now + income) / then - 1 : null;
}

/** The next thirteen weeks of the stocks that had moved like this. */
export function oddsOf(data, key, move) {
  const market = key.endsWith('.HK') ? 'HK' : 'US';
  const kind = data.funds[market].split(' ').includes(key.replace('.HK', '')) ? `${market}-fund` : market;
  const row = (data.groups[kind] ?? []).find((r) => (r.low == null || move >= r.low) && (r.high == null || move < r.high));
  return row ? { ...row, kind, market } : null;
}
