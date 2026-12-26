// A year from memory: five answers worked out by hand, and the same sum as the review of a statement.

import assert from 'node:assert/strict';
import test from 'node:test';
import { amountOf, together, work } from '../../site/static/home/recall.js';
import { review } from '../../site/static/review/review.js';
import { ledger, near, random, table, trade } from './helpers.mjs';

const hk = (more) => ({ market: 'HK', bought: 'before', sold: 6, unit: 'money', ...more });
const us = (more) => ({ ...hk(more), market: 'US' });

test('sold too early: the shares went on without you', () => {
  // HK$50,000 of shares sold at 400 are 125 shares, HK$60,000 today.
  // Fees: stamp duty 50, trading fee 2.83 (2.825), levies 1.35 + 0.08, settlement 2.10, commission 15, platform 15: 86.36.
  const r = together([hk({ sell: 400, now: 480, much: 50000 })], 2026);
  near(assert, r.total, 50000 - 60000 - 86.36);
  assert.equal(r.ccy, 'HKD');
  assert.equal(r.worst.side, -1);
  near(assert, r.worst.gain, 10086.36);
});

test('sold in time: ahead, and no move that cost anything', () => {
  // HK$100,000 at 50 are 2,000 shares, HK$72,000 at 36. Fees: 100 + 5.65 + 2.70 + 0.15 + 4.20 + 30 + 15 = 157.70.
  const r = together([hk({ sell: 50, now: 36, much: 100000 })], 2026);
  near(assert, r.total, 28000 - 157.7);
  assert.equal(r.worst, null);
});

test('fees alone: in and out at one price costs what the two orders cost', () => {
  // HK$20,000 each way. An order: 20 + 1.13 + 0.54 + 0.03 + 0.84 + 6 + 15 = 43.54.
  const r = together([hk({ bought: 3, buy: 10, sell: 10, much: 20000 })], 2026);
  near(assert, r.total, -87.08);
  assert.deepEqual([r.worst.side, r.each[0].moves.length], [1, 1]);
  near(assert, r.worst.gain, 87.08);
});

test('a US stock: ahead of doing nothing, though it was sold too early', () => {
  // US$12,000 at 120 are 100 shares, sold at 150 in May, 180 today: 3,000 less the fees.
  // In: 0.99 + 1.00 + 0.30 = 2.29. Out: the same, SEC 0.31 (15,000 at 20.60 a million is 0.309), TAF 0.02 (100 at 0.000195): 2.62.
  const r = together([us({ bought: 2, buy: 120, sold: 5, sell: 150, now: 180, much: 12000 })], 2026);
  near(assert, r.total, 3000 - 2.29 - 2.62);
  assert.equal(r.ccy, 'USD');
  assert.equal(r.worst.side, -1);
  near(assert, r.worst.gain, 3000 + 2.62);
});

test('still held: bought this year it counts at today\'s price, held since before it is doing nothing', () => {
  // HK$40,000 at 20 are 2,000 shares, HK$33,000 at 16.5. Fees: 40 + 2.26 + 1.08 + 0.06 + 1.68 + 12 + 15 = 72.08.
  const r = together([hk({ bought: 2, sold: 'held', buy: 20, now: 16.5, much: 40000 })], 2026);
  near(assert, r.total, -7072.08);
  assert.equal(r.worst.side, 1);
  const none = together([hk({ sold: 'held' })], 2026);
  assert.deepEqual([none.total, none.done, none.worst, none.each[0].untouched], [0, 1, null, true]);
});

test('US and Hong Kong stocks are added in Hong Kong dollars', () => {
  const [a, b] = [hk({ sell: 400, now: 480, much: 50000 }), us({ bought: 2, buy: 120, sold: 5, sell: 150, now: 180, much: 12000 })];
  const r = together([a, b, hk({ sold: 'held' })], 2026);
  assert.deepEqual([r.ccy, r.mixed, r.worst.i], ['HKD', true, 1]);
  near(assert, r.total, work(a, 2026).score + work(b, 2026).score * 7.8);
  assert.equal(together([b, us({ sold: 'held' })], 2026).ccy, 'USD');
});

test('shares can be given instead of money', () => {
  assert.equal(work(hk({ sell: 400, now: 480, much: 125, unit: 'shares' }), 2026).score, work(hk({ sell: 400, now: 480, much: 50000 }), 2026).score);
});

test('says what is missing, and never works out half a trade', () => {
  assert.deepEqual(work(hk({ bought: '', sold: '' }), 2026).missing, ['bought', 'buy', 'sold', 'sell', 'much']);
  assert.deepEqual(work(hk({ sell: 400 }), 2026).missing, ['now', 'much']);
  assert.deepEqual(work(hk({ bought: 3, buy: 5, sold: '', sell: 4, much: 100 }), 2026).missing, undefined);
  assert.deepEqual(work(hk({ bought: 3, sold: 'held', buy: 5 }), 2026).missing, ['now', 'much']);
  assert.equal(together([hk({ sell: 400 })], 2026).done, 0);
});

test('a price five times another is more likely a split', () => {
  assert.equal(work(hk({ sell: 1000, now: 100, much: 1000 }), 2026).split, true);
  assert.equal(work(hk({ sell: 100, now: 180, much: 1000 }), 2026).split, false);
});

test('reads amounts as people write them', () => {
  const same = { 50000: ['50000', '50,000', '5万', '5 萬', '5w', 'HK$50k', '５００００', '50，000', '50000 港元'], 1.5e6: ['1.5m', '150万', '1.5百万'], 0.5: ['.5', '0.50'] };
  for (const [n, list] of Object.entries(same)) for (const x of list) near(assert, amountOf(x), Number(n), 1e-6, x);
  for (const x of ['', '0', 'abc', '-5', '1.2.3', null, '5万3']) assert.equal(amountOf(x), null, String(x));
});

test('gives what the review of a statement gives for the same trades', () => {
  const rnd = random(27);
  const grid = ['2025-12-31', '2026-03-31', '2026-06-30', '2026-09-30', '2026-12-24'];
  const day = (m) => `2026-${String(m).padStart(2, '0')}-15`;
  for (let k = 0; k < 300; k += 1) {
    const market = rnd() < 0.5 ? 'HK' : 'US';
    const key = market === 'HK' ? '00700.HK' : 'NVDA';
    const base = 20 + rnd() * 300;
    const price = () => Math.round(base * (0.8 + rnd() * 0.4) * 100) / 100;
    const bought = rnd() < 0.4 ? 'before' : 1 + Math.floor(rnd() * 6);
    const sold = bought !== 'before' && rnd() < 0.3 ? 'held' : 7 + Math.floor(rnd() * 5);
    const x = { market, code: '00700', bought, sold, buy: price(), sell: price(), now: price(), much: 100 + Math.floor(rnd() * 2000), unit: 'shares' };
    const fills = [];
    if (bought !== 'before') fills.push(trade(day(bought), key, 1, x.much, x.buy, { fee: null }));
    if (sold !== 'held') fills.push(trade(day(sold), key, -1, x.much, x.sell, { fee: null }));
    const ccy = market === 'HK' ? 'HKD' : 'USD';
    const tb = table({ year: 2026, grid, closes: { [key]: [base, base, base, base, x.now] } });
    const said = review(ledger(fills, { base: ccy }), tb, { year: 2026 });
    const mine = together([x], 2026);
    near(assert, mine.total, said.total, 0.02, JSON.stringify(x));
    // Leaving a sale out gains what the review says the sale cost.
    const sale = mine.each[0].moves.find((m) => m.side < 0);
    if (sale) near(assert, -sale.gain, said.trades.find((z) => z.side < 0).score, 0.02);
  }
});
