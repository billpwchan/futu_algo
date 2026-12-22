import assert from 'node:assert/strict';
import { test } from 'node:test';
import { opening, review, years } from '../../site/static/review/review.js';
import { readTable } from '../../site/static/review/table.js';
import { fixture, ledger, near, QUARTERS as grid, random, table, trade } from './helpers.mjs';

const E = '2025-12-31';
const flat = (x) => grid.map(() => x);
const codes = (r) => r.warnings.map((w) => w.code);
const statement = (more) => ({ source: 'ibkr', start: '2025-01-01', end: E, ...more });
const position = (key, qty, price, more = {}) => ({
  key, market: key.endsWith('.HK') ? 'HK' : 'US', code: key, name: '', option: null, qty, price, mult: 1, value: qty * price * (more.mult ?? 1),
  ccy: key.endsWith('.HK') ? 'HKD' : 'USD', fund: false, ...more,
});
const call = (root, expiry, strike) => ({ root, expiry, right: 'C', strike });

/** Everything that has to add up in any report. */
function reconcile(r, by = 1e-6) {
  near(assert, r.trades.reduce((a, t) => a + t.score, 0), r.total, by, 'scores');
  near(assert, Object.values(r.parts).reduce((a, x) => a + x, 0), r.total, by, 'parts');
  near(assert, r.curve.at(-1)[1], r.total, by, 'curve');
  near(assert, r.stocks.reduce((a, s) => a + s.score, 0), r.total, by, 'stocks');
  assert.equal(r.curve[0][1], 0);
  assert.equal(r.trades.filter((t) => t.score > 0).length, r.right);
}

test('the worked example', async () => {
  const t = await readTable(fixture('prices-2025.bin'));
  const r = review(ledger([
    trade('2025-05-20', '01211.HK', -1, 1000, 380, { fee: 500 }), trade('2025-07-15', '01211.HK', 1, 3000, 120, { fee: 480 }),
  ]), t);
  near(assert, r.trades[0].score, 89114.04, 0.01);
  near(assert, r.trades[1].score, -74430, 0.01);
  near(assert, r.total, 14684.04, 0.01);
  near(assert, r.parts.trips_won, 15664.04, 0.01);
  assert.deepEqual([r.parts.trips_lost, r.parts.kept, r.parts.sold, r.parts.fees], [0, 0, 0, -980]);
  assert.deepEqual([r.holds.m3.trips, r.holds.m3.won], [1, 1]);
  near(assert, r.holds.m3.pnl, 14684.04, 0.01);
  near(assert, r.after_sell.dodged, 89614.04, 0.01);
  assert.equal(r.after_sell.up, 0);
  assert.equal(r.stocks[0].marked_by, 'table');
  reconcile(r);
});

test('buying more is measured against not buying, selling against still holding', () => {
  const t = table({ grid, closes: { AAPL: [100, 110, 120, 130, 150] } });
  const r = review(ledger([trade('2025-02-03', 'AAPL', -1, 10, 105, { fee: 1 }), trade('2025-08-01', 'AAPL', 1, 4, 125, { fee: 1 })], { base: 'USD' }), t);
  near(assert, r.trades[0].score, -10 * 45 - 1);
  near(assert, r.trades[1].score, 4 * 25 - 1);
  near(assert, r.parts.trips_lost, 4 * (105 - 125));
  near(assert, r.parts.sold, -6 * 45);
  assert.equal(r.parts.kept, 0);
  assert.deepEqual([r.counts.buys, r.counts.sells, r.counts.stocks, r.right], [1, 1, 1, 1]);
  near(assert, r.trades[1].after, 0.2);
  reconcile(r);
});

test('amounts in another currency are turned into the base at the last rate', () => {
  const t = table({ grid, closes: { AAPL: flat(100) }, fx: { HKD: [7, 7.2, 7.4, 7.6, 8] } });
  const r = review(ledger([trade('2025-02-03', 'AAPL', 1, 10, 90, { fee: 2 })]), t);
  near(assert, r.total, (100 - 2) * 8);
  near(assert, r.turnover, 7200);
  assert.deepEqual([r.trades[0].value, r.trades[0].fee], [900, 16]);
});

test('a short sale pays the dividend and gains when the price falls', () => {
  const t = table({ grid, closes: { AAPL: [100, 100, 80, 70, 60] }, dividends: { AAPL: [['2025-03-10', 1], ['2025-08-04', 1]] } });
  const r = review(ledger([trade('2025-02-03', 'AAPL', -1, 10, 100), trade('2025-07-01', 'AAPL', 1, 10, 80)], { base: 'USD' }), t);
  near(assert, r.parts.trips_won, 10 * (100 - 80) - 10 * 0.7);
  near(assert, r.total, 193);
  const open = review(ledger([trade('2025-02-03', 'AAPL', -1, 10, 100)], { base: 'USD' }), t);
  near(assert, open.parts.sold, 10 * 40 - 10 * 1.4);
  near(assert, open.curve[1][1], -10 * 0.7, 0.3);
  reconcile(open);
});

test('a dividend on the day of the trade belongs to the holder of the day before', () => {
  const t = table({ grid, closes: { '00005.HK': flat(80) }, dividends: { '00005.HK': [['2025-03-06', 2]] } });
  const on = (day) => review(ledger([trade(day, '00005.HK', 1, 100, 80)]), t).total;
  near(assert, on('2025-03-05'), 200);
  near(assert, on('2025-03-06'), 0);
});

test('a split between the trades, with a trade on its own day', () => {
  const t = table({
    grid, closes: { NFLX: [900, 1000, 1100, 1200, 100] }, splits: { NFLX: [['2025-11-17', 10]] }, dividends: { NFLX: [['2025-10-01', 5], ['2025-12-01', 1]] },
  });
  const r = review(ledger([
    trade('2025-07-01', 'NFLX', 1, 3, 1100), trade('2025-11-17', 'NFLX', -1, 20, 110), trade('2025-12-10', 'NFLX', -1, 10, 95),
  ], { base: 'USD' }), t);
  assert.deepEqual(codes(r), []);
  const [early, late] = [0.7 * 0.5, 0.7];
  near(assert, r.trades[0].score, 30 * (100 + early + late - 110));
  near(assert, r.trades[1].score, -20 * (100 + late - 110));
  near(assert, r.parts.trips_won, 20 * early);
  near(assert, r.parts.trips_lost, 10 * (95 - 110 + early + late));
  assert.deepEqual([r.parts.kept, r.parts.sold], [0, 0]);
  reconcile(r);
});

test('a stock the table lacks is marked at its last trade', () => {
  const t = table({ grid, closes: { AAPL: flat(1) } });
  const done = review(ledger([trade('2025-02-03', 'ZZZZ', 1, 10, 5), trade('2025-08-01', 'ZZZZ', -1, 10, 7)], { base: 'USD' }), t);
  near(assert, done.total, 20);
  assert.deepEqual(codes(done), []);
  assert.equal(done.after_sell.n, 0);
  assert.equal(done.trades[0].after, null);
  near(assert, done.curve[1][1], 0);
  const open = review(ledger([trade('2025-02-03', 'ZZZZ', 1, 10, 5), trade('2025-08-01', 'ZZZZ', -1, 4, 7)], { base: 'USD' }), t);
  assert.deepEqual(open.warnings, [{ code: 'unpriced', key: 'ZZZZ' }]);
  assert.equal(open.stocks[0].marked_by, 'last');
  reconcile(open);
});

test('a ticker that now means another company is not marked by the table', () => {
  const t = table({ grid, closes: { ABC: flat(300) }, splits: { ABC: [['2025-05-01', 2]] }, dividends: { ABC: [['2025-05-01', 9]] } });
  const r = review(ledger([trade('2025-02-03', 'ABC', 1, 10, 5), trade('2025-08-01', 'ABC', -1, 10, 7)], { base: 'USD' }), t);
  near(assert, r.total, 20);
  assert.deepEqual(r.warnings, [{ code: 'mismatch', key: 'ABC' }]);
  // One wild price among sane ones is a slip in the file. It is left out, and named.
  const sane = review(ledger([trade('2025-02-03', 'ABC', 1, 1, 5), trade('2025-08-01', 'ABC', -1, 1, 310)], { base: 'USD' }), t);
  assert.deepEqual(codes(sane), ['price_left']);
  assert.equal(sane.counts.trades, 1);
  near(assert, sane.warnings[0].near, 300, 0.1);
  // One that is merely far from those weeks still counts.
  const wide = review(ledger([trade('2025-02-03', 'ABC', 1, 1, 1000), trade('2025-08-01', 'ABC', -1, 1, 310)], { base: 'USD' }), t);
  assert.deepEqual(codes(wide), ['price_odd']);
  assert.equal(wide.counts.trades, 2);
});

test('a trade dated on the wrong side of a split goes to the side its price fits', () => {
  const t = table({ grid: ['2024-12-31', '2025-11-14', '2025-11-21', E], closes: { NFLX: [900, 1112, 110, 100] }, splits: { NFLX: [['2025-11-17', 10]] } });
  const early = trade('2025-02-03', 'NFLX', 1, 1, 900, { fee: 0 });
  const r = review(ledger([early, trade('2025-11-17', 'NFLX', 1, 10, 1110, { fee: 0 })], { base: 'USD' }), t);
  assert.deepEqual(codes(r), []);
  near(assert, r.total, (1000 - 900) + 10 * (1000 - 1110));
});

test('shares of another company handed out count at their value, untaxed', () => {
  const t = table({ grid, closes: { GE: [100, 80, 80, 80, 80] }, dividends: { GE: [['2025-02-10', 1]] }, spins: { GE: [['2025-02-12', 20]] } });
  const r = review(ledger([trade('2025-02-03', 'GE', 1, 10, 100, { fee: 0 })], { base: 'USD' }), t);
  near(assert, r.total, 10 * (80 + 0.7 + 20 - 100), 0.01);
  assert.deepEqual(codes(r), ['spin']);
  assert.deepEqual(codes(review(ledger([trade('2025-08-01', 'GE', 1, 10, 80, { fee: 0 })], { base: 'USD' }), t)), []);
});

test('an option the file does not show ending is worth what its stock says', () => {
  const t = table({ grid, closes: { NVDA: [130, 110, 150, 180, 190] } });
  const sale = trade('2025-02-03', 'NVDA 250627 C 120', -1, 1, 19, { option: call('NVDA', '2025-06-27', 120), mult: 100, fee: 0 });
  const r = review(ledger([sale], { base: 'USD' }), t);
  assert.deepEqual(codes(r), ['expired']);
  near(assert, r.total, 1900 - 100 * (150 - 120), 5);
});

test('a warrant pays no stamp duty when the fee is a guess', () => {
  const r = review(ledger([trade('2025-02-03', '28123.HK', 1, 100000, 1, { fee: null })]), table({ grid, closes: { AAPL: flat(1) } }));
  assert.equal(r.costs.hk.stamp, 0);
});

test('trades later than the prices are not an empty year', () => {
  const t = table({ grid: ['2024-12-31', '2025-06-27'], closes: { AAPL: [1, 1] }, complete: false });
  assert.throws(() => review(ledger([trade('2025-07-03', 'AAPL', 1, 1, 1)]), t), { code: 'after' });
});

test('trading only on the day of a split is no mismatch', () => {
  const t = table({
    grid: ['2024-12-31', '2025-11-14', '2025-11-21', E], closes: { NFLX: [900, 1112, 110, 100] }, splits: { NFLX: [['2025-11-17', 10]] },
  });
  const r = review(ledger([trade('2025-11-17', 'NFLX', 1, 10, 111)], { base: 'USD' }), t);
  assert.deepEqual(codes(r), []);
  near(assert, r.total, -110);
});

test('options: worthless at expiry, assigned, and still open', () => {
  const t = table({ grid, closes: { NVDA: [130, 110, 150, 180, 190] } });
  const o = call('NVDA', '2025-09-26', 200);
  const key = 'NVDA 250926 C 200';
  const lost = review(ledger([trade('2025-08-26', key, 1, 2, 4, { option: o, mult: 100, fee: 3 })], { base: 'USD' }), t);
  near(assert, lost.total, -803);
  near(assert, lost.parts.kept, -800);
  assert.equal(lost.stocks[0].marked_by, 'expired');
  assert.equal(lost.trades[0].after, -1);
  assert.deepEqual([lost.counts.options, lost.counts.stocks], [1, 0]);
  // Expiry falls on a grid day, and by its close there is nothing left.
  near(assert, lost.curve[3][1], -803);
  reconcile(lost);
  // A written put is assigned: the premium is kept and the stock arrives at the strike.
  const put = { root: 'NVDA', expiry: '2025-03-28', right: 'P', strike: 120 };
  const assigned = review(ledger([
    trade('2025-02-03', 'NVDA 250328 P 120', -1, 1, 5, { option: put, mult: 100 }), trade('2025-03-28', 'NVDA', 1, 100, 120),
  ], { base: 'USD' }), t);
  near(assert, assigned.total, 500 + 100 * 70);
  const later = call('NVDA', '2026-06-19', 200);
  const open = review(ledger([trade('2025-08-26', 'NVDA 260619 C 200', 1, 1, 12, { option: later, mult: 100 })], { base: 'USD' }), t);
  assert.deepEqual(codes(open), ['unpriced']);
  const marked = review(ledger([trade('2025-08-26', 'NVDA 260619 C 200', 1, 1, 12, { option: later, mult: 100 })], statement({
    base: 'USD', opening: { cash: { USD: 5000 }, positions: [] },
    closing: { cash: { USD: 3800 }, positions: [position('NVDA 260619 C 200', 1, 15, { option: later, mult: 100 })] },
  })), t);
  near(assert, marked.total, 300);
  assert.equal(marked.stocks[0].marked_by, 'statement');
  near(assert, marked.account.other, 0);
});

test('only trades inside the table count, and early tables say what they miss', () => {
  const t = table({ grid: ['2024-12-31', '2025-06-27'], closes: { AAPL: [100, 120] }, complete: false });
  const r = review(ledger(['2024-12-31', '2025-01-02', '2025-06-27', '2025-06-30', '2026-01-05'].map((d) => trade(d, 'AAPL', 1, 1, 100)), { base: 'USD' }), t);
  assert.deepEqual(r.warnings, [{ code: 'after_table', n: 1 }]);
  assert.deepEqual([r.counts.trades, r.complete, r.end], [2, false, '2025-06-27']);
  assert.throws(() => review(ledger([]), t, { year: 2024 }), { code: 'year' });
  assert.deepEqual(years(ledger([trade('2026-01-05', 'A', 1, 1, 1), trade('2024-01-05', 'A', 1, 1, 1)])), [2024, 2026]);
  assert.deepEqual(years(ledger([], { end: E })), [2025]);
});

test('in January a file opens on the year just finished', () => {
  const on = (have, ...days) => opening(ledger(days.map((d) => trade(d, 'A', 1, 1, 1))), have);
  const all = [2023, 2024, 2025];
  assert.equal(on(all, '2024-05-06', '2025-01-06'), 2024);
  assert.equal(on(all, '2024-05-06', '2025-02-27'), 2024);
  assert.equal(on(all, '2024-05-06', '2025-03-03'), 2025);
  assert.equal(on(all, '2025-01-06'), 2025);
  assert.equal(on(all, '2023-05-08', '2025-01-06'), 2025);
  assert.equal(on([2023, 2024], '2024-05-06', '2025-01-06'), 2024);
  assert.equal(on(all, '2021-05-06'), undefined);
});

test('an empty ledger gives an empty report', () => {
  const r = review(ledger([]), table({ grid, closes: { AAPL: flat(1) } }));
  assert.deepEqual([r.total, r.turnover, r.per_turnover, r.costs.rate, r.costs.hk, r.without_worst], [0, 0, null, null, null, null]);
  reconcile(r);
});

test('missing fees are Futu\'s, once per order', () => {
  const t = table({ grid, closes: { '00700.HK': flat(400), AAPL: flat(100) } });
  const whole = review(ledger([trade('2025-07-02', '00700.HK', 1, 200, 400, { fee: null })]), t);
  const halves = review(ledger([1, 2].map(() => trade('2025-07-02', '00700.HK', 1, 100, 400, { fee: null, order: 0 }))), t);
  // Stamp 80, trading fee 4.52, levies 2.16 + 0.12, settlement 3.36, commission 24, platform 15.
  near(assert, whole.costs.total, 129.16);
  near(assert, halves.costs.total, 129.16, 0.03);
  assert.deepEqual(whole.warnings, [{ code: 'fees_missing', n: 1 }]);
  near(assert, whole.costs.hk.broker, 39);
  const us = review(ledger([trade('2025-02-03', 'AAPL', -1, 100, 100, { fee: null })], { base: 'USD' }), t);
  near(assert, us.costs.total, 0.99 + 1 + 0.3 + 0.28 + 0.02);
  assert.equal(us.costs.hk, null);
});

test('a total fee is split by law, and the broker\'s part is never below nothing', () => {
  const t = table({ grid, closes: { '00700.HK': flat(400) } });
  const r = review(ledger([trade('2025-07-02', '00700.HK', 1, 200, 400, { fee: 100 }), trade('2025-07-03', '00700.HK', 1, 200, 400, { fee: 50 })]), t);
  near(assert, r.costs.hk.stamp, 160);
  near(assert, r.costs.hk.exchange, 2 * 10.16);
  near(assert, r.costs.hk.broker, 100 - 90.16);
  assert.equal(r.costs.total, 150);
});

test('how few trades did the damage', () => {
  const t = table({ grid, closes: { AAPL: flat(100) } });
  const buys = (prices) => ledger(prices.map((p, i) => trade(`2025-02-${String(i + 1).padStart(2, '0')}`, 'AAPL', 1, 1, p)), { base: 'USD' });
  assert.deepEqual(review(buys([200, 99, 99, 99, 99]), t).without_worst, { k: 1, total: 4 });
  assert.equal(review(buys([200, 99, 99, 99]), t).without_worst, null);
  assert.equal(review(buys([99, 99, 99, 99, 99]), t).without_worst, null);
  assert.equal(review(buys([200, 200, 99, 99, 99, 99, 99]), t).without_worst, null);
});

test('the same orders in an index', () => {
  const t = table({ grid, closes: { AAPL: flat(100) }, index: { VOO: [1, 1.1, 1.2, 1.3, 1.5] } });
  const r = review(ledger([trade('2025-03-28', 'AAPL', 1, 10, 100), trade('2025-09-30', 'AAPL', -1, 5, 100)], { base: 'USD' }), t);
  near(assert, r.index.VOO, 1000 * (1.5 / 1.1 - 1) - 500 * (1.5 / 1.3 - 1));
  near(assert, r.index['02800.HK'], 0);
});

test('the account: what it made, untouched, and with shares moved in', () => {
  const t = table({ grid, closes: { AAPL: [100, 110, 120, 130, 150], '00700.HK': flat(400) }, dividends: { AAPL: [['2025-02-10', 1]] }, index: { VOO: [1, 1, 1, 1, 2] } });
  const base = {
    base: 'USD', opening: { cash: { USD: 1000 }, positions: [position('AAPL', 10, 100)] },
    closing: { cash: { USD: 1000 + 750 + 7 + 500 + 3 - 1 }, positions: [position('AAPL', 5, 150), position('00700.HK', 100, 400)] },
    flows: [
      { day: '2025-02-10', ccy: 'USD', amount: 10, kind: 'dividend', key: 'AAPL', note: '' }, { day: '2025-02-10', ccy: 'USD', amount: -3, kind: 'tax', key: 'AAPL', note: '' },
      { day: '2025-07-01', ccy: 'USD', amount: 500, kind: 'external', key: null, note: '' }, { day: E, ccy: 'USD', amount: 3, kind: 'interest', key: null, note: '' },
    ],
    moves: [{ day: '2025-06-27', key: '00700.HK', qty: 100, kind: 'external', note: '' }],
  };
  const { account, ...r } = review(ledger([trade('2025-12-31', 'AAPL', -1, 5, 150, { fee: 1 })], statement(base)), t);
  near(assert, account.open, 2000);
  near(assert, account.close, 2259 + 750 + 40000 / 7.8);
  near(assert, account.external, 500 + 40000 / 7.8, 1);
  near(assert, r.total, -1);
  // The shares moved in stayed at 400, to within the table's weekly rounding.
  near(assert, account.nothing, 500 + 7, 1);
  near(assert, account.other, 3, 1);
  near(assert, account.capital, 2000 + 500 * (183 / 365) + (40000 / 7.8) * (187 / 365), 1);
  near(assert, account.pct.VOO, (2000 + 500 + 40000 / 7.8) / account.capital, 1e-3);
  // A statement of only part of the year is still good for its trades, not for the account.
  assert.equal(review(ledger([], statement({ ...base, end: '2025-06-30' })), t).account, null);
  assert.equal(review(ledger([], statement({ ...base, start: '2025-06-01' })), t).account, null);
});

test('shares moved in without a price are taken at the closing one, with a warning', () => {
  const t = table({ grid, closes: { AAPL: flat(100) } });
  const r = review(ledger([], statement({
    base: 'USD', opening: { cash: { USD: 1000 }, positions: [] }, closing: { cash: { USD: 1000 }, positions: [position('ZZZZ', 10, 20)] },
    moves: [{ day: '2025-06-27', key: 'ZZZZ', qty: 10, kind: 'external', note: '' }],
  })), t);
  near(assert, r.account.external, 200);
  near(assert, r.account.other, 0);
  assert.deepEqual(codes(r), ['move_unpriced']);
});

test('an option held from the year before is worth what it would have settled for', () => {
  const t = table({ grid, closes: { NVDA: [130, 110, 150, 180, 190] } });
  const o = call('NVDA', '2025-06-27', 120);
  const r = review(ledger([], statement({
    base: 'USD', opening: { cash: {}, positions: [position('NVDA 250627 C 120', 1, 20, { option: o, mult: 100 })] }, closing: { cash: { USD: 3000 }, positions: [] },
  })), t);
  near(assert, r.account.nothing, 100 * 30 - 2000, 3);
  assert.deepEqual(codes(r), []);
});

test('an option held from the year before and sold early is compared with keeping it to its last day', () => {
  const t = table({ grid, closes: { NVDA: [130, 110, 150, 180, 190] } });
  const key = 'NVDA 250627 C 120';
  const o = call('NVDA', '2025-06-27', 120);
  const opening = { cash: {}, positions: [position(key, 1, 20, { option: o, mult: 100 })] };
  const sale = trade('2025-02-03', key, -1, 1, 19, { option: o, mult: 100, fee: 0 });
  const r = review(ledger([sale], statement({ base: 'USD', opening, closing: { cash: { USD: 1900 }, positions: [] } })), t);
  near(assert, r.total, 1900 - 100 * 30, 3);
  near(assert, r.account.nothing, 100 * 30 - 2000, 3);
  near(assert, r.account.other, 0, 1e-6);
  near(assert, r.curve[2][1], r.total, 1e-6);
});

test('an option from last year that was exercised would have been without any trade', () => {
  const t = table({ grid, closes: { NVDA: [130, 110, 150, 180, 190] } });
  const key = 'NVDA 250627 C 120';
  const o = call('NVDA', '2025-06-27', 120);
  const opening = { cash: { USD: 12000 }, positions: [position(key, 1, 20, { option: o, mult: 100 })] };
  const shares = trade('2025-06-27', 'NVDA', 1, 100, 120, { fee: 0 });
  assert.throws(() => review(ledger([shares], statement({ base: 'USD', opening, closing: { cash: {}, positions: [position('NVDA', 100, 190)] } })), t), { code: 'only_carried' });
  // Ten more shares at 180 are the only thing the year added.
  const closing = { cash: { USD: -1800 }, positions: [position('NVDA', 110, 190)] };
  const r = review(ledger([shares, trade('2025-09-30', 'NVDA', 1, 10, 180, { fee: 0 })], statement({ base: 'USD', opening, closing })), t);
  near(assert, r.total, 100, 1e-3);
  assert.equal(r.counts.trades, 1);
  assert.deepEqual(r.warnings, [{ code: 'carried', n: 1 }]);
  near(assert, r.account.nothing, 5000, 1e-3);
  near(assert, r.account.other, 0, 1e-3);
});

test('what is missing from the total is said once, by name', () => {
  const t = table({ grid, closes: { AAPL: flat(100) } });
  const r = review(ledger([
    trade('2025-02-03', '28123.HK', 1, 10000, 0.1, { fee: 0 }), trade('2025-02-04', 'AAPL', 1, 1, 100, { fee: 0 }), trade('2025-02-05', 'ROG', 1, 1, 250, { fee: 0, ccy: 'CHF' }),
  ], { skipped: [{ where: '', row: 9, why: 'date' }, { where: '', row: 10, why: 'cancelled' }] }), t);
  assert.deepEqual(r.warnings, [
    { code: 'no_rate', ccy: ['CHF'], n: 1 }, { code: 'unpriced', key: '28123.HK' }, { code: 'skipped', n: 1, why: { date: 1 } },
  ]);
});

test('a large remainder is pointed out, and a tiny account gets no percentages', () => {
  const t = table({ grid, closes: { AAPL: flat(100) } });
  const side = (usd) => ({ cash: { USD: usd }, positions: [] });
  const r = review(ledger([], statement({ base: 'USD', opening: side(1000), closing: side(1100) })), t);
  assert.deepEqual(codes(r), ['other_large']);
  near(assert, r.warnings[0].share, 0.1);
  near(assert, r.account.pct.you, 0.1);
  assert.equal(review(ledger([], statement({ base: 'USD', opening: side(1), closing: side(1000) })), t).account.pct, null);
});

test('withholding follows the statement when it shows some', () => {
  const t = table({ grid, closes: { AAPL: flat(100) }, dividends: { AAPL: [['2025-06-02', 1]] } });
  const got = (tax) => review(ledger([trade('2025-02-03', 'AAPL', 1, 100, 100)], {
    base: 'USD', flows: [{ day: '2025-06-02', ccy: 'USD', amount: 100, kind: 'dividend', key: 'AAPL', note: '' }, ...tax.map((x) => ({ day: '2025-06-02', ccy: 'USD', amount: x, kind: 'tax', key: 'AAPL', note: '' }))],
  }), t).total;
  near(assert, got([-10]), 90);
  near(assert, got([-60]), 70);
  near(assert, got([-10, 10]), 100);
  near(assert, got([]), 70);
});

test('on random ledgers every way of adding up gives the total', () => {
  for (let seed = 1; seed <= 300; seed += 1) {
    const next = random(seed);
    const pick = (list) => list[Math.floor(next() * list.length)];
    const day = () => new Date(Date.UTC(2025, 0, 1) + Math.floor(next() * 365) * 864e5).toISOString().slice(0, 10);
    const keys = ['AAPL', 'NVDA', '00700.HK', '01211.HK', 'ZZZZ', 'LATE'];
    const closes = Object.fromEntries(keys.filter((k) => k !== 'ZZZZ').map((k) => [k, grid.map((_, i) => (k === 'LATE' && i < 2 ? null : 20 + 200 * next()))]));
    const some = (n, f) => Array.from({ length: Math.floor(next() * n) }, f).sort((a, b) => (a[0] < b[0] ? -1 : 1));
    const splits = Object.fromEntries(keys.map((k) => [k, some(3, () => [day(), pick([2, 3, 10, 0.1, 1.5])])]));
    const dividends = Object.fromEntries(keys.map((k) => [k, some(5, () => [day(), next() * 3])]));
    const t = table({ grid, closes, splits, dividends, fx: { HKD: grid.map(() => 7.7 + next() / 5) } });
    const trades = Array.from({ length: Math.floor(next() * 60) }, () => {
      const more = { fee: pick([0, next() * 40, null]), time: pick(['', '10:00:00', '15:30:00']) };
      if (next() < 0.2) {
        const o = { root: 'NVDA', expiry: pick(['2025-06-27', '2026-01-16']), right: pick(['C', 'P']), strike: 100 };
        return trade(day(), `NVDA ${o.expiry} ${o.right}`, pick([1, -1]), 1 + Math.floor(next() * 5), next() * 9 + 0.01, { ...more, option: o, mult: 100 });
      }
      return trade(day(), pick(keys), pick([1, -1]), pick([1, 100, 37, 0.25]), 10 + 300 * next(), more);
    }).sort((a, b) => (a.day + a.time < b.day + b.time ? -1 : 1));
    const r = review(ledger(trades, { base: pick(['HKD', 'USD', 'CNY']) }), t);
    try {
      reconcile(r, 1e-9 * (r.turnover + Math.abs(r.total) + 1) * 10);
      assert.ok(r.parts.trips_won >= 0 && r.parts.trips_lost <= 0 && r.parts.fees <= 0);
      const count = Object.values(r.holds).reduce((a, h) => a + h.trips, 0);
      assert.ok(count <= trades.length);
      near(assert, r.after_sell.dodged - r.after_sell.missed, -r.after_sell.rows.reduce((a, x) => a + x.later, 0), 1e-4);
      assert.ok(!JSON.stringify([r.total, r.parts, r.curve, r.stocks.map((s) => s.score)]).includes('null'));
    } catch (e) {
      e.message = `seed ${seed}: ${e.message}`;
      throw e;
    }
  }
});
