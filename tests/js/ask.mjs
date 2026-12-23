// What the page works out for stocks somebody asks about, as JSON, to compare with Python:
//   node tests/js/ask.mjs odds.json KEY,KEY... prices-YEAR.bin [prices-YEAR.bin]

import { readFileSync } from 'node:fs';
import { moved, oddsOf } from '../../site/static/home/odds.js';
import { readTable } from '../../site/static/review/table.js';

const [odds, keys, ...files] = process.argv.slice(2);
const data = JSON.parse(readFileSync(odds, 'utf8'));
const tables = [];
for (const f of files) tables.push(await readTable(new Uint8Array(readFileSync(f)).buffer));
console.log(JSON.stringify(Object.fromEntries(keys.split(',').map((key) => {
  const move = moved(tables, key);
  return [key, { move, odds: move == null ? null : oddsOf(data, key, move) }];
}))));
