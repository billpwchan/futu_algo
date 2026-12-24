import assert from 'node:assert/strict';
import { test } from 'node:test';
import { affordable, after, begin, check, price, run, settle, worth } from '../../site/static/race/account.js';
import { near } from './helpers.mjs';

const sessions = ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-07', '2026-12-08'];
const [first, second, third, , fifth] = sessions;
const closes = {
  season: 'trial', sessions,
  closes: {
    AAA: [100, 110, 55, 56, 57, 58], BBB: [50, 50, 50, 48, 48, 49], CCC: [10, 11, 12, null, 13, 14],
    HHH: [1000, 1000, null, 101, 102, 103], GGG: [20, null, null, null, null, null], VOO: [600, 606, 600, 612, 618, 624],
  },
  turned: { AAA: [[2, 2, 0]], BBB: [[3, 1, 1.4]], HHH: [[2, 10, 0]] },
};
const season = { name: 'trial', start: first, end: '2026-12-31', cash: 100, shares: { AAA: 10, BBB: 20 } };
const buy = (symbol, shares) => ({ side: 'buy', symbol, shares });
const sell = (symbol, shares) => ({ side: 'sell', symbol, shares });
const trades = (account) => account.fills.map((f) => [f.day, f.side, f.symbol, f.shares, f.price]);
const values = (account) => account.values.map(([, v]) => Math.round(v * 100) / 100);

test('left alone it splits and is paid', () => {
  const a = run(season, {}, closes);
  assert.deepEqual([a.cash, a.shares, a.fills], [128, { AAA: 20, BBB: 20 }, []]);
  assert.deepEqual(a.values.map(([d]) => d), sessions);
  assert.deepEqual(values(a), [2100, 2200, 2200, 2208, 2228, 2268]);
  assert.deepEqual(season.shares, { AAA: 10, BBB: 20 });
});

test('a split leaves whole shares, and the fraction is sold', () => {
  const odd = { ...closes, turned: { AAA: [[2, 1.5, 0]] } };
  const a = run({ ...season, cash: 0, shares: { AAA: 3 } }, {}, odd);
  assert.deepEqual([a.cash, a.shares], [0.5 * 55, { AAA: 4 }]);
  // One new share for twenty: three old ones are none, and stay in the list as none.
  const b = run({ ...season, cash: 0, shares: { AAA: 3 } }, {}, { ...closes, turned: { AAA: [[2, 0.05, 0]] } });
  near(assert, b.cash, 0.15 * 55, 1e-12);
  assert.deepEqual(b.shares, { AAA: 0 });
  // 100 x 1.15 is 114.99999999999999 in a computer.
  const c = run({ ...season, shares: { AAA: 200 } }, { [third]: [sell('AAA', 100)] }, { ...closes, turned: { AAA: [[2, 1.15, 0]] } });
  assert.deepEqual([c.shares, c.fills[0].shares], [{ AAA: 115 }, 115]);
});

test('the last close stands in for a missing one, in the shares of that day', () => {
  assert.deepEqual(sessions.map((d) => price(closes, 'HHH', d)), [1000, 1000, 100, 101, 102, 103]);
  assert.deepEqual([price(closes, 'CCC', '2026-12-05'), price(closes, 'CCC', '2026-11-30'), price(closes, 'ZZZ', fifth)], [12, null, null]);
  assert.deepEqual(values(run({ ...season, cash: 0, shares: { HHH: 6 } }, {}, closes)), [6000, 6000, 6000, 6060, 6120, 6180]);
});

test('a stock is paid out after five sessions without a close', () => {
  const four = { ...closes, sessions: sessions.slice(0, 5) };
  const held = { ...season, cash: 1, shares: { GGG: 5, ZZZ: 7 } };
  assert.deepEqual(run(held, {}, four).shares, { GGG: 5 }); // Nobody ever had a close of ZZZ: five sessions, and worth nothing.
  const a = run(held, {}, closes);
  assert.deepEqual([a.cash, a.shares, values(a)], [101, {}, sessions.map(() => 101)]);
});

test('an order is in the shares of the close before', () => {
  assert.deepEqual(trades(run(season, { [third]: [sell('AAA', 10)] }, closes)), [[third, 'sell', 'AAA', 20, 55]]);
  assert.deepEqual(run(season, { [third]: [buy('AAA', 1)] }, { ...closes, turned: { AAA: [[2, 0.5, 0]] } }).fills, []);
});

test('no close, no trade; nor on the first day, on a Saturday or after the season', () => {
  const each = Object.fromEntries([first, '2026-12-04', '2026-12-05', fifth].map((d) => [d, [buy('CCC', 5)]]));
  assert.deepEqual(trades(run(season, each, closes)), [[fifth, 'buy', 'CCC', 5, 13]]);
  const short = run({ ...season, end: '2026-12-04' }, each, closes);
  assert.deepEqual([short.fills, short.values.length], [[], 4]);
});

test('sales first, then purchases as far as the cash goes', () => {
  const a = { cash: 100, shares: { AAA: 20, BBB: 20 }, fills: [], values: [] };
  settle(a, [buy('CCC', 500), sell('BBB', 99), buy('VOO', 1), sell('DDD', 5)], fifth, (s) => price(closes, s, fifth));
  // 20 x 48.00 less 0.99, 1.00 and 0.06; then 81 x 13.00 and the same with 0.24.
  assert.deepEqual(a.fills, [
    { day: fifth, side: 'sell', symbol: 'BBB', shares: 20, price: 48, fee: 2.07 }, { day: fifth, side: 'buy', symbol: 'CCC', shares: 81, price: 13, fee: 2.23 }]);
  near(assert, a.cash, 100 + 960 - 2.07 - 1053 - 2.23, 1e-9);
  assert.deepEqual(a.shares, { AAA: 20, CCC: 81 });
});

test('the cash has to pay the fee too', () => {
  assert.equal(affordable(1000, 100, fifth), 9);
  assert.equal(affordable(1002.02, 100, fifth), 10);
  assert.equal(affordable(1002.01, 100, fifth), 9);
  assert.deepEqual([affordable(0, 5, fifth), affordable(4.99, 5, fifth), affordable(-3, 5, fifth)], [0, 0, 0]);
});

test('orders that wait are shown at the last closes and change nothing yet', () => {
  const a = run(season, {}, closes);
  const then = after(a, { '2026-12-10': [buy('HHH', 1)], '2026-12-09': [sell('AAA', 20)], [fifth]: [sell('BBB', 20)] }, closes);
  assert.deepEqual(trades(then), [['2026-12-09', 'sell', 'AAA', 20, 58], ['2026-12-10', 'buy', 'HHH', 1, 103]]);
  assert.deepEqual([then.shares, a.shares, a.cash, a.fills], [{ BBB: 20, HHH: 1 }, { AAA: 20, BBB: 20 }, 128, []]);
});

test('worth is added up without losing a cent on the way', () => {
  const shares = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`S${i}`, 1]));
  assert.equal(worth({ cash: 0, shares }, () => 0.1), 1);
  assert.equal(worth(begin({ cash: 5, shares: { AAA: 2, GONE: 3 } }), (s) => (s === 'AAA' ? 7 : null)), 19);
});

const stocks = [['AAA', 'Triple A', 'Tech', 58], ['BBB', 'Double B', 'Energy', 49], ['CCC', 'Triple C', 'Tech', 14], ['VOO', 'S&P 500', 'Fund', 624]];

test('the rules, in their order', () => {
  const { orders, refused } = check([
    buy('ccc ', 3.9), sell('AAA', 500), sell('VOO', 1), buy('TSLA', 1), { side: 'SHORTING IT', symbol: 'AAA', shares: 1 }, buy('BBB', 0.4),
    buy('CCC', 1), buy('BBB', 40), buy('VOO', '9'), sell('AAA', 1), sell('BBB', 'all'),
  ], stocks, { cash: 100, shares: { AAA: 20, BBB: 20 } });
  assert.deepEqual(orders, [sell('AAA', 20), buy('CCC', 3), buy('VOO', 9)]);
  assert.deepEqual(refused, [
    { ...sell('VOO', 1), rule: 'held' }, { ...sell('AAA', 1), rule: 'held' }, { ...sell('BBB', 0), rule: 'shares' }, { ...buy('TSLA', 1), rule: 'symbol' },
    { side: 'shorting', symbol: 'AAA', shares: 1, rule: 'side' }, { ...buy('BBB', 0), rule: 'shares' }, { ...buy('CCC', 1), rule: 'twice' },
    { ...buy('BBB', 40), rule: 'quarter' }]);
});

test('a quarter is a quarter, and only of a purchase of a stock', () => {
  const rows = [['AAA', '', '', 100], ['TLT', '', '', 100]];
  const rule = (order, account = { cash: 100_000, shares: {} }) => check([order], rows, account).refused[0]?.rule;
  assert.deepEqual([rule(buy('AAA', 250)), rule(buy('AAA', 251)), rule(buy('TLT', 900))], [undefined, 'quarter', undefined]);
  const full = { cash: 0, shares: { AAA: 1000 } };
  assert.deepEqual([rule(buy('AAA', 1), full), rule(sell('AAA', 1), full)], ['quarter', undefined]);
});

test('no more than ten orders', () => {
  const rows = Array.from({ length: 12 }, (_, i) => [`S${i}`, '', '', 1]);
  const { orders, refused } = check(rows.map(([s]) => buy(s, 1)), rows, { cash: 5000, shares: {} });
  assert.deepEqual([orders.length, refused.map((r) => [r.symbol, r.rule])], [10, [['S10', 'many'], ['S11', 'many']]]);
});
