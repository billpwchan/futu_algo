// The Report of one file as JSON, to compare with the Python implementation:
//   node tests/js/report.mjs FILE prices-YEAR.bin [YEAR]

import { readFileSync } from 'node:fs';
import { basename } from 'node:path';
import { readFile } from '../../site/static/review/readers.js';
import { review } from '../../site/static/review/review.js';
import { readTable } from '../../site/static/review/table.js';

const [file, prices, year] = process.argv.slice(2);
if (!prices) {
  console.error('usage: node tests/js/report.mjs FILE prices-YEAR.bin [YEAR]');
  process.exit(2);
}
const bytes = (path) => new Uint8Array(readFileSync(path)).buffer;
try {
  const table = await readTable(bytes(prices));
  const ledger = await readFile(basename(file), bytes(file));
  console.log(JSON.stringify(review(ledger, table, year ? { year: Number(year) } : {}), null, 1));
} catch (e) {
  console.error(`${e.code ?? e.name}: ${e.detail ?? e.message}`);
  process.exit(1);
}
