// What a visitor holds and what it is worth, worked out in the browser from the orders and the closes:
// the same as futu_algo.race.account, and the rules of parse() in futu_algo.race.player (a test plays the
// same seasons in both). `closes` is closes.json, made by futu_algo.race.web. Dates are 'YYYY-MM-DD' strings.

import { round2, usFees } from '../usfees.js';

export const MOST_ORDERS = 10;
// More than anybody can pay for.
const MOST_SHARES = 1e6;
// No purchase may take one stock past this share of the account. The index and bond funds are free of it.
export const MOST_IN_ONE = 0.25;
export const FUNDS = ['VOO', 'QQQ', 'IWM', 'TLT', 'BIL', 'GLD'];
// A stock without a close for this many sessions in a row has left the market.
const GONE = 5;

const salesFirst = (orders) => [...orders.filter((o) => o.side === 'sell'), ...orders.filter((o) => o.side !== 'sell')];

/** What everybody is handed on the first day. */
export const begin = (season) => ({ cash: season.cash, shares: { ...season.shares }, fills: [], values: [] });

/** Cash and shares at `price(symbol)`, added up with what rounding loses on the way, like Python's math.fsum. */
export function worth(account, price) {
  let sum = 0;
  let lost = 0;
  for (const [s, n] of Object.entries(account.shares)) {
    const value = n * (price(s) ?? 0);
    const next = sum + value;
    lost += sum >= value ? sum - next + value : value - next + sum;
    sum = next;
  }
  return account.cash + (sum + lost);
}

/** What one share of the session before became by session `i`: how many shares, and the money paid on them after tax. */
function turned(closes, symbol, i) {
  const [, shares, money] = closes.turned[symbol]?.find(([at]) => at === i) ?? [i, 1, 0];
  return { shares, money };
}

function priceAt(closes, symbol, i) {
  const row = closes.closes[symbol] ?? [];
  let last = i;
  while (last >= 0 && !row[last]) last -= 1;
  if (last < 0) return null;
  const since = (closes.turned[symbol] ?? []).filter(([at]) => at > last && at <= i);
  return row[last] / since.reduce((a, [, shares]) => a * shares, 1);
}

/** The close of `day`, or the last one before it, in today's shares, for a stock that did not trade. */
export const price = (closes, symbol, day) => priceAt(closes, symbol, closes.sessions.findLastIndex((d) => d <= day));

const gone = (closes, symbol, i) => i + 1 >= GONE && !closes.closes[symbol]?.slice(i + 1 - GONE, i + 1).some(Boolean);

/** The most whole shares the cash pays for, with the fee. */
export function affordable(cash, price, day) {
  let n = Math.max(0, Math.trunc(cash / price));
  while (n && n * price + usFees(1, n, n * price, day).total > cash) n -= 1;
  return n;
}

/** Fill the orders of one session at `price(symbol)`: sales, then purchases in the order given as far as the cash goes. */
export function settle(account, orders, day, price) {
  for (const { side, symbol, shares } of salesFirst(orders)) {
    const have = account.shares[symbol] ?? 0;
    const close = price(symbol);
    const n = close ? Math.min(shares, side === 'sell' ? have : affordable(account.cash, close, day)) : 0;
    if (n <= 0) continue;
    // Not always the close: the last digit can differ, and does in Python.
    const paid = (n * close) / n;
    const sign = side === 'buy' ? 1 : -1;
    const fee = round2(usFees(sign, n, n * paid, day).total);
    account.cash -= sign * n * paid + fee;
    account.shares[symbol] = have + sign * n;
    if (!account.shares[symbol]) delete account.shares[symbol];
    account.fills.push({ day, side, symbol, shares: n, price: paid, fee });
  }
}

/** A season so far. `orders` has a list of {side, symbol, shares} by session. */
export function run(season, orders, closes) {
  const account = begin(season);
  for (const [i, day] of closes.sessions.entries()) {
    if (day > season.end) break;
    const now = (s) => priceAt(closes, s, i);
    for (const [s, n] of Object.entries(account.shares)) {
      const one = turned(closes, s, i);
      account.cash += n * one.money;
      if (one.shares !== 1) {
        const whole = Math.floor(n * one.shares + 1e-9);
        // A broker sells the fraction a split leaves.
        account.cash += (n * one.shares - whole) * (now(s) ?? 0);
        account.shares[s] = whole;
      }
      if (gone(closes, s, i)) {
        // Bought by another company, or renamed: its owner has the money.
        account.cash += account.shares[s] * (now(s) ?? 0);
        delete account.shares[s];
      }
    }
    if (day > season.start && orders[day]) {
      // The orders were given in the shares of the close before.
      const today = orders[day].map((o) => ({ ...o, shares: Math.floor(o.shares * turned(closes, o.symbol, i).shares + 1e-9) }));
      settle(account, today, day, (s) => closes.closes[s]?.[i]);
    }
    account.values.push([day, worth(account, now)]);
  }
  return account;
}

/** What the account holds once the orders that wait have filled, at the last closes. */
export function after(account, orders, closes) {
  const then = begin(account);
  const last = closes.sessions.length - 1;
  for (const day of Object.keys(orders).filter((d) => d > closes.sessions[last]).sort()) {
    settle(then, orders[day], day, (s) => priceAt(closes, s, last));
  }
  return then;
}

function whole(x) {
  const n = Math.trunc(x) || 0;
  return Number.isFinite(n) ? Math.min(n, MOST_SHARES) : 0;
}

/**
 * The orders that keep to the rules, at the prices of the material: {orders, refused}, each refused one with the
 * rule it broke. `stocks` are the rows of material.json.
 */
export function check(orders, stocks, account) {
  const prices = new Map(stocks.map((r) => [r[0], r[3]]));
  const most = MOST_IN_ONE * worth(account, (s) => prices.get(s));
  const held = { ...account.shares };
  const kept = [];
  const refused = [];
  const given = orders.map((o) => ({
    side: String(o.side ?? 'none').toLowerCase(), symbol: String(o.symbol ?? 'none').toUpperCase().trim(), shares: whole(o.shares),
  }));
  for (const { side, symbol, shares } of salesFirst(given)) {
    const have = held[symbol] ?? 0;
    const broken = [
      ['side', side !== 'buy' && side !== 'sell'],
      ['symbol', !prices.has(symbol)],
      ['shares', shares <= 0],
      ['held', side === 'sell' && !have],
      ['twice', kept.some((o) => o.symbol === symbol)],
      ['many', kept.length === MOST_ORDERS],
      ['quarter', side === 'buy' && !FUNDS.includes(symbol) && (have + shares) * prices.get(symbol) > most],
    ].find(([, is]) => is);
    if (broken) {
      refused.push({ side: side.slice(0, 8), symbol: symbol.slice(0, 12), shares, rule: broken[0] });
      continue;
    }
    const n = side === 'sell' ? Math.min(shares, have) : shares;
    held[symbol] = have + (side === 'buy' ? n : -n);
    kept.push({ side, symbol, shares: n });
  }
  return { orders: kept, refused };
}
