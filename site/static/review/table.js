// One year of closes for every US and HK stock, as scripts/price_tables.py writes it. The file is
// used as it lies: a row is decoded only when a stock is asked for.

import { inflate, ReadError } from './xlsx.js';

const NONE = -32768;
const DAY = 864e5;

export const dayNumber = (day) => Date.UTC(+day.slice(0, 4), +day.slice(5, 7) - 1, +day.slice(8, 10)) / DAY;

/** The shortest decimal a 32-bit float stands for: 95.35, where the float itself is 95.3499985. */
function decimal(x) {
  for (let digits = 6; digits < 9; digits += 1) {
    const v = Number(x.toPrecision(digits));
    if (Math.fround(v) === x) return v;
  }
  return Number(x.toPrecision(9));
}

export async function readTable(buffer) {
  let bytes = new Uint8Array(buffer);
  // A server that marks the file as gzip has the browser unpack it on the way.
  if (bytes[0] === 0x1f && bytes[1] === 0x8b) {
    try {
      bytes = await inflate(bytes, 'gzip');
    } catch (e) {
      throw new ReadError('table', String(e?.message || e));
    }
  }
  return new Table(bytes);
}

export class Table {
  constructor(bytes) {
    const cut = bytes.indexOf(10);
    let head = null;
    try {
      head = JSON.parse(new TextDecoder().decode(bytes.subarray(0, Math.max(cut, 0))));
    } catch { /* reported below */ }
    if (head?.v !== 1) throw new ReadError('table', 'not a price table');
    this.head = head;
    this.year = head.year;
    this.built = head.built;
    this.complete = head.complete;
    this.grid = head.grid;
    this.start = head.grid[0];
    this.end = head.grid[head.grid.length - 1];
    this.days = Int32Array.from(head.grid, dayNumber);
    this.symbols = head.symbols.split(' ');
    this.rows = null;
    const n = this.symbols.length;
    const g = head.grid.length;
    const at = cut + 1;
    if (bytes.length < at + n * 8 + n * g * 2) throw new ReadError('table', 'cut short');
    // The numbers start wherever the header ends, and typed arrays want them aligned.
    const ends = bytes.slice(at, at + n * 8).buffer;
    this.firsts = new Float32Array(ends, 0, n);
    this.lasts = new Float32Array(ends, n * 4, n);
    this.low = bytes.subarray(at + n * 8, at + n * 8 + n * g);
    this.high = bytes.subarray(at + n * 8 + n * g, at + n * 8 + n * g * 2);
  }

  row(symbol) {
    if (!this.rows) {
      this.rows = new Map();
      for (let i = 0; i < this.symbols.length; i += 1) this.rows.set(this.symbols[i], i);
    }
    return this.rows.get(symbol) ?? -1;
  }

  has(symbol) { return this.row(symbol) >= 0; }

  /** The exact close at the start of the year, as traded; NaN when it was not listed yet. */
  first(symbol) { return decimal(this.firsts[this.row(symbol)] ?? NaN); }

  last(symbol) { return decimal(this.lasts[this.row(symbol)] ?? NaN); }

  /** The close on each grid day as traded, exact at both ends and within 0.03% between; NaN before the first. */
  closes(symbol) {
    const g = this.grid.length;
    const from = this.row(symbol) * g;
    const out = new Float64Array(g).fill(NaN);
    if (from < 0) return out;
    let q = NONE;
    for (let j = 0; j < g; j += 1) {
      const step = ((this.high[from + j] << 24) >> 16) | this.low[from + j];
      if (step === NONE) q = NONE;
      else q = q === NONE ? step : q + step;
      if (q !== NONE) out[j] = Math.exp(q / this.head.scale);
    }
    for (const [j, x] of [[0, this.first(symbol)], [g - 1, this.last(symbol)]]) if (x > 0) out[j] = x;
    return out;
  }

  splits(symbol) { return this.head.splits[symbol] ?? []; }

  dividends(symbol) { return this.head.dividends[symbol] ?? []; }

  /** Shares of another company handed out, at what they were worth on the day. */
  spins(symbol) { return this.head.spins?.[symbol] ?? []; }

  /** Units of a currency per US dollar on a grid day; NaN when the table does not carry it. */
  rate(ccy, g) {
    if (ccy === 'USD') return 1;
    return this.head.fx[ccy === 'CNH' ? 'CNY' : ccy]?.[g] || NaN;
  }

  /** An index's total-return level on the latest trading day up to `day`; NaN before the first. */
  level(symbol, day) {
    const x = this.head.index[symbol];
    if (!x) return NaN;
    let lo = 0;
    let hi = x.days.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (x.days[mid] <= day) lo = mid + 1; else hi = mid;
    }
    return lo ? x.level[lo - 1] : NaN;
  }

  /** The grid day nearest to `day`, the earlier of two as near; `ok` can rule days out. */
  nearest(day, ok = () => true) {
    const d = dayNumber(day);
    let best = -1;
    for (let j = 0; j < this.days.length; j += 1) {
      if (ok(j) && (best < 0 || Math.abs(this.days[j] - d) < Math.abs(this.days[best] - d))) best = j;
    }
    return best;
  }
}
