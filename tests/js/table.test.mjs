import assert from 'node:assert/strict';
import { test } from 'node:test';
import { readTable, Table } from '../../site/static/review/table.js';
import { fixture, near, random, table, tableBytes, text, zipped } from './helpers.mjs';

const grid = ['2024-12-31', '2025-01-03', '2025-01-10', '2025-12-31'];

test('closes, splits, dividends and rates come back as written', async () => {
  const t = await readTable(zipped(tableBytes({
    grid, closes: { AAPL: [250, 0.0123, 9000, 260], '00700.HK': [null, null, 400, 599] },
    splits: { AAPL: [['2025-01-02', 4]] }, dividends: { AAPL: [['2025-02-10', 0.25]] }, fx: { HKD: [7.76, 7.77, 7.78, 7.79] },
  })));
  t.closes('AAPL').forEach((c, i) => near(assert, c / [250, 0.0123, 9000, 260][i], 1, 3e-4));
  assert.deepEqual([...t.closes('00700.HK')].map(Number.isNaN), [true, true, false, false]);
  assert.equal(t.last('00700.HK'), 599);
  assert.ok(Number.isNaN(t.first('00700.HK')) && Number.isNaN(t.last('MSFT')) && !t.has('MSFT') && t.has('AAPL'));
  assert.deepEqual([t.splits('AAPL'), t.splits('MSFT'), t.dividends('AAPL')], [[['2025-01-02', 4]], [], [['2025-02-10', 0.25]]]);
  assert.deepEqual([t.rate('HKD', 0), t.rate('USD', 0), t.rate('CNH', 3)], [7.76, 1, 7.2]);
  assert.ok(Number.isNaN(t.rate('KRW', 0)));
  assert.deepEqual([t.start, t.end, t.year, t.complete], ['2024-12-31', '2025-12-31', 2025, true]);
});

test('the closes at both ends are the decimals that were stored', () => {
  const ends = [95.35, 0.0123, 1234.56, 754800, 187.7, 0.1, 81234.5, 16777217];
  const t = table({ grid, closes: Object.fromEntries(ends.map((x, i) => [`S${i}`, [x, 1, 1, x]])) });
  ends.forEach((x, i) => {
    const got = t.last(`S${i}`);
    assert.equal(Math.fround(got), Math.fround(x));
    if (x < 1e7) assert.equal(got, x);
    assert.deepEqual([t.first(`S${i}`), t.closes(`S${i}`)[0], t.closes(`S${i}`)[3]], [got, got, got]);
  });
});

test('the nearest grid day and the index level of a day', () => {
  const t = table({ grid, closes: { A: [1, 1, 1, 1] }, index: { VOO: [1, 1.1, 1.2, 1.5] } });
  assert.deepEqual(['2025-01-01', '2025-01-02', '2025-01-06', '2025-01-07', '2030-01-01'].map((d) => t.nearest(d)), [0, 1, 1, 2, 3]);
  assert.equal(t.nearest('2025-01-03', (j) => j > 1), 2);
  assert.deepEqual([t.level('VOO', '2025-01-03'), t.level('VOO', '2025-01-09'), t.level('VOO', '2026-06-01')], [1.1, 1.1, 1.5]);
  assert.ok(Number.isNaN(t.level('VOO', '2024-12-30')) && Number.isNaN(t.level('QQQ', '2025-01-03')));
});

test('the shared fixture opens', async () => {
  const t = await readTable(fixture('prices-2025.bin'));
  assert.equal(t.last('01211.HK'), 95.35);
  assert.equal(t.symbols.length, 18);
  assert.deepEqual(t.splits('01211.HK'), [['2025-06-10', 3]]);
});

test('sixteen thousand symbols open in well under 150 ms', () => {
  const next = random(1);
  const weeks = Array.from({ length: 54 }, (_, i) => new Date(Date.UTC(2024, 11, 31) + i * 6.9 * 864e5).toISOString().slice(0, 10));
  const closes = {};
  for (let i = 0; i < 16000; i += 1) closes[`S${i}`] = weeks.map(() => 1 + 100 * next());
  const bytes = tableBytes({ grid: weeks, closes });
  const from = performance.now();
  const t = new Table(bytes);
  near(assert, t.closes('S15999')[53] / t.last('S15999'), 1, 3e-4);
  assert.ok(performance.now() - from < 150, `${performance.now() - from} ms`);
});

test('something else is refused', async () => {
  await assert.rejects(readTable(text('hello\nworld')), { code: 'table' });
  await assert.rejects(readTable(zipped(tableBytes({ grid, closes: { A: [1, 1, 1, 1] } }).slice(0, -3))), { code: 'table' });
  await assert.rejects(readTable(new Uint8Array([0x1f, 0x8b, 1, 2, 3]).buffer), { code: 'table' });
});
