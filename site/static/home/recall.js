// A year's trades from memory: the prices somebody remembers and today's, nothing looked up. The sum is
// the review's (docs/review.md): what each trade left the account with, less what the same account would
// hold today had nobody touched it since 1 January. Dividends are not in it.

import { broker, isFund, isWarrant, statutory } from '../hkfees.js';
import { usFees } from '../usfees.js';

/** Hong Kong dollars for one US dollar, the middle of the band it is held in. */
export const PEG = 7.8;
/** Prices further apart than this are more often a split than a year. */
const SPLIT = 5;

const UNITS = { 百: 1e2, k: 1e3, 千: 1e3, w: 1e4, 万: 1e4, 萬: 1e4, m: 1e6, 百万: 1e6, 百萬: 1e6, 亿: 1e8, 億: 1e8 };

/** 50000 out of "50,000", "5万", "HK$50k" or full-width digits; null when it is no amount above zero. */
export function amountOf(text) {
  const x = String(text ?? '').normalize('NFKC').toLowerCase().replace(/[\s,，]|hk\$|us\$|[$¥]|hkd|usd|港元|港币|港幣|美元|元/g, '');
  const m = /^(\d+\.?\d*|\.\d+)(百[万萬]|[百千万萬亿億kwm])?$/.exec(x);
  const n = m ? Number(m[1]) * (UNITS[m[2]] ?? 1) : 0;
  return n > 0 && Number.isFinite(n) ? n : null;
}

function fee(x, side, qty, price, month, year) {
  const value = qty * price;
  const day = `${year}-${String(month || 12).padStart(2, '0')}-15`;
  if (x.market === 'US') return usFees(side, qty, value, day).total;
  const code = x.code ?? '';
  const law = statutory(value, day, { fund: isFund(code), warrant: isWarrant(code) });
  const plan = broker(value);
  return law.stamp + law.exchange + law.levies + law.settlement + plan.commission + plan.platform;
}

/**
 * One trade. `bought` is 'before' (this year began) or a month from 1 to 12, `sold` is 'held' or a month,
 * and a price sold at without a month counts as sold; `much` is money, or shares when `unit` says so: what
 * was bought, or for a stock held since before, what was sold.
 * Gives {missing} until it can be worked out, then {score, qty, fees, ccy, moves}. A move is a purchase or a
 * sale, with what the account would have gained by leaving that one out.
 */
export function work(x, year) {
  const before = x.bought === 'before';
  const held = x.sold === 'held';
  if (before && held) return { untouched: true, score: 0, fees: 0, ccy: null, moves: [] };
  const sold = !held && (Boolean(x.sold) || x.sell > 0);
  const missing = [];
  if (!x.bought) missing.push('bought');
  if (!before && !x.buy) missing.push('buy');
  if (!held && !sold) missing.push('sold');
  if (!held && !x.sell) missing.push('sell');
  if ((before || held) && !x.now) missing.push('now');
  if (!x.much) missing.push('much');
  if (missing.length) return { missing };

  const qty = x.unit === 'shares' ? x.much : x.much / (before ? x.sell : x.buy);
  const paid = before ? 0 : fee(x, 1, qty, x.buy, x.bought, year);
  const cut = sold ? fee(x, -1, qty, x.sell, x.sold, year) : 0;
  const from = before ? x.now : x.buy;
  const to = sold ? x.sell : x.now;
  const score = qty * (to - from) - paid - cut;
  const moves = [];
  if (!before) moves.push({ side: 1, gain: -score });
  if (sold && x.now) moves.push({ side: -1, gain: qty * (x.now - x.sell) + cut });
  const prices = [before ? null : x.buy, sold ? x.sell : null, x.now].filter(Boolean);
  return {
    score, qty, moves, fees: paid + cut, ccy: x.market === 'US' ? 'USD' : 'HKD', price: before ? x.sell : x.buy,
    split: Math.max(...prices) >= SPLIT * Math.min(...prices),
  };
}

/** The trades that can be worked out, added up; `worst` is the one move that cost most, null when none did. */
export function together(trades, year) {
  const each = trades.map((x) => work(x, year));
  const done = each.flatMap((r, i) => (r.missing ? [] : [{ ...r, i }]));
  const kinds = new Set(done.map((r) => r.ccy).filter(Boolean));
  const mixed = kinds.size > 1;
  const ccy = mixed ? 'HKD' : [...kinds][0] ?? null;
  const into = (r, v) => (mixed && r.ccy === 'USD' ? v * PEG : v);
  let worst = null;
  for (const r of done) {
    for (const m of r.moves) {
      const gain = into(r, m.gain);
      if (gain >= 0.5 && gain > (worst?.gain ?? 0)) worst = { i: r.i, side: m.side, gain };
    }
  }
  return { each, done: done.length, total: done.reduce((a, r) => a + into(r, r.score), 0), ccy, mixed, worst };
}
