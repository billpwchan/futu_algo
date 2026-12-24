// The visitor as a player. What they decide stays in this browser, and is worked out by the rules everybody plays by.

import { FUNDS, MOST_IN_ONE, affordable, begin, check, run, settle, worth } from './account.js';

const key = (season) => `futu-algo.race.${season}`;

function kept(season) {
  try {
    const d = JSON.parse(localStorage.getItem(key(season)));
    if (d && typeof d.orders === 'object') return d;
  } catch { /* begins again */ }
  return { orders: {}, said: {} };
}

/** What is needed to sit down: `data` is standing.json, `material` and `season` the files beside it, `closes` a way to
 *  fetch closes.json, which only somebody who has played before needs. */
export async function sit({ data, material, season, closes }) {
  const store = kept(data.season);
  let undo = null;
  const session = data.next;
  const rows = [...material.stocks];
  const past = Object.keys(store.orders).filter((d) => d <= data.through).sort();
  const table = past.length ? await closes() : null;
  // Until somebody plays they hold what Do Nothing holds.
  let account = { cash: data.nothing.cash, shares: Object.fromEntries(data.nothing.holds.map(([s, , n]) => [s, n])), fills: [] };
  let ahead = null;
  if (table) {
    account = run(season, store.orders, table);
    const nothing = run(season, {}, table);
    ahead = account.values.map(([day, v], i) => (day < past[0] ? null : (100 * (v - nothing.values[i][1])) / nothing.values[0][1]));
    // The line leaves the level one where the first orders filled.
    const first = ahead.findIndex((v) => v != null);
    if (first > 0) ahead[first - 1] = 0;
    // A stock that left the index is not in the material any more, and can still be sold.
    for (const s of Object.keys(account.shares)) {
      if (!rows.some((r) => r[0] === s)) rows.push([s, s, '', worth({ cash: 0, shares: { [s]: 1 } }, (x) => last(table, x)), null, null, null, null, null]);
    }
  }
  const row = new Map(rows.map((r) => [r[0], r]));
  const price = (s) => row.get(s)?.[3] ?? 0;
  const name = (s) => row.get(s)?.[1] ?? s;
  const orders = () => store.orders[session] ?? [];
  const save = () => { try { localStorage.setItem(key(data.season), JSON.stringify(store)); } catch { /* a private window: it lasts as long as the page */ } };

  const after = (given = orders()) => {
    const a = begin(account);
    settle(a, given, session ?? data.through, price);
    return a;
  };

  const put = (given, said) => {
    undo = { orders: store.orders[session], said: store.said[session] };
    if (given.length) store.orders[session] = given; else delete store.orders[session];
    if (said) store.said[session] = said; else if (!given.length) delete store.said[session];
    save();
  };

  return {
    session, row, rows, price, name, orders,
    open: () => Boolean(session) && Date.now() < Date.parse(data.until),
    played: () => past.length > 0 || orders().length > 0,
    can: (side, symbol) => {
      const others = orders().filter((o) => o.symbol !== symbol);
      if (side === 'sell') return account.shares[symbol] ?? 0;
      const a = after(others);
      const cap = FUNDS.includes(symbol) ? Infinity : Math.floor((MOST_IN_ONE * worth(account, price)) / price(symbol)) - (a.shares[symbol] ?? 0);
      return Math.max(0, Math.min(cap, affordable(a.cash, price(symbol), session)));
    },
    cash: () => after().cash,
    /** Adds an order, or replaces the one for that stock. Gives the rule it breaks, or null. */
    add(side, symbol, shares) {
      const others = orders().filter((o) => o.symbol !== symbol);
      const got = check([...others, { side, symbol, shares }], rows, account);
      const broken = got.refused.find((r) => r.symbol === symbol) ?? got.refused[0];
      if (broken) return broken.rule;
      const why = new Map(orders().map((o) => [o.symbol, o.why]));
      put(got.orders.map((o) => (why.get(o.symbol) && o.symbol !== symbol ? { ...o, why: why.get(o.symbol) } : o)), store.said[session]);
      return null;
    },
    remove(symbol) { put(orders().filter((o) => o.symbol !== symbol), store.said[session]); },
    /** The answer of a model, in place of whatever was there. */
    take(answer, model) {
      const got = check(answer.orders, rows, account);
      const why = new Map(answer.orders.map((o) => [String(o.symbol).toUpperCase().trim(), o.why]));
      put(got.orders.map((o) => ({ ...o, why: words(why.get(o.symbol)) })), { model, note: words(answer.note), refused: got.refused });
      return got;
    },
    undo() {
      if (!undo) return;
      const { orders: was, said } = undo;
      undo = null;
      if (was) store.orders[session] = was; else delete store.orders[session];
      if (said) store.said[session] = said; else delete store.said[session];
      save();
    },
    undoable: () => Boolean(undo),
    forget() { store.orders = {}; store.said = {}; localStorage.removeItem(key(data.season)); },
    account, said: () => store.said[session],
    /** The visitor in the form the public players have in standing.json. */
    player(called) {
      const a = after();
      const filled = new Map(account.fills.map((f) => [`${f.day} ${f.side} ${f.symbol}`, f]));
      const days = Object.keys(store.orders).sort().reverse().map((day) => ({
        session: day, note: store.said[day]?.note ?? {}, refused: store.said[day]?.refused ?? [],
        orders: store.orders[day].map((o) => {
          const f = filled.get(`${day} ${o.side} ${o.symbol}`);
          return { ...o, name: name(o.symbol), why: o.why ?? {}, ...(f ? { filled: f.shares, price: f.price, at: 'close' } : {}) };
        }),
      }));
      return {
        id: 'you', name: called, ahead, trades: account.fills.length, fees: account.fills.reduce((s, f) => s + f.fee, 0), cash: a.cash,
        holds: Object.entries(a.shares).map(([s, n]) => [s, name(s), n, n * price(s)]).sort((p, q) => q[3] - p[3]), days,
      };
    },
  };
}

function last(table, symbol) {
  return table.closes[symbol]?.findLast(Boolean) ?? 0;
}

/** A model's words in the languages it wrote them in, each cut to a length that fits. */
function words(x) {
  const given = typeof x === 'string' ? { en: x, zh: x, hant: x } : x ?? {};
  return Object.fromEntries(['en', 'zh', 'hant'].filter((k) => given[k]).map((k) => [k, String(given[k]).replace(/\s+/g, ' ').slice(0, 400)]));
}
