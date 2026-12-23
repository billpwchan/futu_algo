import assert from 'node:assert/strict';
import { test } from 'node:test';
import { instrument, readFile, when } from '../../site/static/review/readers.js';
import { review } from '../../site/static/review/review.js';
import { readTable } from '../../site/static/review/table.js';
import { encode, fixture, near, text, workbook } from './helpers.mjs';

const FILES = ['futu-annual-2025.xlsx', 'ibkr-activity-2025.csv', 'futu-fills-2025.csv'];
const read = (s) => readFile('file', typeof s === 'string' ? text(s) : s);
const brief = (l) => l.trades.map((t) => `${t.day} ${t.time} ${t.side > 0 ? '+' : '-'}${t.qty} ${t.key} @${t.price} =${t.value}${t.ccy}`);
const why = (l) => l.skipped.map((s) => s.why);

// ------------------------------------------------------------------ the three shared files

test('one account in three formats gives one report', async () => {
  const table = await readTable(fixture('prices-2025.bin'));
  const ledgers = await Promise.all(FILES.map((f) => readFile(f, fixture(f))));
  assert.deepEqual(ledgers.map((l) => [l.source, l.base, l.trades.length, l.skipped.length]), [
    ['futu-annual', 'HKD', 56, 0], ['ibkr', 'HKD', 56, 0], ['fills', 'HKD', 56, 0],
  ]);
  const bare = (l) => l.trades.map(({ name, order, items, ...t }) => t);
  assert.deepEqual(bare(ledgers[1]), bare(ledgers[0]));
  assert.deepEqual(bare(ledgers[2]), bare(ledgers[0]));
  const [a, b, c] = ledgers.map((l) => review(l, table));
  for (const r of [b, c]) {
    near(assert, r.total, a.total);
    for (const k of Object.keys(a.parts)) near(assert, r.parts[k], a.parts[k], 1e-6, k);
    r.curve.forEach(([day, x], i) => { assert.equal(day, a.curve[i][0]); near(assert, x, a.curve[i][1], 1e-6, day); });
    assert.deepEqual(r.trades.map((t) => [t.day, t.key, t.side, t.qty]), a.trades.map((t) => [t.day, t.key, t.side, t.qty]));
    assert.deepEqual([r.counts, r.warnings, r.right], [a.counts, [], a.right]);
  }
  for (const k of ['open', 'close', 'external', 'profit', 'nothing', 'other', 'capital']) near(assert, b.account[k], a.account[k], 1, k);
  // What is left over is the year's interest less the handling charges on dividends.
  const other = ledgers[0].flows.filter((f) => f.kind === 'interest' || f.kind === 'other');
  const fx = table.rate('HKD', table.grid.length - 1);
  near(assert, a.account.other, other.reduce((s, f) => s + f.amount * (f.ccy === 'USD' ? fx : 1), 0), 0.1);
  assert.equal(c.account, null);
});

test('the statements agree on what was held, paid in and paid out', async () => {
  const [a, b] = await Promise.all(FILES.slice(0, 2).map((f) => readFile(f, fixture(f))));
  for (const side of ['opening', 'closing']) {
    assert.deepEqual(b[side].cash, a[side].cash);
    const held = (l) => Object.fromEntries(l[side].positions.map((p) => [p.key, [p.qty, p.price, Math.round(p.value * 100), p.ccy]]));
    assert.deepEqual(held(b), held(a));
  }
  const sums = (l) => Object.fromEntries(['external', 'dividend', 'tax', 'interest', 'other'].map((k) => [k, Math.round(l.flows.filter((f) => f.kind === k).reduce((s, f) => s + f.amount * 100, 0))]));
  assert.deepEqual(sums(b), sums(a));
  const keys = (l) => l.flows.filter((f) => f.kind === 'dividend').map((f) => `${f.day} ${f.key}`).sort();
  assert.deepEqual(keys(b), keys(a));
  assert.deepEqual(a.moves.map((m) => [m.kind, m.key, m.qty]), [['expiry', 'NVDA 250516 P 95', 1], ['expiry', 'NVDA 250829 C 185', -2]]);
});

test('no name or account number is kept', async () => {
  for (const f of FILES) {
    const all = JSON.stringify(await readFile(f, fixture(f)));
    for (const secret of ['示例', '10000001', '1000000000000001', '保证金']) assert.ok(!all.includes(secret), `${f} ${secret}`);
  }
});

// ------------------------------------------------------------------ names and dates

test('one stock written many ways', () => {
  const key = (raw, more) => instrument(raw, more)?.key;
  for (const s of ['700', '00700', '0700.HK', 'HK.00700', 'HK:700', '700 HK', '00700(腾讯控股)', '00700 腾讯控股']) assert.equal(key(s), '00700.HK', s);
  assert.equal(instrument('00700 腾讯控股').name, '腾讯控股');
  assert.equal(instrument('00700(腾讯控股)').name, '腾讯控股');
  for (const s of ['AAPL', 'US.AAPL', 'AAPL.US', 'aapl', 'NASDAQ:AAPL', 'AAPL(苹果)']) assert.equal(key(s, { ccy: 'USD' }), 'AAPL', s);
  for (const s of ['BRK B', 'BRK.B', 'BRK/B', 'BRK-B', 'US.BRK.B']) assert.equal(key(s), 'BRK.B', s);
  assert.equal(instrument('80700', { market: 'SEHK', ccy: 'CNY' }).market, 'HK');
  for (const [s, more] of [['600519', { ccy: 'CNY' }], ['SAP', { ccy: 'EUR' }], ['D05', { market: 'SGX', ccy: 'SGD' }], ['7203', { market: 'JP', ccy: 'JPY' }], ['CSPX', { market: 'LSEETF', ccy: 'USD' }]]) {
    assert.equal(instrument(s, more).market, null, s);
  }
  for (const s of ['', '合计', '-', '腾讯']) assert.equal(instrument(s), null, s);
});

test('one option written many ways', () => {
  const us = ['AAPL250117C00200000', 'US.AAPL250117C200000', 'AAPL  250117C00200000', 'AAPL 17JAN25 200 C', 'AAPL 01/17/2025 200.00 C', 'AAPL 1/17/2025 Call $200.00',
    'AAPL 20250117 200.0 CALL', 'AAPL 250117 C 200', '-AAPL250117C200'];
  for (const s of us) {
    const k = instrument(s);
    assert.deepEqual([k?.key, k?.market, k?.option], ['AAPL 250117 C 200', 'US', { root: 'AAPL', expiry: '2025-01-17', right: 'C', strike: 200 }], s);
  }
  const hk = instrument('TCH250128C400000', { market: 'SEHK', ccy: 'HKD' });
  assert.deepEqual([hk.key, hk.market, hk.option.strike], ['TCH 250128 C 400', 'HK', 400]);
  assert.equal(instrument('SPXW251231P05912500').key, 'SPXW 251231 P 5912.5');
  assert.equal(instrument('TSLA1250321C00300000').option.root, 'TSLA1');
  assert.equal(instrument('BRK B 17JAN25 400 C').key, 'BRK.B 250117 C 400');
});

test('dates are read as written', () => {
  const cases = {
    '2025-01-15 10:32:10': '2025-01-15 10:32:10', '2025/1/5 9:05': '2025-01-05 09:05:00', 20250115: '2025-01-15 ', '20250115;103210': '2025-01-15 10:32:10',
    'Jun 8, 2026 06:51:04 ET': '2026-06-08 06:51:04', 'Jan 2 2026': '2026-01-02 ', '2025-01-15, 10:32:10': '2025-01-15 10:32:10', '01/17/2025 10:30:00 PM EST': '2025-01-17 22:30:00',
    '17/01/2025': '2025-01-17 ', '15-Jan-25': '2025-01-15 ', '2025年3月2日 下午2:05:06': '2025-03-02 14:05:06', 45672.5: '2025-01-15 12:00:00', '12:05:00 AM': null, '2025-13-01': null, '-': null,
  };
  for (const [s, want] of Object.entries(cases)) {
    const got = when(s);
    assert.equal(got && `${got.day} ${got.time}`, want, s);
  }
  assert.equal(when('03/02/2026', true).day, '2026-02-03');
});

// ------------------------------------------------------------------ Futu annual statement

const TRADES = ['成交时间', '账户名称', '账户号码', '品类', '代码名称', '交易所/市场', '方向', '交收日期', '币种', '数量/面值', '价格', '成交金额', '总费用', '变动金额'];
const POSITIONS = ['时期类型', '日期', '品类', '账户名称', '账户号码', '代码名称', '交易所/市场', '币种', '数量/面值', '价格', '乘数', '应计利息', '市值'];
const row = (time, asset, code, market, side, ccy, qty, price, amount, fee, account = '1') => [time, '甲', account, asset, code, market, side, '-', ccy, qty, price, amount, fee, ''];

test('an annual statement: forced sales, funds, several accounts, one bad row', async () => {
  const l = await read(workbook([
    ['账户信息', [['姓名', '牛牛号', '账户号码', '账户名称', '年份'], ['某人', '7', '1', '甲', '2025']]],
    ['证券-持仓总览', [POSITIONS,
      ['期初', '20241231', '证券', '甲', '1', '00700(腾讯控股)', 'SEHK', 'HKD', '1,000', '417.000', '1', '-', '417,000.00'],
      ['期初', '20241231', '证券', '乙', '2', '700', 'SEHK', 'HKD', '200', '417.000', '1', '-', '83,400.00'],
      ['期初', '20241231', '基金', '甲', '1', 'HK0000584737', '-', 'USD', '123.45', '1.05', '1', '-', '129.62'],
      ['期初', '20241231', '期权', '甲', '1', 'TCH250128C400000', 'SEHK', 'HKD', '1', '20', '100', '-', '-2,000.00'],
      ['期末', '20251231', '证券', '甲', '1', '00700', 'SEHK', 'HKD', '1000', '599', '1', '-', '599000']]],
    ['证券-资金总览', [['时期类型', '日期', '账户名称', '账户号码', '币种', '金额'], ['期初', '20241231', '甲', '1', 'HKD', '100.00'], ['期初', '20241231', '乙', '2', 'HKD', '-30.00'], ['期末', '20251231', '甲', '1', 'CNH', '5.00']]],
    ['证券-交易流水', [TRADES,
      row('2025-03-04 10:00:00', '证券', '00700', 'SEHK', '卖出平仓', 'HKD', '200', '500', '100,000.00', '150.5', '2'),
      row('2025-03-03 10:00:00', '期权', 'TCH250328C500000', 'SEHK', '*买入平仓', 'HKD', '2', '8.5', '-1,700.00', '20'),
      row('2025-03-03 09:59:00', '证券', 'BRK.B', 'US', '卖空', 'USD', '10', '480', '4800', '-'),
      row('2025-03-05 00:00:00', '基金', 'HK0000584737', '-', '申购', 'USD', '100', '1.05', '-105', '0'),
      row('2025-03-05 10:00:00', '证券', '00700', 'SEHK', '买入开仓', 'HKD', '', '500', '', '0'),
      row('bad', '证券', '00700', 'SEHK', '买入开仓', 'HKD', '1', '500', '-500', '0')]],
    ['证券-资产进出', [['日期', '账户名称', '账户号码', '类型', '代码名称', '交易所/市场', '方向', '数量', '备注'],
      ['20250328', '甲', '1', '公司行动', 'TCH250328C500000', 'SEHK', 'Out', '2', 'Opt ASS-HK-TCH250328C500000-20250328'], ['20250401', '甲', '1', '激励授予', 'FUTU', 'US', 'In', '10', ''],
      ['20250402', '甲', '1', 'IPO', '02097', 'SEHK', 'In', '100', 'IPO Allotment'], ['20250403', '甲', '1', '转仓', '00005', 'SEHK', 'Out', '400', 'TO CHAN 123'], ['20250610', '甲', '1', '公司行动', '01211', 'SEHK', 'In', '1000', 'Stock Split']]],
    ['证券-资金进出', [['日期', '账户名称', '账户号码', '类型', '方向', '币种', '变动金额', '备注'],
      ['20250102', '甲', '1', '出入金', 'Out', 'HKD', '5000', 'FPS CHAN TAI MAN'], ['20250102', '甲', '1', '出入金', 'In', 'HKD', '700', 'TRANSFER FROM ACCOUNT 1002'], ['20250103', '甲', '1', '公司行动', 'In', 'HKD', '100', 'F/D-HKD0.1/SH <SEHK 1398 ICBC> 1000 shares'],
      ['20250103', '甲', '1', '公司行动', 'Out', 'HKD', '-30', 'Scrip Charge <SEHK 1398 ICBC>'], ['20250104', '甲', '1', '公司行动', 'In', 'USD', '77', 'MRK 100.00000000 SHARES DIVIDENDS 0.77 USD PER SHARE'],
      ['20250104', '甲', '1', '公司行动', 'Out', 'USD', '7.7', 'MRK 100.00000000 SHARES WITHHOLDING TAX -0.077 USD PER SHARE - TAX'], ['20250105', '甲', '1', '证券月度利息扣除', 'Out', 'HKD', '-12', ''], ['20250106', '甲', '1', '基金申购', 'Out', 'USD', '-105', 'Fund Subscription'],
      ['20250107', '甲', '1', 'IPO', 'Out', 'HKD', '-3000', '02097'], ['20250108', '甲', '1', '公司行动', 'Out', 'USD', '-2', 'BABA 100.0 SHARES ADR FEE']]],
  ]));
  assert.deepEqual(brief(l), [
    '2025-03-03 09:59:00 -10 BRK.B @480 =4800USD', '2025-03-03 10:00:00 +2 TCH 250328 C 500 @8.5 =1700HKD', '2025-03-04 10:00:00 -200 00700.HK @500 =100000HKD',
  ]);
  assert.deepEqual(l.trades.map((t) => [t.mult, t.fee, t.market]), [[1, null, 'US'], [100, 20, 'HK'], [1, 150.5, 'HK']]);
  assert.deepEqual(l.skipped, [{ where: '证券-交易流水', row: 6, why: 'number' }, { where: '证券-交易流水', row: 7, why: 'date' }]);
  assert.deepEqual([l.start, l.end, l.base], ['2024-12-31', '2025-12-31', 'HKD']);
  assert.deepEqual(l.opening.cash, { HKD: 70 });
  assert.deepEqual(l.closing.cash, { CNY: 5 });
  assert.deepEqual(l.opening.positions.map((p) => [p.key, p.qty, p.value, p.mult, p.fund]), [
    ['00700.HK', 1200, 500400, 1, false], ['HK0000584737', 123.45, 129.62, 1, true], ['TCH 250128 C 400', -1, -2000, 100, false],
  ]);
  assert.deepEqual(l.moves.map((m) => [m.kind, m.key, m.qty, m.note]), [
    ['expiry', 'TCH 250328 C 500', -2, 'Opt ASS-HK-TCH250328C500000-20250328'], ['external', 'FUTU', 10, ''], ['ipo', '02097.HK', 100, 'IPO Allotment'], ['external', '00005.HK', -400, ''], ['corporate', '01211.HK', 1000, 'Stock Split'],
  ]);
  assert.deepEqual(l.flows.map((f) => [f.kind, f.amount, f.ccy, f.key]), [
    ['external', -5000, 'HKD', null], ['other', 700, 'HKD', null], ['dividend', 100, 'HKD', '01398.HK'], ['other', -30, 'HKD', '01398.HK'], ['dividend', 77, 'USD', 'MRK'], ['tax', -7.7, 'USD', 'MRK'],
    ['interest', -12, 'HKD', null], ['other', -105, 'USD', null], ['other', -3000, 'HKD', null], ['other', -2, 'USD', 'BABA'],
  ]);
  assert.ok(!/CHAN|1002/.test(JSON.stringify(l)));
});

test('an annual statement in Traditional characters', async () => {
  const l = await read(workbook([['證券-交易流水', [
    ['成交時間', '賬戶名稱', '賬戶號碼', '品類', '代碼名稱', '交易所/市場', '方向', '交收日期', '幣種', '數量/面值', '價格', '成交金額', '總費用', '變動金額'],
    row('2025-03-03 10:00:00', '證券', '00700', 'SEHK', '買入開倉', 'HKD', '100', '500', '-50000', '80'), row('2025-03-04 10:00:00', '期權', 'AAPL250620P00200000', 'US', '賣出開倉', 'USD', '1', '3', '300', '2.64'),
  ]]]));
  assert.deepEqual(brief(l), ['2025-03-03 10:00:00 +100 00700.HK @500 =50000HKD', '2025-03-04 10:00:00 -1 AAPL 250620 P 200 @3 =300USD']);
  assert.equal(l.opening, null);
});

// ------------------------------------------------------------------ IBKR activity statement

test('an IBKR statement: transfers, a held option, base-only cash, currencies and other assets', async () => {
  const l = await read([
    'Statement,Header,Field Name,Field Value', 'Statement,Data,Period,"January 1, 2025 - December 31, 2025"',
    'Account Information,Header,Field Name,Field Value', 'Account Information,Data,Name,Jane Roe', 'Account Information,Data,Account,U7654321', 'Account Information,Data,Base Currency,USD',
    'Mark-to-Market Performance Summary,Header,Asset Category,Symbol,Prior Quantity,Current Quantity,Prior Price,Current Price',
    'Mark-to-Market Performance Summary,Data,Stocks,700,"1,000",0,417,599', 'Mark-to-Market Performance Summary,Data,Stocks,BRK B,0,3,--,500',
    'Mark-to-Market Performance Summary,Data,Equity and Index Options,AAPL 20JUN25 200 C,2,0,8.5,0', 'Mark-to-Market Performance Summary,Data,Stocks,SAP,5,5,200,210',
    'Mark-to-Market Performance Summary,Data,Forex,HKD,10,0,0.13,0.13', 'Mark-to-Market Performance Summary,Data,Total,,,,,',
    'Cash Report,Header,Currency Summary,Currency,Total,Securities,Futures', 'Cash Report,Data,Starting Cash,Base Currency Summary,1000,1000,0', 'Cash Report,Data,Ending Cash,Base Currency Summary,"2,500.5",2500.5,0', 'Cash Report,Data,Ending Settled Cash,Base Currency Summary,9,9,0',
    'Open Positions,Header,DataDiscriminator,Asset Category,Currency,Symbol,Open,Quantity,Mult,Cost Price,Cost Basis,Close Price,Value,Unrealized P/L,Code',
    'Open Positions,Data,Summary,Stocks,USD,BRK B,-,3,1,400,1200,500,1500,0,', 'Open Positions,Data,Lot,Stocks,USD,BRK B,2025-02-03,3,,400,1200,500,1500,0,', 'Open Positions,Data,Summary,Stocks,EUR,SAP,-,5,1,1,1,210,1050,0,', 'Open Positions,Total,,Stocks,USD,,,,,,1200,,1500,0,',
    'Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Basis,Realized P/L,MTM P/L,Code',
    'Trades,Data,Order,Stocks - Held with Interactive Brokers (U.K.) Limited,HKD,700,"2025-02-03, 10:00:00","-1,000",500,500,"500,000",-540.5,0,0,0,C', 'Trades,Data,Trade,Stocks,HKD,700,"2025-02-03, 10:00:00",-1000,500,500,500000,-540.5,0,0,0,C',
    'Trades,Data,Order,Stocks,USD,BRK B,"2025-02-03, 11:00:00",3,400,400,-1200,0.2,0,0,0,O', 'Trades,SubTotal,,Stocks,USD,BRK B,,3,,,-1200,0,0,0,0,', 'Trades,Data,Order,Equity and Index Options,USD,AAPL 20JUN25 200 C,"2025-06-20, 16:20:00",-2,0,0,0,0,1700,-1700,0,C;Ep', 'Trades,Data,Order,Futures,USD,ESM5,"2025-02-03, 11:00:00",1,6000,6000,-300000,-2,0,0,0,O',
    'Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,,Proceeds,Comm in USD,,,MTM in USD,Code',
    'Trades,Data,Order,Forex,HKD,USD.HKD,"2025-02-04, 10:00:00",100,7.78,,-778,-2,,,0,', 'Trades,Data,Order,Forex,HKD,USD.HKD,"2025-02-05, 10:00:00",100,7.78,,-778,-2,,,0,',
    'Transfers,Header,Asset Category,Currency,Symbol,Date,Type,Direction,Xfer Company,Xfer Account,Qty,Xfer Price,Market Value,Realized P/L,Cash Amount,Code',
    'Transfers,Data,Stocks,USD,NVDA,2025-02-26,FOP,In,--,U7654321,110,--,"13,929.30",0.00,0.00,', 'Transfers,Data,Stocks,USD,MSFT,2025-06-01,ACATS,Out,--,9,100,--,"1,000.00",0.00,0.00,', 'Transfers,Data,Cash,USD,,2025-06-01,ACATS,In,--,9,,,,,500.00,', 'Transfers,Data,Total,,,,,,,,,,1000,0,0,',
    'Deposits & Withdrawals,Header,Currency,Settle Date,Description,Amount', 'Deposits & Withdrawals,Data,USD,"2025-03-15, 12:00:00",Disbursement Initiated by Jane Roe,"-1,500"', 'Deposits & Withdrawals,Data,Total in USD,,,-1500',
    'Withholding Tax,Header,Currency,Date,Description,Amount,Code', 'Withholding Tax,Data,USD,2025-05-16,"AAPL (US0378331005) Cash Dividend USD 0.25 per Share - US Tax",-0.38,',
    'Corporate Actions,Header,Asset Category,Currency,Report Date,Date/Time,Description,Quantity,Proceeds,Value,Realized P/L,Code', 'Corporate Actions,Data,Stocks,USD,2025-11-17,"2025-11-14, 20:25:00","NFLX(US64110L1061) Split 10 for 1 (NFLX, NETFLIX INC, US64110L1061)",90,0,0,0,', 'Corporate Actions,Data,Total,,,,,,0,0,0,',
    'Financial Instrument Information,Header,Asset Category,Symbol,Description,Conid,Security ID,Underlying,Listing Exch,Multiplier,Type,Code', 'Financial Instrument Information,Data,Stocks,SAP,SAP SE,1,DE1,SAP,IBIS,1,COMMON,',
    'Financial Instrument Information,Header,Asset Category,Symbol,Description,Conid,Underlying,Listing Exch,Multiplier,Expiry,Delivery Month,Type,Strike,Code', 'Financial Instrument Information,Data,Equity and Index Options,AAPL 20JUN25 200 C,AAPL 20JUN25 200 C,2,AAPL,CBOE,100,2025-06-20,2025-06,C,200,',
  ].join('\n'));
  assert.deepEqual(brief(l), ['2025-02-03 10:00:00 -1000 00700.HK @500 =500000HKD', '2025-02-03 11:00:00 +3 BRK.B @400 =1200USD']);
  assert.deepEqual(l.trades.map((t) => t.fee), [540.5, 0]);
  assert.deepEqual(why(l), ['asset', 'forex']);
  assert.deepEqual([l.start, l.end, l.base], ['2025-01-01', '2025-12-31', 'USD']);
  assert.deepEqual([l.opening.cash, l.closing.cash], [{ USD: 1000 }, { USD: 2500.5 }]);
  assert.deepEqual(l.opening.positions.map((p) => [p.key, p.qty, p.value, p.ccy]), [['00700.HK', 1000, 417000, 'HKD'], ['AAPL 250620 C 200', 2, 1700, 'USD'], ['SAP.EUR', 5, 1000, 'EUR']]);
  assert.deepEqual(l.closing.positions.map((p) => [p.key, p.qty, p.value]), [['BRK.B', 3, 1500], ['SAP.EUR', 5, 1050]]);
  assert.deepEqual(l.moves.map((m) => [m.kind, m.key, m.qty, m.day]), [['expiry', 'AAPL 250620 C 200', -2, '2025-06-20'], ['external', 'NVDA', 110, '2025-02-26'], ['external', 'MSFT', -100, '2025-06-01'], ['corporate', 'NFLX', 90, '2025-11-14']]);
  assert.deepEqual(l.flows.map((f) => [f.kind, f.amount, f.key]), [['external', -1500, null], ['tax', -0.38, 'AAPL'], ['external', 500, null]]);
  assert.ok(!/Roe|U7654321/.test(JSON.stringify(l)));
});

test('an IBKR statement in another language says so', async () => {
  await assert.rejects(read('报表,Header,域名称,域值\n报表,Data,标题,活动报表\n交易,Header,DataDiscriminator,资产分类\n交易,Data,Order,股票\n'), { code: 'language' });
});

// ------------------------------------------------------------------ tables of fills

test('fills under their order share its fees', async () => {
  const l = await read('Side,Symbol,Name,Status,Fill Qty,Fill Price,Fill Time,Commission,Platform Fees,Stamp Duty,Trading Fees,Transaction Levy,Settlement Fee\n'
    + 'Buy,00700.HK,TENCENT,Filled,,,,3.00,15.00,,,,\n,,,,100,400,2026-03-02 10:00:00,,,40,2.26,1.14,1.68\n,,,,100,401,2026-03-02 10:01:00,,,41,2.27,1.14,1.68\n'
    + 'Sell,00700.HK,TENCENT,Filled,200,420,2026-04-01 11:00:00,25.20,15.00,84,4.75,2.39,3.53\nBuy,AAPL,APPLE,Filled,10,200,2026-04-02 22:00:00,1,1,,,,\nSell,00005,HSBC,Cancelled,,,,,,,,,\n');
  assert.deepEqual(l.trades.map((t) => [t.key, t.qty]), [['00700.HK', 100], ['00700.HK', 100], ['00700.HK', 200], ['AAPL', 10]]);
  near(assert, l.trades[0].items.broker + l.trades[1].items.broker, 18);
  assert.equal(l.trades[0].items.stamp, 40);
  near(assert, l.trades[2].fee, 134.87);
  assert.equal(l.trades[3].fee, 2);
  assert.deepEqual(why(l), ['cancelled']);
});

test('moomoo\'s export: the first fill sits on the order\'s own row', async () => {
  const head = '"Side","Symbol","Name","Order Price","Order Qty","Order Amount","Status","Filled@Avg Price","Order Time","Order Type","Markets","Currency","Fill Qty","Fill Price","Fill Amount","Fill Time","Markets","Currency","Platform Fees","Settlement Fees","SEC Fees","Trading Activity Fees","Total"';
  const l = await read([head,
    '"Sell","DEVS","DevvStream","0.5589","1,127","629.88","Filled","1,127@0.5589","Jun 9, 2026 07:27:53 ET","Limit","US","USD","1,127","0.5589","629.88","Jun 9, 2026 07:27:53 ET","US","USD","0.99","3.38","0.01","0.22","4.6"',
    '"Buy","SKYQ","Sky Quarry","2.43","183","444.69","Filled","183@2.36454","Jun 8, 2026 04:57:06 ET","Limit","US","USD","83","2.37","196.71","Jun 8, 2026 04:57:06 ET","US","USD","0.99","0.55","","","1.54"',
    '"","","","","","","","","","","","","100","2.36","236.00","Jun 8, 2026 04:57:07 ET","US","USD","","","","",""',
    '"Buy","US.AAPL260717C00200000","AAPL call","2.55","2","510","Filled","2@2.55","Jun 7, 2026 09:30:00 ET","Limit","US","USD","1","2.55","255","Jun 7, 2026 09:30:01 ET","US","USD","1.3","","","","1.3"',
    '"","","","","","","","","","","","","1","2.55","255","Jun 7, 2026 09:30:02 ET","US","USD","","","","",""',
    '"Sell","CHAI","Core AI","4.21","47","197.87","Partially Cancelled","1@4.21","Jun 6, 2026 04:23:34 ET","Limit","US","USD","1","4.21","4.21","Jun 6, 2026 04:23:39 ET","US","USD","0.99","0","0.01","0.01","1.01"',
    '"Sell","TSLA","Tesla","300","5","1500","Filled","5@301.5","Jun 5, 2026 10:00:00 ET","Limit","US","USD","","","","","","","","","","","2"',
    '"Buy","LXEH","Lixiang","3.06","139","425.34","Failed","0@0.00","Jun 5, 2026 06:20:23 ET","Limit","US","USD","","","","","","","","","","",""',
  ].join('\n'));
  assert.deepEqual(brief(l), [
    '2026-06-05 10:00:00 -5 TSLA @301.5 =1507.5USD', '2026-06-06 04:23:39 -1 CHAI @4.21 =4.21USD', '2026-06-07 09:30:01 +1 AAPL 260717 C 200 @2.55 =255USD', '2026-06-07 09:30:02 +1 AAPL 260717 C 200 @2.55 =255USD',
    '2026-06-08 04:57:06 +83 SKYQ @2.37 =196.71USD', '2026-06-08 04:57:07 +100 SKYQ @2.36 =236USD', '2026-06-09 07:27:53 -1127 DEVS @0.5589 =629.88USD',
  ]);
  near(assert, l.trades.reduce((a, t) => a + t.fee, 0), 4.6 + 1.54 + 1.3 + 1.01 + 2);
  assert.deepEqual([l.trades[2].mult, why(l), l.base], [100, ['cancelled'], 'USD']);
});

test('newest first is turned round, same-minute fills included', async () => {
  const head = '方向,代码,名称,成交数量,成交价格,成交金额,成交时间,合计费用,交易状态\n';
  const l = await read(`${head}卖出,00700,腾讯控股,100,410,41000,2026/03/02 14:00:00,60,全部成交\n买入,00700,腾讯控股,100,400,40000,2026/03/02 14:00:00,60,全部成交\n`
    + '卖出,00005,汇丰控股,400,100,40000,2026/03/01 11:00:00,60,部分成交已撤单\n买入,00005,汇丰控股,400,95,38000,2026/02/27 11:00:00,60,全部成交\n买入,00388,香港交易所,0,300,0,2026/02/26 11:00:00,0,已撤单\n');
  assert.deepEqual(l.trades.map((t) => t.side + t.key), ['100005.HK', '-100005.HK', '100700.HK', '-100700.HK']);
  assert.deepEqual(why(l), ['cancelled']);
});

test('Big5, GB18030 and UTF-16 files, and no fee column', async () => {
  const big = '買賣方向,代碼,名稱,成交數量,成交價格,成交金額,成交時間\n買入,00700,騰訊控股,100,400,40000,Jan 2 2026\n';
  const gb = '买卖方向,代码,名称,成交数量,成交价格,成交金额,成交时间\n买入,00700,腾讯控股,100,400,40000,2026-01-02\n';
  for (const [s, label, name] of [[big, 'big5', '騰訊控股'], [gb, 'gb18030', '腾讯控股']]) {
    const [t] = (await read(encode(s, label))).trades;
    assert.deepEqual([t.key, t.name, t.day, t.fee], ['00700.HK', name, '2026-01-02', null]);
  }
  const wide = Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from(gb.replaceAll(',', '\t'), 'utf16le')]);
  assert.equal((await read(new Uint8Array(wide).buffer)).trades.length, 1);
});

test('other brokers\' tables', async () => {
  const cases = [
    // Schwab: the amount already has the fee in it.
    ['"Date","Action","Symbol","Description","Quantity","Price","Fees & Comm","Amount"\n"12/17/2025","Sell to Open","AAPL 01/16/2026 200.00 P","PUT APPLE","1","$3.10","$0.66","$309.34"\n"12/16/2025","Buy","BRK/B","BERKSHIRE","2","$500.00","","-$1,000.00"\n"12/15/2025","Cash Dividend","AAPL","APPLE","","","","$5.00"',
      ['2025-12-16  +2 BRK.B @500 =1000USD', '2025-12-17  -1 AAPL 260116 P 200 @3.1 =310USD'], ['side']],
    // Fidelity, with a title above the header.
    ['Accounts History\n\nRun Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Amount ($),Settlement Date\n03/21/2025,YOU SOLD TESLA INC (TSLA) (Margin),TSLA,TESLA INC,Margin,-10,250.5,1,0.07,2503.93,03/24/2025\n03/20/2025,"YOU BOUGHT TESLA INC (TSLA) (Margin)",TSLA,TESLA INC,Margin,10,240,1,0.02,-2401.02,03/21/2025\n',
      ['2025-03-20  +10 TSLA @240 =2400USD', '2025-03-21  -10 TSLA @250.5 =2505USD'], []],
    // Webull: an order book with what was filled.
    ['Name,Symbol,Side,Status,Filled,Total Qty,Price,Avg Price,Time-in-Force,Placed Time,Filled Time\nApple,AAPL,Buy,Filled,5,5,@201.00,200.5,DAY,01/17/2025 09:30:00 EST,01/17/2025 09:31:00 EST\nApple,AAPL,Sell,Cancelled,0,5,@210.00,,DAY,01/17/2025 09:40:00 EST,\nTesla,TSLA,Short,Filled,3,3,300,300,DAY,01/18/2025 09:40:00 EST,01/18/2025 09:40:01 EST',
      ['2025-01-17 09:31:00 +5 AAPL @200.5 =1002.5USD', '2025-01-18 09:40:01 -3 TSLA @300 =900USD'], ['cancelled']],
    // Robinhood names the contract in the description.
    ['"Activity Date","Process Date","Settle Date","Instrument","Description","Trans Code","Quantity","Price","Amount"\n"1/6/2025","1/6/2025","1/7/2025","AAPL","AAPL 1/17/2025 Call $250.00","BTO","1","$2.50","($250.04)"\n"1/7/2025","1/7/2025","1/8/2025","AAPL","Apple","Sell","1","$245.00","$245.00"',
      ['2025-01-06  +1 AAPL 250117 C 250 @2.5 =250.04USD', '2025-01-07  -1 AAPL @245 =245USD'], []],
    // Signed quantities instead of a side; semicolons; a date and a time column.
    ['Trade Date;Time;Ticker;Quantity;Price;Currency\n15/01/2025;10:00;00700;-100;400;HKD\n14/01/2025;11:00;00700;100;390;HKD',
      ['2025-01-14 11:00:00 +100 00700.HK @390 =39000HKD', '2025-01-15 10:00:00 -100 00700.HK @400 =40000HKD'], []],
    ['Date,Type,Symbol,Quantity,Price\n2025-01-15,Margin,AAPL,-100,200\n2025-01-14,Margin,AAPL,100,190', ['2025-01-14  +100 AAPL @190 =19000USD', '2025-01-15  -100 AAPL @200 =20000USD'], []],
    // Without a side or a sign there is no telling a buy from a sale.
    ['Date,Symbol,Quantity,Price\n2025-01-15,AAPL,100,200', [], ['side']],
    // An order list without a word on what filled: only the filled ones count.
    ['Symbol,Side,Qty,Price,Date,Status\nAAPL,Buy,1,200,2025-01-02,Filled\nAAPL,Buy,1,100,2025-01-02,Cancelled\nAAPL,Buy,1,100,2025-01-02,Working\n???,Buy,1,100,2025-01-02,Filled', ['2025-01-02  +1 AAPL @200 =200USD'], ['cancelled', 'cancelled', 'symbol']],
    ['股票代码,数量,成交价格,买卖方向,结算币种,合计手续费,交易时间\nHK.00700,100,700,OrderSide.Sell,HKD,245.03,2025/1/2 17:00', ['2025-01-02 17:00:00 -100 00700.HK @700 =70000HKD'], []],
    ['Symbol,Side,Quantity,Price,Total,Trade Date\nAAPL,Buy,2,200,400,2025-01-02', ['2025-01-02  +2 AAPL @200 =400USD'], []],
  ];
  for (const [s, want, skipped] of cases) {
    const l = await read(s);
    assert.deepEqual([brief(l), why(l)], [want, skipped], s.slice(0, 60));
  }
  const fees = async (i) => (await read(cases[i][0])).trades.map((t) => t.fee);
  assert.deepEqual(await fees(0), [null, 0.66]);
  assert.deepEqual((await fees(1)).map((x) => Math.round(x * 100)), [102, 107]);
  assert.deepEqual([await fees(8), await fees(9), await fees(2)], [[245.03], [null], [null, null]]);
});

test('a blank fee is a missing one, a fee of 0 is not', async () => {
  const table = await readTable(fixture('prices-2025.bin'));
  const check = async (file, fees, what) => {
    const l = await read(file);
    assert.deepEqual(l.trades.map((t) => t.fee), fees, what);
    const r = review(l, table);
    assert.deepEqual(r.warnings, [{ code: 'fees_missing', n: fees.filter((x) => x === null).length }], what);
    r.trades.forEach((t, i) => assert.equal(t.fee > 0, fees[i] !== 0, what));
  };
  const rows = ['2025-07-01', '2025-07-02', '2025-07-03'].map((day) => `买入,00700,100,500,50000,HKD,${day}`);
  await check(`方向,代码,成交数量,成交价格,成交金额,币种,成交时间,合计费用\n${rows[0]},\n${rows[1]},0\n${rows[2]},83.41\n`, [null, 0, 83.41], 'total');
  // Among single charges a blank is nothing charged, unless all of them are blank.
  await check(`方向,代码,成交数量,成交价格,成交金额,币种,成交时间,佣金,印花税,交易费,交易征费,交收费\n${rows[0]},,,,,\n${rows[1]},0,0,0,0,0\n${rows[2]},15,50,,,\n`, [null, 0, 65], 'items');
  await check(workbook([['证券-交易流水', [TRADES, ...['', '0.00', '83.41'].map((fee, i) => row(`2025-07-0${i + 1} 10:00:00`, '证券', '00700', 'SEHK', '买入开仓', 'HKD', '100', '500', '-50000', fee))]]]), [null, 0, 83.41], 'annual');
  await check(['Statement,Header,Field Name,Field Value', 'Trades,Header,DataDiscriminator,Asset Category,Currency,Symbol,Date/Time,Quantity,T. Price,C. Price,Proceeds,Comm/Fee,Code',
    ...['', '0', '-83.41'].map((fee, i) => `Trades,Data,Order,Stocks,HKD,700,"2025-07-0${i + 1}, 10:00:00",100,500,500,-50000,${fee},O`)].join('\n'), [null, 0, 83.41], 'ibkr');
});

test('options without an amount, and one whose size rounding hides', async () => {
  const head = '方向,代码,成交数量,成交价格,成交金额,币种,成交时间\n';
  const l = await read(`${head}买入,AAPL260116C00200000,1,2.5,,USD,2025-03-02\n买入,TCH260129C600000,1,0.01,1.4,HKD,2025-03-03\n卖出,TCH260129C600000,1,8.5,850,HKD,2025-03-04\n卖出,TCH260129C600000,1,9,900,HKD,2025-03-05\n`);
  assert.deepEqual(l.trades.map((t) => [t.mult, t.value]), [[100, 250], [100, 1.4], [100, 850], [100, 900]]);
});

test('a workbook of fills', async () => {
  const l = await read(workbook([['说明', [['x']]], ['成交', [['富途成交记录'], ['方向', '代码', '成交数量', '成交价格', '币种', '成交时间', '合计费用'], ['买入', 'AAPL', '1,000', '200.5', '美元', '2025-03-03 10:00:00', '9.9'], [], ['卖出', 'x y z !', '1', '1', '美元', '2025-03-03', '0']]]]));
  assert.deepEqual(brief(l), ['2025-03-03 10:00:00 +1000 AAPL @200.5 =200500USD']);
  assert.deepEqual(l.skipped, [{ where: '成交', row: 5, why: 'symbol' }]);
});

test('files with nothing to read say why', async () => {
  await assert.rejects(read('hello,world\n1,2\n'), (e) => e.code === 'columns' && e.detail[0] === 'hello');
  await assert.rejects(read(new ArrayBuffer(0)), { code: 'empty' });
  await assert.rejects(read('%PDF-1.7 …'), { code: 'pdf' });
  await assert.rejects(read(workbook([['S', [['a', 'b']]]])), { code: 'columns' });
  await assert.rejects(read(workbook([['证券-交易流水', [['日期', '备注', '其他'], ['1', '2', '3']]]])), { code: 'columns' });
});

// ------------------------------------------------------------------ rows that are not trades, and dates that mislead

const HEAD = 'date,side,symbol,quantity,price,fee,currency\n';

test('totals and notes under the fills are not fills', async () => {
  const l = await read(`${HEAD}2025-02-03,buy,AAPL,10,230,1,USD\nTotal,,,10,,1,USD\n合计：,,,10,,1,USD\nExported for you,,,,,,\nsomething,,,odd,,,\n`);
  assert.equal(l.trades.length, 1);
  assert.deepEqual(why(l), ['row']);
});

test('without a filled quantity only a known status counts', async () => {
  const row = (status) => `2025-02-03,buy,AAPL,10,230,1,USD,${status}\n`;
  const l = await read(`date,side,symbol,quantity,price,fee,currency,status\n${['Filled', '全部成交', '', '已失效', 'Deleted', 'Not Filled', '部成部撤', 'Whatever'].map(row).join('')}`);
  assert.equal(l.trades.length, 3);
  assert.deepEqual(why(l), ['cancelled', 'cancelled', 'cancelled', 'status', 'status']);
});

test('US trades on a Hong Kong clock go back to New York\'s day', async () => {
  const l = await read(`${HEAD}2025-03-04 02:00:00,buy,AAPL,10,230,1,USD\n2025-03-04 22:30:00,sell,AAPL,10,231,1,USD\n2025-03-04 10:00:00,buy,700,100,500,1,HKD\n`);
  assert.deepEqual(l.trades.map((t) => [t.key, t.day, t.time]), [['AAPL', '2025-03-03', '14:00:00'], ['00700.HK', '2025-03-04', '10:00:00'], ['AAPL', '2025-03-04', '10:30:00']]);
  const there = await read(`${HEAD}2025-03-04 02:00:00,buy,AAPL,10,230,1,USD\n2025-03-04 10:30:00,sell,AAPL,10,231,1,USD\n2025-03-05 11:30:00,sell,AAPL,10,231,1,USD\n`);
  assert.equal(there.trades[0].day, '2025-03-04');
});

test('dates that could be either way round are pointed out', async () => {
  assert.deepEqual((await read(`${HEAD}05/05/2025,buy,AAPL,10,230,1,USD\n05/11/2025,buy,AAPL,10,230,1,USD\n`)).dates, { read: 'mdy', example: '05/11/2025' });
  assert.equal((await read(`${HEAD}05/11/2025,buy,AAPL,10,230,1,USD\n25/11/2025,buy,AAPL,10,230,1,USD\n`)).dates, undefined);
});

test('a Hong Kong code says its currency, and a contract its size', async () => {
  const l = await read('date,side,symbol,quantity,price,费用\n2025-02-03,buy,80700,100,350,9\n2025-02-03,buy,09834,100,30,9\n2025-02-03,buy,700,100,500,9\n');
  assert.deepEqual(l.trades.map((t) => [t.ccy, t.fee]), [['CNY', 9], ['USD', 9], ['HKD', 9]]);
  assert.deepEqual(why(await read(`${HEAD}2025-02-03,buy,TCH250627C500000,1,10,9,HKD\n`)), ['multiplier']);
});

test('rows that repeat another are counted, and said', async () => {
  const l = await read(`${HEAD}${'2025-02-03,buy,AAPL,10,230,1,USD\n'.repeat(2)}`);
  assert.equal(l.trades.length, 2);
  assert.equal(l.repeats, 1);
});

test('midnight is no time of day, and a zone settles whose clock it is', async () => {
  const l = await read(`${HEAD}2025-03-04 00:00:00,buy,AAPL,10,230,1,USD\n2025-03-05T02:00:00Z,sell,AAPL,10,231,1,USD\n`);
  assert.deepEqual(l.trades.map((t) => t.day), ['2025-03-04', '2025-03-05']);
});

test('what was filled goes before what was asked for', async () => {
  const head = 'side,symbol,quantity,price,time,currency,total fees,status,Filled@Avg Price\n';
  const row = (status, filled) => `BUY,AAPL,100,210,2025-02-03 10:00:00,USD,2,${status},${filled}\n`;
  const l = await read(head + row('Cancelled', '40@200.5') + row('Filled', '') + row('Filled', '100@209') + row('Cancelled', '0@0'));
  assert.deepEqual(l.trades.map((t) => [t.qty, t.price]), [[40, 200.5], [100, 210], [100, 209]]);
  assert.deepEqual(why(l), ['cancelled']);
  const part = await read('date,side,symbol,quantity,price,fee,currency,status\n2025-02-03,buy,AAPL,100,210,2,USD,Partially Filled\n2025-02-03,,,60,209,,,\n');
  assert.deepEqual(part.trades.map((t) => t.qty), [60]);
});

test('files joined end to end repeat the header, which is no row', async () => {
  const row = '2025-02-03,buy,AAPL,10,230,1,USD\n';
  const l = await read(HEAD + row + HEAD + row.replace('03', '04'));
  assert.equal(l.trades.length, 2);
  assert.deepEqual(why(l), []);
});

test('a six-digit code is a mainland stock, never a Hong Kong one', async () => {
  const l = await read('成交日期,证券代码,证券名称,买卖标志,成交数量,成交价格\n2025-05-06,000001,平安银行,卖出,1000,11.2\n2025-05-07,600519.SH,贵州茅台,买入,100,1400\n2025-05-08,00700,腾讯控股,买入,100,500\n');
  assert.deepEqual(l.trades.map((t) => [t.key, t.market, t.ccy, t.side]), [['000001.CNY', null, 'CNY', -1], ['600519.CNY', null, 'CNY', 1], ['00700.HK', 'HK', 'HKD', 1]]);
});
