import assert from 'node:assert/strict';
import { test } from 'node:test';
import { fromSerial, readXlsx } from '../../site/static/review/xlsx.js';
import { BOOK, fixture, RELS, text, workbook, zip } from './helpers.mjs';

const rows = [['成交时间', '代码', ''], [], ['a & b <c> "d"', '', '700']];
const kept = [['成交时间', '代码'], [], ['a & b <c> "d"', '', '700']];

for (const options of [{}, { stored: true }, { streamed: true }, { stored: true, streamed: true }]) {
  test(`a workbook reads back, ${JSON.stringify(options)}`, async () => {
    assert.deepEqual(await readXlsx(workbook([['证券-交易流水', rows], ['B & C', [['x']]]], options)), [
      { name: '证券-交易流水', rows: kept }, { name: 'B & C', rows: [['x']] },
    ]);
  });
}

test('shared strings, numbers, dates, booleans and formulas come out as text', async () => {
  const sheet = '<x:worksheet xmlns:x="m"><x:sheetData><!-- a > b --><x:row>'
    + '<x:c t="s"><x:v>0</x:v></x:c><x:c t="s"><x:v>1</x:v></x:c><x:c><x:v>417.0</x:v></x:c><x:c><x:v>1.2000000000000002E-2</x:v></x:c>'
    + '<x:c r="G1" s="1"><x:v>45672</x:v></x:c><x:c s="2"><x:v>45672.439120370371</x:v></x:c><x:c s="3"><x:v>1234.5</x:v></x:c>'
    + '<x:c t="str"><x:f>A1&amp;"&lt;"</x:f><x:v>built</x:v></x:c><x:c t="b"><x:v>1</x:v></x:c><x:c s="1"/></x:row></x:sheetData></x:worksheet>';
  const [got] = await readXlsx(zip({
    'xl/workbook.xml': BOOK(['S']),
    'xl/_rels/workbook.xml.rels': RELS(1).replace('Target="worksheets', 'Target="/xl/worksheets'),
    'xl/sharedStrings.xml': '<sst><si><r><t>腾讯</t></r><r><t xml:space="preserve"> 控股</t></r><rPh><t>no</t></rPh></si><si><t>&#x4E70;&#20837; &gt;<![CDATA[ <1>]]></t></si></sst>',
    'xl/styles.xml': '<styleSheet><numFmts><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd hh:mm:ss"/><numFmt numFmtId="165" formatCode="[Red]#,##0.00&quot;days&quot;"/></numFmts>'
      + '<cellStyleXfs><xf numFmtId="14"/></cellStyleXfs><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="164"/><xf numFmtId="165"/></cellXfs></styleSheet>',
    'xl/worksheets/sheet1.xml': sheet,
  }));
  assert.deepEqual(got.rows, [['腾讯 控股', '买入 > <1>', '417', '0.012000000000000002', '', '', '2025-01-15', '2025-01-15 10:32:20', '1234.5', 'built', '1', '']]);
});

test('Excel day counts', () => {
  assert.equal(fromSerial(45658), '2025-01-01');
  assert.equal(fromSerial(45658.5), '2025-01-01 12:00:00');
  assert.equal(fromSerial(0.25), '06:00:00');
  assert.equal(fromSerial(44196, true), '2025-01-01');
});

test('files that are not a workbook say so', async () => {
  const old = new Uint8Array(1024);
  old.set([0xd0, 0xcf, 0x11, 0xe0]);
  await assert.rejects(readXlsx(old.buffer), { code: 'xls' });
  const locked = Buffer.concat([Buffer.from(old), Buffer.from('EncryptedPackage', 'utf16le')]);
  await assert.rejects(readXlsx(new Uint8Array(locked).buffer), { code: 'password' });
  await assert.rejects(readXlsx(text('a,b,c')), { code: 'xlsx' });
  await assert.rejects(readXlsx(zip({ 'word/document.xml': '<w/>' })), { code: 'xlsx' });
  await assert.rejects(readXlsx(fixture('futu-annual-2025.xlsx').slice(0, 9000)), { code: 'xlsx' });
});

test('ten thousand trades read quickly', async () => {
  const head = Array.from({ length: 14 }, (_, i) => `c${i}`);
  const file = workbook([['S', Array.from({ length: 10000 }, (_, i) => head.map((c) => `${c}-${i}`))]]);
  const from = performance.now();
  const [{ rows: got }] = await readXlsx(file);
  assert.equal(got[9999][13], 'c13-9999');
  assert.ok(performance.now() - from < 4000);
});
