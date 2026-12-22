// Files made in memory for the tests: price tables, workbooks, encoded text, and ledgers.

import { readFileSync } from 'node:fs';
import { deflateRawSync, gzipSync } from 'node:zlib';
import { Table } from '../../site/static/review/table.js';

export const fixture = (name) => new Uint8Array(readFileSync(new URL(`../fixtures/review/${name}`, import.meta.url))).buffer;
export const text = (s) => new TextEncoder().encode(s).buffer;

export const near = (assert, a, b, by = 1e-6, what = '') => assert.ok(Math.abs(a - b) <= by, `${what} ${a} is not ${b}`);

/** A small seeded generator, so a failing case can be run again. */
export function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** The bytes of a table: `closes` maps a symbol to its close on each grid day as traded, null before the first. */
export function tableBytes({ year = 2025, grid, closes, splits = {}, dividends = {}, spins = {}, fx = {}, index = {}, complete = true }) {
  const names = Object.keys(closes);
  const head = {
    v: 1, year, built: '2026-01-02', scale: 2000, grid, complete, symbols: names.join(' '), splits, dividends, spins, stale: {},
    fx: Object.fromEntries(Object.entries({ HKD: 7.8, CNY: 7.2, ...fx }).map(([c, x]) => [c, Array.isArray(x) ? x : grid.map(() => x)])),
    index: Object.fromEntries(Object.entries({ VOO: grid.map(() => 1), '02800.HK': grid.map(() => 1), ...index }).map(([k, level]) => [k, { days: grid, level }])),
  };
  const [n, g] = [names.length, grid.length];
  const ends = new Float32Array(n * 2);
  const low = new Uint8Array(n * g);
  const high = new Uint8Array(n * g);
  names.forEach((name, i) => {
    const row = closes[name];
    ends[i] = row[0] ?? NaN;
    ends[n + i] = row[g - 1] ?? NaN;
    let before = null;
    row.forEach((c, j) => {
      const q = c == null ? null : Math.round(Math.log(c) * 2000);
      const code = q === null ? -32768 : before === null ? q : q - before;
      low[i * g + j] = code & 255;
      high[i * g + j] = (code >> 8) & 255;
      before = q;
    });
  });
  return new Uint8Array(Buffer.concat([Buffer.from(`${JSON.stringify(head)}\n`), Buffer.from(ends.buffer), low, high]));
}

export const table = (spec) => new Table(tableBytes(spec));
export const zipped = (bytes) => new Uint8Array(gzipSync(bytes)).buffer;

export const QUARTERS = ['2024-12-31', '2025-03-28', '2025-06-27', '2025-09-26', '2025-12-31'];

/** One trade of a ledger, with the parts a test does not care about filled in. */
export function trade(day, key, side, qty, price, more = {}) {
  const hk = key.endsWith('.HK');
  const mult = more.mult ?? 1;
  return {
    day, time: more.time ?? '', key, market: hk ? 'HK' : 'US', code: key.replace('.HK', ''), name: '', option: null, side, qty, price, mult,
    value: qty * price * mult, fee: 0, ccy: hk ? 'HKD' : 'USD', ...more,
  };
}

export const ledger = (trades, more = {}) => ({
  source: 'fills', base: 'HKD', start: null, end: null, trades, opening: null, closing: null, flows: [], moves: [], skipped: [], ...more,
});

function crc32(bytes) {
  let c = ~0;
  for (const b of bytes) {
    c ^= b;
    for (let k = 0; k < 8; k += 1) c = (c >>> 1) ^ (c & 1 ? 0xedb88320 : 0);
  }
  return ~c >>> 0;
}

/** A zip of {path: text}. `stored` leaves the bytes as they are; `streamed` puts the sizes after each entry. */
export function zip(files, { stored = false, streamed = false } = {}) {
  const parts = [];
  const directory = [];
  let at = 0;
  for (const [path, content] of Object.entries(files)) {
    const name = Buffer.from(path);
    const raw = Buffer.from(content);
    const body = stored ? raw : deflateRawSync(raw);
    const crc = crc32(raw);
    const front = Buffer.alloc(30);
    front.writeUInt32LE(0x04034b50, 0);
    front.writeUInt16LE(20, 4);
    front.writeUInt16LE(streamed ? 8 : 0, 6);
    front.writeUInt16LE(stored ? 0 : 8, 8);
    if (!streamed) { front.writeUInt32LE(crc, 14); front.writeUInt32LE(body.length, 18); front.writeUInt32LE(raw.length, 22); }
    front.writeUInt16LE(name.length, 26);
    const back = Buffer.alloc(streamed ? 16 : 0);
    if (streamed) { back.writeUInt32LE(0x08074b50, 0); back.writeUInt32LE(crc, 4); back.writeUInt32LE(body.length, 8); back.writeUInt32LE(raw.length, 12); }
    const entry = Buffer.alloc(46);
    entry.writeUInt32LE(0x02014b50, 0);
    entry.writeUInt16LE(streamed ? 8 : 0, 8);
    entry.writeUInt16LE(stored ? 0 : 8, 10);
    entry.writeUInt32LE(crc, 16);
    entry.writeUInt32LE(body.length, 20);
    entry.writeUInt32LE(raw.length, 24);
    entry.writeUInt16LE(name.length, 28);
    entry.writeUInt32LE(at, 42);
    directory.push(entry, name);
    parts.push(front, name, body, back);
    at += 30 + name.length + body.length + back.length;
  }
  const list = Buffer.concat(directory);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(Object.keys(files).length, 8);
  end.writeUInt16LE(Object.keys(files).length, 10);
  end.writeUInt32LE(list.length, 12);
  end.writeUInt32LE(at, 16);
  return new Uint8Array(Buffer.concat([...parts, list, end])).buffer;
}

const xml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const letter = (i) => (i >= 26 ? letter(Math.floor(i / 26) - 1) : '') + String.fromCharCode(65 + (i % 26));

export const RELS = (n) => `<Relationships>${Array.from({ length: n }, (_, i) => `<Relationship Id="rId${i + 1}" Target="worksheets/sheet${i + 1}.xml"/>`).join('')}</Relationships>`;
export const BOOK = (names, more = '') => `<?xml version="1.0"?><workbook xmlns:r="r">${more}<sheets>${names.map((n, i) => `<sheet name="${xml(n)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join('')}</sheets></workbook>`;

/** A workbook of text cells from [[name, rows]]; an empty cell is left out of the file. */
export function workbook(sheets, options) {
  const files = { 'xl/workbook.xml': BOOK(sheets.map(([n]) => n)), 'xl/_rels/workbook.xml.rels': RELS(sheets.length) };
  sheets.forEach(([, rows], s) => {
    const body = rows.map((r, i) => `<row r="${i + 1}">${r.map((c, j) => (c === '' ? '' : `<c r="${letter(j)}${i + 1}" t="inlineStr"><is><t>${xml(c)}</t></is></c>`)).join('')}</row>`).join('');
    files[`xl/worksheets/sheet${s + 1}.xml`] = `<worksheet><sheetData>${body}</sheetData></worksheet>`;
  });
  return zip(files, options);
}

/** Text in a legacy Chinese encoding, by turning the decoder round. */
export function encode(s, label) {
  const decoder = new TextDecoder(label);
  const map = new Map();
  for (let a = 0x81; a < 0xff; a += 1) for (let b = 0x40; b < 0xff; b += 1) {
    const c = decoder.decode(new Uint8Array([a, b]));
    if ([...c].length === 1 && !map.has(c)) map.set(c, [a, b]);
  }
  return new Uint8Array([...s].flatMap((c) => (c.charCodeAt(0) < 128 ? [c.charCodeAt(0)] : map.get(c)))).buffer;
}
