// Did a year of trading beat doing nothing? Every trade is priced again at the end of the year: what
// the shares became, less what they changed hands for, less the fee. The scores add up to the account
// as it is minus the same account without any of the trades.

import { broker, FUTU, isFund, isWarrant, statutory } from '../hkfees.js';
import { usFees } from '../usfees.js';
import { struck } from './readers.js';
import { dayNumber } from './table.js';
import { ReadError } from './xlsx.js';

// What a holder abroad loses of a dividend before it arrives.
const WITHHOLDING = { US: 0.3, HK: 0 };
const INDEXES = ['VOO', '02800.HK'];
// A price this far outside the closes around its day is not that stock's price that day; this much further, it cannot be meant.
const OFF = 1.5;
const FAR = 5;
const NEAR_DAYS = 4;

const sum = (list, f) => list.reduce((a, x) => a + f(x), 0);
const daysBetween = (a, b) => dayNumber(b) - dayNumber(a);
const addDays = (day, n) => new Date((dayNumber(day) + n) * 864e5).toISOString().slice(0, 10);

/** The years a ledger has trades in, oldest first; a statement without any still has its own. */
export function years(ledger) {
  const seen = new Set(ledger.trades.map((t) => Number(t.day.slice(0, 4))));
  if (!seen.size && ledger.end) seen.add(Number(ledger.end.slice(0, 4)));
  return [...seen].sort((a, b) => a - b);
}

/**
 * The year to open a file on: its latest, or in January and February the one just finished, when the
 * file has both. `have` are the years with prices.
 */
export function opening(ledger, have) {
  const priced = years(ledger).filter((y) => have.includes(y));
  const last = priced.at(-1);
  const early = !ledger.trades.some((t) => t.day >= `${last}-03`);
  return early && priced.includes(last - 1) ? last - 1 : last;
}

/** The share of US dividends withheld: the statement's own when it shows both, else the usual rate. */
function withheld(ledger) {
  const us = ledger.flows.filter((f) => f.ccy === 'USD' && !f.key?.endsWith('.HK'));
  const paid = sum(us.filter((f) => f.kind === 'dividend'), (f) => f.amount);
  const tax = us.filter((f) => f.kind === 'tax');
  if (!(paid > 0) || !tax.length) return WITHHOLDING;
  return { ...WITHHOLDING, US: Math.min(Math.max(-sum(tax, (f) => f.amount) / paid, 0), WITHHOLDING.US) };
}

/**
 * Each trade's fee in its own currency, and for HK stock who got it: {fee, hk, guessed}. A file
 * without fees gets Futu's plan; its minimums and platform fee are per order, so they are spread
 * over the order's fills.
 */
function charges(trades, toHkd) {
  const orders = new Map();
  trades.forEach((t, i) => {
    const id = t.order ?? `#${i}`;
    const o = orders.get(id) ?? { qty: 0, value: 0 };
    orders.set(id, { qty: o.qty + t.qty, value: o.value + t.value });
  });
  return trades.map((t, i) => {
    const o = orders.get(t.order ?? `#${i}`);
    const share = t.value / o.value || 0;
    const guessed = t.fee == null;
    if (t.market !== 'HK' || t.option) {
      const priced = guessed && t.market === 'US' && !t.option;
      return { fee: priced ? usFees(t.side, o.qty, o.value, t.day).total * share : t.fee ?? 0, hk: null, guessed };
    }
    if (t.items) return { fee: t.fee, hk: t.items, guessed };
    // The schedules are in Hong Kong dollars, whatever the counter trades in.
    const x = toHkd(t);
    const law = statutory(t.value * x, t.day, { fund: isFund(t.code), warrant: isWarrant(t.code) });
    const [stamp, exchange] = [law.stamp / x, (law.exchange + law.levies + law.settlement) / x];
    const plan = broker(o.value * x, FUTU);
    const fee = t.fee ?? stamp + exchange + ((plan.commission + plan.platform) / x) * share;
    return { fee, hk: { stamp, exchange, broker: Math.max(fee - stamp - exchange, 0) }, guessed };
  });
}

/** What the table knows of one security, counted in the shares it has at the end of the year. */
class Asset {
  constructor(table, known, keep) {
    this.table = table;
    this.splits = known ? table.splits(known) : [];
    this.last = known ? table.last(known) : NaN;
    this.closes = known ? table.closes(known).map((c, g) => c / this.after(table.grid[g])) : null;
    const paid = (list, share) => list.map(([day, a]) => [day, (a / this.after(day)) * share]);
    this.dividends = known ? [...paid(table.dividends(known), keep), ...paid(table.spins(known), 1)] : [];
  }

  /** Shares at the end of the year for one share held on `day`; on a split's own day it has happened. */
  after(day) {
    return this.splits.reduce((a, [d, r]) => (d > day ? a * r : a), 1);
  }

  /** Dividends of a share held from the close of `from` to the close of `to`. */
  income(from, to) {
    return this.dividends.reduce((a, [d, x]) => (d > from && d <= to ? a + x : a), 0);
  }

  /**
   * How a trade's price sits among the closes around its day: shares at the end of the year for one of
   * its shares, and whether the price is off or far off. A trade dated a day late or early can fall on
   * the wrong side of a split, so the side its price fits is the one that counts.
   */
  judge(price, day) {
    const g = this.table.nearest(day, (i) => this.closes[i] > 0);
    const some = [g - 1, g, g + 1].map((i) => this.closes[i]).filter((c) => c > 0);
    const close = this.closes[g];
    if (!(price > 0) || !(close > 0)) return { factor: this.after(day), off: false, far: false, near: close };
    let factor = this.after(day);
    const apart = (f) => Math.abs(Math.log(price / f / close));
    for (const other of [this.after(addDays(day, -1)), this.after(addDays(day, 1))]) if (apart(other) < apart(factor) - 1e-9) factor = other;
    const own = price / factor;
    const beyond = (by) => own > by * Math.max(...some) || own < Math.min(...some) / by;
    return { factor, off: beyond(OFF), far: beyond(FAR), near: close * factor };
  }

  /** The close nearest to a day, in the shares of the end of the year; NaN without one. */
  around(day) {
    if (!this.closes) return NaN;
    return this.closes[this.table.nearest(day, (g) => this.closes[g] > 0)] ?? NaN;
  }
}

/** A stock's code without its market, so 700, 00700 and 00700.HK are one. */
const rootOf = (code) => code.replace(/\.HK$/, '').replace(/^0+(?=\d)/, '');

/** Whether the file says an option ran out rather than being exercised or assigned. */
const lapsed = ({ note = '' }) => /(?:^|;)\s*Ep\s*(?:;|$)|\bopt\s*exp|到期/i.test(note)
  && !/(?:^|;)\s*(?:A|Ex)\s*(?:;|$)|\bopt\s*(?:ass|exe)|行[权權]|指派/i.test(note);

const lettered = (x) => x.market === 'HK' && !/^\d+$/.test(x.option.root);

/**
 * How many contracts one held on `day` had become when it ran out: a stock that splits ten for one turns a
 * call at 1,000 into ten at 100. Other ratios change what a contract delivers, not how many there are.
 */
function ratio({ market, option }, day, table) {
  if (!option || market !== 'US' || !table.has(option.root) || day >= option.expiry) return 1;
  const to = option.expiry < table.end ? option.expiry : table.end;
  const n = table.splits(option.root).reduce((a, [d, r]) => (d > day && d <= to ? a * r : a), 1);
  return n > 1 && Math.abs(n - Math.round(n)) < 1e-9 ? Math.round(n) : 1;
}

/**
 * Every option in the contracts it had become by the end, so that both legs of a trade across a split are
 * one contract, as both sides of a stock's are one stock.
 */
function afterSplits(ledger, table) {
  let any = false;
  const at = (option, n) => Math.round((option.strike / n) * 100) / 100;
  const turn = (x, day) => {
    const n = ratio(x, day, table);
    if (n === 1) return x;
    const { root, strike, right } = x.option;
    const closes = table.closes(root);
    const g = table.nearest(day, (i) => closes[i] > 0);
    if (closes[g] > 0) {
      const own = table.splits(root).reduce((a, [d, r]) => (d > day && d <= table.grid[g] ? a * r : d <= day && d > table.grid[g] ? a / r : a), 1);
      const spot = closes[g] * own;
      // A file written after the split may have restated it already: no such strike was near the price
      // of the day, and no such call was so cheap.
      const nearer = Math.abs(Math.log((strike * n) / spot)) < Math.abs(Math.log(strike / spot));
      if (nearer && strike < spot / 3 && (right === 'P' || x.price < (spot - strike) / 2)) return x;
    }
    any = true;
    return { ...struck(x, at(x.option, n)), qty: x.qty * n, price: x.price / n };
  };
  const trades = ledger.trades.map((t) => turn(t, t.day));
  const positions = ledger.opening?.positions.map((p) => turn(p, table.start));
  if (!any) return ledger;
  const known = new Map([...ledger.trades, ...(ledger.opening?.positions ?? [])].map((x) => [x.key, x]));
  const moves = ledger.moves.map((m) => {
    const x = known.get(m.key);
    const n = x ? ratio(x, m.day, table) : 1;
    return n === 1 ? m : { ...m, key: struck(x, at(x.option, n)).key, qty: m.qty * n };
  });
  return { ...ledger, trades, moves, opening: ledger.opening && { ...ledger.opening, positions } };
}

export function review(ledger, table, { year = table.year } = {}) {
  if (Number(year) !== table.year) throw new ReadError('year', `${year} needs its own table, this one is ${table.year}`);
  const { grid, start: S, end: E } = table;
  const G = grid.length - 1;
  const warnings = [];
  const warn = (code, more = {}) => warnings.push({ code, ...more });

  let { base } = ledger;
  if (!(table.rate(base, G) > 0)) { warn('no_rate', { ccy: [base] }); base = 'USD'; }
  const fx = (ccy, g = G) => table.rate(base, g) / table.rate(ccy, g);
  const fxAt = (from, to, day) => { const g = table.nearest(day); return table.rate(to, g) / table.rate(from, g); };

  // A strike that could be 1,100 or 1.1 is the one nearer the price of its stock.
  const strikes = new Map();
  const settle = (t) => {
    if (!strikes.has(t.key)) {
      const { root, strike, plain } = t.option;
      const g = table.nearest(t.day);
      const spot = table.has(root) ? table.closes(root)[g] : NaN;
      const apart = (k) => Math.abs(Math.log(k / spot));
      // A US root the table lacks is an index; Hong Kong's are written in thousandths.
      strikes.set(t.key, (spot > 0 ? apart(plain) < apart(strike) : t.market === 'US') ? plain : strike);
    }
    return struck(t, strikes.get(t.key));
  };
  if (ledger.source === 'fills') ledger = { ...ledger, trades: ledger.trades.map((t) => (t.option?.plain ? settle(t) : t)) };
  ledger = afterSplits(ledger, table);

  const inside = [];
  let late = 0;
  const noRate = new Map();
  for (const t of ledger.trades) {
    if (t.day <= S) continue;
    // Next year's trades have a table of their own; only this year's can come too early for this one.
    if (t.day > E) { if (Number(t.day.slice(0, 4)) === table.year) late += 1; continue; }
    if (!(fx(t.ccy) > 0)) { noRate.set(t.ccy, (noRate.get(t.ccy) ?? 0) + 1); continue; }
    inside.push(t);
  }
  if (!inside.length && late) throw new ReadError('after', { d: E });
  if (late) warn('after_table', { n: late });
  if (noRate.size) warn('no_rate', { ccy: [...noRate.keys()].sort(), n: [...noRate.values()].reduce((a, x) => a + x, 0) });

  if (ledger.dates) warn('dates', ledger.dates);

  // ---------------------------------------------------------------- is it this stock, at that price

  const opening = new Map((ledger.opening?.positions ?? []).map((p) => [p.key, p]));
  const options = new Map([...opening.values(), ...inside].filter((x) => x.option).map((x) => [x.key, x]));
  const left = ledger.moves.filter((m) => m.kind === 'expiry' && m.day <= E);
  const ends = new Map();
  for (const m of left) if (!(ends.get(m.key) >= m.day)) ends.set(m.key, m.day);
  // The moves that turned an option into shares: one lot of them can go on several days.
  const settling = (key) => left.filter((m) => m.key === key && !lapsed(m));
  /**
   * The contracts a stock trade would settle, 0 when it is no exercise or assignment: whole ones, at the
   * strike, around the day the option ended or, with `early`, any time before.
   */
  const lots = (t, o, early = false) => {
    if (t.option) return 0;
    const { root, strike, expiry } = o.option;
    const n = ratio(o, t.day, table);
    const many = (t.qty * n) / o.mult;
    if (Math.abs(t.price - strike * n) >= 0.005 * n || many < 0.5 || Math.abs(many - Math.round(many)) > 1e-9) return 0;
    const after = daysBetween(expiry, t.day);
    // The file's own word on when it was settled leaves less to guess than the expiry does.
    const near = ends.has(o.key) ? settling(o.key).some((m) => { const d = daysBetween(m.day, t.day); return d >= -1 && d <= NEAR_DAYS; })
      : Math.abs(after) <= NEAR_DAYS;
    // Hong Kong's contracts name their stock by letters, so only the date can vouch for it.
    if (lettered(o)) return t.market === 'HK' && near ? many : 0;
    return rootOf(t.key) === rootOf(root) && (near || (early && after < 0)) ? many : 0;
  };

  const verdicts = new Map();
  const odd = new Set();
  for (const t of inside) {
    if (!t.market || t.option || !table.has(t.key)) continue;
    if (!verdicts.has(t.key)) verdicts.set(t.key, { asset: new Asset(table, t.key, 1), of: new Map() });
    const v = verdicts.get(t.key);
    // A strike is what was agreed, not what the market paid.
    const agreed = [...options.values()].some((o) => lots(t, o, true));
    v.of.set(t, agreed ? { factor: v.asset.after(t.day), off: false, far: false, agreed } : v.asset.judge(t.price, t.day));
  }
  // A ticker can pass to another company; then none of the prices fit and the table is not used for it.
  // One price alone may be a wild day's, unless it is far out. What the statement held it at is no trade.
  for (const [key, v] of verdicts) {
    const seen = [...v.of].filter(([, x]) => !x.agreed).map(([t, x]) => ({ day: t.day, ...x }));
    const p = opening.get(key);
    if (p?.price > 0 && !p.fund) { const x = v.asset.judge(p.price, S); seen.push({ ...x, day: S, far: x.off }); }
    if (seen.length && seen.every((x) => x.off) && (seen.some((x) => x.far) || new Set(seen.map((x) => x.day)).size > 1)) odd.add(key);
  }
  const verdict = (t) => (odd.has(t.key) ? undefined : verdicts.get(t.key)?.of.get(t));
  const said = (t, code) => { const x = verdict(t); warn(code, { key: t.key, day: t.day, price: t.price, near: x.near }); };
  let trades = inside.filter((t) => !verdict(t)?.far);
  for (const t of inside) if (verdict(t)?.far) said(t, 'price_left');
  for (const t of trades) if (verdict(t)?.off) said(t, 'price_odd');
  /** Shares at the end of the year for one share of a trade. */
  const grown = (t) => verdict(t)?.factor ?? 1;

  // The stock trades each option was settled by, on the side its position asks for and for no more of it than
  // there was. Well before the expiry, only a price the market did not pay gives one away.
  const delivered = new Map();
  const taken = new Set();
  for (const [key, o] of options) {
    const begun = opening.get(key)?.qty ?? 0;
    const mine = trades.filter((x) => x.key === key);
    const told = ends.has(key);
    // Closed by trades alone, there was nothing left to deliver.
    if (!told && Math.abs(begun + sum(mine, (x) => x.side * x.qty)) < 1e-9) continue;
    const most = told ? sum(settling(key), (m) => Math.abs(m.qty)) : Infinity;
    let done = 0;
    for (const t of trades) {
      const many = taken.has(t) ? 0 : lots(t, o, true);
      if (!many) continue;
      if (!lots(t, o) && !(!told && verdicts.has(t.key) && verdicts.get(t.key).asset.judge(t.price, t.day).off)) continue;
      const held = begun + sum(mine, (x) => (x.day <= t.day ? x.side * x.qty : 0));
      if (!(t.side * held * (o.option.right === 'C' ? 1 : -1) > 0) || done + many > Math.min(Math.abs(held), most) + 1e-9) continue;
      if (!delivered.has(key)) delivered.set(key, []);
      delivered.get(key).push(t);
      taken.add(t);
      done += many;
    }
  }
  // What an option held since last year turned into would have come without a single trade.
  const carried = new Set([...delivered].flatMap(([key, list]) => (opening.has(key) ? list : [])));
  if (carried.size) {
    trades = trades.filter((t) => !carried.has(t));
    warn('carried', { n: carried.size });
    if (!trades.length) throw new ReadError('only_carried', { y: table.year });
  }

  const fees = charges(trades, (t) => (t.ccy === 'HKD' ? 1 : fxAt(t.ccy, 'HKD', t.day) || 1));
  const guesses = fees.filter((f) => f.guessed).length;
  if (guesses) warn('fees_missing', { n: guesses });

  // ---------------------------------------------------------------- what each security became

  const keep = withheld(ledger);
  const closing = ledger.closing && ledger.end && Math.abs(daysBetween(ledger.end, E)) <= NEAR_DAYS
    ? new Map(ledger.closing.positions.filter((p) => p.qty).map((p) => [p.key, p])) : new Map();
  const byKey = new Map();
  trades.forEach((t, i) => {
    if (!byKey.has(t.key)) byKey.set(t.key, []);
    byKey.get(t.key).push(i);
  });

  /** Bought and sold in different amounts, so what it is worth in the end matters to the result. */
  const uneven = (key) => {
    const list = (byKey.get(key) ?? []).map((i) => trades[i]);
    return Math.abs(sum(list, (t) => t.side * t.qty * grown(t))) > 1e-9 * sum(list, (t) => t.qty * grown(t));
  };

  /** By its stock's close on the last day; NaN when the stock has no price. */
  const intrinsic = (key, { market, option }) => {
    const { root, expiry, right, strike } = option;
    const under = /^\d+$/.test(root) ? `${root.padStart(5, '0')}.HK` : market === 'HK' ? '' : root;
    if (!under || !table.has(under)) return NaN;
    const u = assetOf(under, { market: under.endsWith('.HK') ? 'HK' : 'US', option: null });
    const first = opening.has(key) ? S : trades[byKey.get(key)[0]].day;
    const splits = table.splits(under).filter(([d]) => d > first && d <= expiry).reduce((a, [, r]) => a * r, 1);
    if (Math.abs(splits - 1) > 1e-9 && ratio({ market, option }, first, table) === 1) return NaN; // an odd split changes what the contract delivers
    const spot = u.around(expiry) * u.after(expiry);
    return spot > 0 ? Math.max(right === 'C' ? spot - strike : strike - spot, 0) : NaN;
  };

  /** What the shares of an exercise or assignment were worth at the end beyond the strike. */
  const asShares = (list) => {
    let got = 0;
    for (const t of list) {
      const a = assetOf(t.key, t);
      if (!(a.mark >= 0) || (a.by === 'last' && !byKey.has(t.key))) return NaN;
      got += t.side * t.qty * (grown(t) * (a.mark + a.income(t.day, E)) - t.price);
    }
    return got;
  };
  const tradedOf = (key) => sum(byKey.get(key) ?? [], (i) => trades[i].side * trades[i].qty);

  /**
   * What one unit of an option kept to its last day was worth; NaN when that cannot be told. One bought or
   * sold this year and exercised is worth nothing: the shares it turned into are a trade of their own at the
   * strike. One held since last year would have turned into them without any trade, so it is worth what they
   * went on to be. Where the file shows no end, it is the stock's close that day.
   */
  const atExpiry = (key, x) => {
    const list = delivered.get(key) ?? [];
    if (!opening.has(key)) return list.length || ends.has(key) || !uneven(key) ? 0 : intrinsic(key, x);
    const o = options.get(key);
    const early = list.filter((t) => daysBetween(x.option.expiry, t.day) < -NEAR_DAYS);
    const gone = sum(early, (t) => lots(t, o, true) * t.side) * (x.option.right === 'C' ? 1 : -1);
    const kept = opening.get(key).qty + tradedOf(key) - gone;
    if (early.length < list.length) return asShares(list.filter((t) => !early.includes(t))) / (kept * o.mult);
    const worth = intrinsic(key, x);
    if (!ends.has(key) || (early.length && Math.abs(kept) < 1e-9)) return worth;
    // The file has it ending and no shares for it, which fits only one that was worth nothing.
    return !(worth >= 0.02 * x.option.strike) || left.some((m) => m.key === key && lapsed(m)) ? 0 : NaN;
  };

  /**
   * What an option held since last year came to without a trade: the shares it is known to have turned into,
   * but for what the year's own trades in it put there.
   */
  const keptOption = (p, worth) => {
    const list = delivered.get(p.key);
    if (!list) return p.qty * p.mult * worth;
    const many = tradedOf(p.key);
    return asShares(list) - (many ? many * p.mult * worth : 0);
  };

  const assets = new Map();
  /** The asset behind a key, with `mark` its price at E and `by` where that price came from. */
  const assetOf = (key, { market, option }) => {
    const seen = assets.get(key);
    if (seen) return seen;
    const mine = (byKey.get(key) ?? []).map((i) => trades[i]);
    const listed = market && !option && table.has(key) ? key : null;
    let a = new Asset(table, listed, 1 - (keep[market] ?? 0));
    if (listed && !verdicts.has(key) && opening.has(key) && a.judge(opening.get(key).price, S).off) odd.add(key);
    if (listed && odd.has(key)) a = new Asset(table, null, 1);
    const held = closing.get(key);
    const final = mine.at(-1);
    if (held && Number.isFinite(held.price)) [a.mark, a.by] = [held.price, 'statement'];
    else if (option && (option.expiry <= E || (ends.has(key) && !mine.some((t) => t.day > ends.get(key))))) {
      // Gone at expiry, or earlier when the last of it was assigned.
      a.until = ends.get(key) < option.expiry && !mine.some((t) => t.day > ends.get(key)) ? ends.get(key) : option.expiry;
      const worth = atExpiry(key, { market, option });
      [a.mark, a.by, a.blind] = [worth || 0, 'expired', Number.isNaN(worth)];
      if (opening.has(key)) {
        a.kept = keptOption(opening.get(key), worth);
        a.lost = Number.isNaN(a.kept);
      }
    }
    else if (a.last > 0) [a.mark, a.by] = [a.last, 'table'];
    else [a.mark, a.by] = [final ? final.price / grown(final) : NaN, 'last'];
    assets.set(key, a);
    return a;
  };

  // ---------------------------------------------------------------- the score of every trade

  const items = trades.map((t, i) => {
    const a = assetOf(t.key, t);
    const rate = fx(t.ccy);
    const qty = t.qty * grown(t);
    const got = a.mark + a.income(t.day, E);
    const gross = t.side * (qty * t.mult * got - t.value) * rate;
    const fee = fees[i].fee * rate;
    const price = t.value / (qty * t.mult);
    return { t, i, a, rate, factor: grown(t), qty, price, got, gross, fee, score: gross - fee, value: t.value * rate };
  });
  const open = [...byKey.keys()].filter(uneven);
  for (const key of byKey.keys()) if (odd.has(key)) warn('mismatch', { key });
  for (const key of open) if (assets.get(key).by === 'last' && !odd.has(key)) warn('unpriced', { key });
  // Still held at a price the market has not confirmed for a while: halted or delisted.
  for (const key of open) if (assets.get(key).by === 'table' && table.head.stale?.[key]) warn('stale', { key });
  // The other company's shares are counted at what they were worth that day, not at the end.
  for (const [key, list] of byKey) if (!odd.has(key) && verdicts.has(key) && table.spins(key).some(([day]) => day <= E && list.some((i) => trades[i].day < day))) warn('spin', { key });
  // The file does not show how these options ended.
  for (const key of open) if (assets.get(key).by === 'expired' && !opening.has(key) && assets.get(key).mark > 0) warn('expired', { key });
  for (const key of new Set([...byKey.keys(), ...opening.keys()])) {
    const o = options.get(key);
    if (o && ((open.includes(key) && assetOf(key, o).blind) || (opening.has(key) && assetOf(key, o).lost))) warn('expired_blind', { key });
  }
  const total = sum(items, (x) => x.score);
  const turnover = sum(items, (x) => x.value);
  const paid = sum(items, (x) => x.fee);

  const { trips, kept, sold } = matched(byKey, items);
  const parts = {
    trips_won: sum(trips, (x) => Math.max(x.pnl, 0)), trips_lost: sum(trips, (x) => Math.min(x.pnl, 0)), kept, sold, fees: 0 - paid,
  };

  // ---------------------------------------------------------------- the report

  const same = (name) => {
    const end = table.level(name, E);
    const got = sum(items, (x) => x.t.side * x.value * (end / table.level(name, x.t.day) - 1));
    return Number.isFinite(got) ? got : null;
  };

  const sells = items.filter((x) => x.t.side < 0 && !x.t.option && (x.a.by === 'table' || x.a.by === 'statement'))
    .map((x) => ({ i: x.i, later: x.qty * (x.got - x.price) * x.rate })).sort((a, b) => b.later - a.later);

  const holds = {};
  for (const [name, max] of [['d0', 0], ['w1', 7], ['m1', 30], ['m3', 90], ['long', Infinity]]) holds[name] = { trips: 0, won: 0, pnl: 0, max };
  for (const x of trips) {
    const h = Object.values(holds).find((b) => x.hold <= b.max);
    h.trips += 1;
    h.won += x.net > 0 ? 1 : 0;
    h.pnl += x.net;
  }
  for (const h of Object.values(holds)) delete h.max;

  const stocks = [...byKey].map(([key, list]) => {
    const own = list.map((i) => items[i]);
    return {
      key, name: own.find((x) => x.t.name)?.t.name ?? '', trades: own.length, score: sum(own, (x) => x.score), fees: sum(own, (x) => x.fee),
      turnover: sum(own, (x) => x.value), end_mark: own[0].a.mark, marked_by: own[0].a.by,
    };
  }).sort((a, b) => b.score - a.score);

  const hk = items.filter((x) => fees[x.i].hk);
  const split = (name) => sum(hk, (x) => fees[x.i].hk[name] * x.rate);
  const buys = items.filter((x) => x.t.side > 0).length;
  const account = ledger.opening && ledger.closing ? accountOf({ ledger, table, fx, assetOf, closing, byKey, trades, total, warn }) : null;
  const why = {};
  for (const x of ledger.skipped) why[x.why] = (why[x.why] ?? 0) + 1;
  if (why.forex) warn('forex');
  // Cancelled orders were never trades; the rest is something the file says and the review does not count.
  delete why.forex;
  delete why.cancelled;
  if (Object.keys(why).length) warn('skipped', { n: sum(Object.values(why), (n) => n), why });
  if (ledger.amounts) warn('amount', { n: ledger.amounts });
  if (ledger.repeats) warn('repeats', { n: ledger.repeats });

  return {
    year: table.year, start: S, end: E, complete: table.complete, source: ledger.source, base,
    counts: {
      trades: items.length, buys, sells: items.length - buys, stocks: stocks.filter((s) => !items[byKey.get(s.key)[0]].t.option).length,
      options: stocks.filter((s) => items[byKey.get(s.key)[0]].t.option).length, skipped: ledger.skipped.length,
    },
    total, turnover, per_turnover: turnover > 0 ? total / turnover : null, right: items.filter((x) => x.score > 0).length,
    parts, curve: curveOf(table, byKey, items, total),
    index: Object.fromEntries(INDEXES.map((name) => [name, same(name)])),
    after_sell: {
      n: sells.length, up: sells.filter((x) => x.later > 0).length, missed: sum(sells, (x) => Math.max(x.later, 0)),
      dodged: sum(sells, (x) => Math.max(-x.later, 0)), rows: sells,
    },
    holds, without_worst: withoutWorst(items, total), stocks,
    trades: items.map((x) => ({
      i: x.i, day: x.t.day, time: x.t.time, key: x.t.key, name: x.t.name, side: x.t.side, qty: x.t.qty, price: x.t.price, ccy: x.t.ccy,
      value: x.t.value, fee: x.fee, score: x.score,
      // Marked at a trade's own price, "since then" would only compare the file with itself.
      after: x.a.by === 'last' || !(x.price > 0) ? null : (x.got - x.price) / x.price,
    })),
    costs: {
      total: paid, turnover, rate: turnover > 0 ? paid / turnover : null,
      hk: hk.length ? { stamp: split('stamp'), exchange: split('exchange'), broker: split('broker') } : null,
    },
    account, warnings,
  };
}

/**
 * Pair the trades of each security first in, first out. A pair is a round trip whichever side came
 * first; what finds no partner is a purchase still held, or a sale of something owned before.
 */
function matched(byKey, items) {
  const trips = [];
  let kept = 0;
  let sold = 0;
  for (const list of byKey.values()) {
    const lots = [];
    let head = 0;
    for (const i of list) {
      const x = items[i];
      let left = x.qty;
      while (left > 1e-9 * x.qty && head < lots.length && lots[head].x.t.side !== x.t.side) {
        const lot = lots[head];
        const o = lot.x;
        // What rounding leaves of a lot goes with it, or it would stay open as dust.
        const q = Math.abs(lot.left - left) <= 1e-9 * Math.max(o.qty, x.qty) ? Math.max(lot.left, left) : Math.min(lot.left, left);
        const [a, b] = [q / o.qty, q / x.qty];
        const pnl = a * o.gross + b * x.gross;
        trips.push({ key: x.t.key, pnl, net: pnl - a * o.fee - b * x.fee, hold: daysBetween(o.t.day, x.t.day) });
        lot.left -= q;
        left -= q;
        if (lot.left <= 1e-9 * o.qty) head += 1;
      }
      if (left > 1e-9 * x.qty) lots.push({ x, left });
    }
    for (const { x, left } of lots.slice(head)) {
      if (x.t.side > 0) kept += x.gross * (left / x.qty); else sold += x.gross * (left / x.qty);
    }
  }
  return { trips, kept, sold };
}

/** How far ahead of the untouched account each grid day finds this one. */
function curveOf(table, byKey, items, total) {
  const { grid } = table;
  const gap = new Float64Array(grid.length);
  for (const list of byKey.values()) {
    const { a } = items[list[0]];
    let price = NaN;
    let next = 0;
    for (let g = 1; g < grid.length - 1; g += 1) {
      const day = grid[g];
      for (; next < list.length && items[list[next]].t.day <= day; next += 1) price = items[list[next]].t.price / items[list[next]].factor;
      const listed = a.closes?.[g] > 0;
      const p = listed ? a.closes[g] : a.until <= day ? a.mark : price;
      for (let j = 0; j < next; j += 1) {
        const x = items[list[j]];
        gap[g] += x.t.side * (x.qty * x.t.mult * (p + a.income(x.t.day, day)) - x.t.value) * x.rate - x.fee;
      }
    }
  }
  gap[grid.length - 1] = total;
  return grid.map((day, g) => [day, gap[g]]);
}

/** How few of the worst trades have to go for the rest to break even; null when it takes many. */
function withoutWorst(items, total) {
  if (!(total < 0)) return null;
  const worst = items.map((x) => x.score).sort((a, b) => a - b);
  let left = total;
  for (let k = 1; k <= 10 && k * 5 <= items.length; k += 1) {
    left -= worst[k - 1];
    if (left >= 0) return { k, total: left };
  }
  return null;
}

/** The whole account: what it made, what it would have made untouched, and what is neither. */
function accountOf({ ledger, table, fx, assetOf, closing, byKey, trades, total, warn }) {
  const { grid, start: S, end: E } = table;
  const { opening } = ledger;
  const empty = !opening.positions.length && Object.values(opening.cash).every((x) => !x);
  // A statement of another stretch of time has nothing to say about this year's trades as a whole.
  if (!ledger.start || !ledger.end || Math.abs(daysBetween(ledger.end, E)) > NEAR_DAYS || (!empty && Math.abs(daysBetween(S, ledger.start)) > NEAR_DAYS)) {
    warn('period', { start: ledger.start, end: ledger.end });
    return null;
  }
  const G = grid.length - 1;
  const worth = (side, g) => sum(Object.entries(side.cash), ([ccy, x]) => (x ? x * fx(ccy, g) : 0)) + sum(side.positions, (p) => p.value * fx(p.ccy, g));
  const open = worth(opening, 0);
  const close = worth(ledger.closing, G);
  if (!Number.isFinite(open + close)) {
    const seen = [opening, ledger.closing].flatMap((b) => [...Object.keys(b.cash).filter((c) => b.cash[c]), ...b.positions.map((q) => q.ccy)]);
    warn('no_rate', { ccy: [...new Set(seen)].filter((c) => !(fx(c) > 0)).sort() });
    return null;
  }

  const held = new Map([...opening.positions, ...ledger.closing.positions].map((p) => [p.key, p]));
  const lastPrice = (key) => { const i = byKey.get(key)?.at(-1); return i === undefined ? NaN : trades[i].price; };
  // What came in or went out, at its value that day, and at `later`, its value at E when left alone.
  const added = ledger.flows.filter((f) => f.kind === 'external')
    .map((f) => ({ day: f.day, amount: f.amount * fx(f.ccy, table.nearest(f.day)), later: f.amount * fx(f.ccy) }));
  for (const m of ledger.moves) {
    if (m.kind !== 'external') continue;
    const t = trades[byKey.get(m.key)?.[0]];
    const known = held.get(m.key) ?? t ?? { market: m.key.endsWith('.HK') ? 'HK' : table.has(m.key) ? 'US' : null, option: null };
    const ccy = m.ccy ?? known.ccy ?? (known.market === 'HK' ? 'HKD' : 'USD');
    const rate = fx(ccy, table.nearest(m.day));
    const a = assetOf(m.key, known);
    const near = a.around(m.day) * a.after(m.day);
    let amount = m.qty * near;
    if (!(near > 0)) {
      warn('move_unpriced', { key: m.key });
      const price = closing.get(m.key)?.price ?? lastPrice(m.key);
      amount = price >= 0 ? m.qty * price * (known.mult ?? 1) : m.value ?? 0;
    }
    const later = m.qty * a.after(m.day) * (known.mult ?? 1) * (a.mark + a.income(m.day, E));
    added.push({ day: m.day, amount: amount * rate, later: (Number.isFinite(later) ? later : amount) * fx(ccy) });
  }
  const external = sum(added, (x) => x.amount);
  if (!Number.isFinite(external)) { warn('no_rate', { ccy: [...new Set(ledger.flows.filter((f) => f.kind === 'external').map((f) => f.ccy))].filter((c) => !(fx(c) > 0)).sort() }); return null; }
  const profit = close - open - external;
  const span = daysBetween(S, E);
  const capital = open + sum(added, (x) => x.amount * Math.min(Math.max(daysBetween(x.day, E) / span, 0), 1));

  const untouched = (p) => {
    if (p.fund) return p.value;
    const a = assetOf(p.key, p);
    if (!p.option) return p.qty * a.after(S) * p.mult * ((a.mark >= 0 ? a.mark : p.price) + a.income(S, E));
    if (a.by === 'expired') return a.kept || 0;
    if (a.by === 'statement') return p.qty * p.mult * a.mark;
    return p.qty * p.mult * (lastPrice(p.key) >= 0 ? lastPrice(p.key) : p.price);
  };
  const nothing = sum(opening.positions, (p) => untouched(p) * fx(p.ccy)) + sum(Object.entries(opening.cash), ([ccy, x]) => (x ? x * fx(ccy) : 0)) - open
    + sum(added, (x) => x.later - x.amount);
  const other = profit - nothing - total;

  let pct = null;
  if (capital >= 0.01 * Math.max(open, close) && capital > 0) {
    const like = (name) => {
      const end = table.level(name, E);
      const got = open * (end / table.level(name, S) - 1) + sum(added, (x) => x.amount * (end / table.level(name, x.day) - 1));
      return Number.isFinite(got) ? got / capital : null;
    };
    pct = { you: profit / capital, nothing: nothing / capital, ...Object.fromEntries(INDEXES.map((name) => [name, like(name)])) };
    if (Math.abs(other) > 0.03 * capital) warn('other_large', { share: other / capital });
  }
  return { open, close, external, profit, nothing, other, capital, pct };
}
