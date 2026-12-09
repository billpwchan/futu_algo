// Read a broker's exported fills and add up what they cost, all in the browser. No DOM here,
// so the same code runs under a test.

import { broker, FUTU, isFund, statutory } from './hkfees.js';

/**
 * Text from the file's bytes: UTF-8, then the Chinese code pages Windows exports use. Big5 bytes
 * also decode as GB18030 without an error, into nonsense, so the reading kept is the first whose
 * header names the columns.
 */
export function decode(buffer) {
  let first = null;
  for (const enc of ['utf-8', 'gb18030', 'big5']) {
    let text;
    try {
      text = new TextDecoder(enc, { fatal: true }).decode(buffer).replace(/^\uFEFF/, '');
    } catch { continue; }
    first = first ?? text;
    if (header(parseCSV(text.slice(0, 20000)))) return text;
  }
  return first ?? new TextDecoder('utf-8').decode(buffer).replace(/^\uFEFF/, '');
}

export function parseCSV(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  const sep = guessSeparator(text);
  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i += 1; } else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === sep) { row.push(cell); cell = ''; } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i += 1;
      row.push(cell); rows.push(row); row = []; cell = '';
    } else cell += ch;
  }
  if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
  return rows.filter((r) => r.some((c) => c.trim() !== ''));
}

function guessSeparator(text) {
  const first = text.split(/\r?\n/, 1)[0] || '';
  const counts = [',', '\t', ';'].map((s) => [s, first.split(s).length]);
  counts.sort((a, b) => b[1] - a[1]);
  return counts[0][0];
}

const norm = (s) => String(s || '').normalize('NFKC').toLowerCase().replace(/[\s_()（）:：@./-]/g, '');

// Header names seen in Futu / moomoo exports in each UI language, and common neighbours.
const COLUMNS = {
  side: ['方向', '买卖方向', '買賣方向', '交易方向', 'side', 'direction', 'buysell'],
  code: ['代码', '代碼', '股票代码', '股票代碼', '证券代码', '證券代碼', 'symbol', 'code', 'ticker', 'stockcode'],
  name: ['名称', '名稱', '股票名称', '股票名稱', 'name', 'stockname'],
  qty: ['成交数量', '成交數量', 'fillqty', 'filledqty', 'filledquantity', 'dealqty', 'quantity', 'qty', '数量', '數量'],
  price: ['成交价格', '成交價格', '成交均价', '成交均價', 'fillprice', 'avgprice', 'averageprice', 'dealprice', 'price', '价格', '價格'],
  value: ['成交金额', '成交金額', 'fillamount', 'filledamount', 'dealamount', 'amount', 'turnover', '金额', '金額'],
  time: ['成交时间', '成交時間', 'filltime', 'filledtime', 'dealtime', 'tradetime', '下单时间', '下單時間', 'time', 'date', '日期', '时间', '時間'],
  status: ['交易状态', '交易狀態', '订单状态', '訂單狀態', '状态', '狀態', 'status', 'orderstatus'],
  currency: ['币种', '幣種', '货币', '貨幣', 'currency'],
  market: ['市场', '市場', 'market', 'exchange'],
  total: ['合计费用', '合計費用', '费用合计', '費用合計', '总费用', '總費用', 'total', 'totalfees', 'totalfee', 'fees', 'fee'],
  commission: ['佣金', 'commission', 'commissions'],
  platform: ['平台使用费', '平台使用費', '平台费', '平台費', 'platformfee', 'platformfees'],
  stamp: ['印花税', '印花稅', 'stampduty'],
  trading: ['交易费', '交易費', 'tradingfee', 'tradingfees'],
  levy: ['交易征费', '交易徵費', '证监会征费', '證監會徵費', 'transactionlevy', 'sfclevy', 'levy'],
  afrc: ['财汇局征费', '財匯局徵費', 'afrclevy', 'afrctransactionlevy', 'frclevy'],
  settlement: ['交收费', '交收費', '结算交收费', '結算交收費', 'settlementfee', 'settlementfees', 'ccassfee'],
};
const NEED = ['side', 'code', 'qty'];

function locate(header) {
  const keys = header.map(norm);
  const at = {};
  for (const [field, names] of Object.entries(COLUMNS)) {
    for (const n of names) {
      const i = keys.indexOf(norm(n));
      if (i >= 0 && !Object.values(at).includes(i)) { at[field] = i; break; }
    }
  }
  return at;
}

function header(rows) {
  for (let i = 0; i < Math.min(rows.length, 30); i += 1) {
    const at = locate(rows[i]);
    if (NEED.every((k) => k in at) && ('price' in at || 'value' in at)) return { hi: i, at };
  }
  return null;
}

export class ReadError extends Error {
  constructor(code, detail) { super(code); this.code = code; this.detail = detail; }
}

function number(s) {
  if (s == null) return NaN;
  let t = String(s).normalize('NFKC').replace(/[,\s$¥]|HKD|USD|CNH|CNY|港元|港币|港幣|股/gi, '');
  let neg = false;
  if (/^\(.*\)$/.test(t)) { neg = true; t = t.slice(1, -1); }
  const v = Number(t);
  return neg ? -v : v;
}

const pad = (n) => String(n).padStart(2, '0');

/** The day and time of day a cell names, read as written: no time zone shifts it. */
function when(s) {
  const t = String(s || '').normalize('NFKC');
  const m = t.match(/(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})/);
  let day = null;
  if (m) day = `${m[1]}-${pad(m[2])}-${pad(m[3])}`;
  else {
    const d = new Date(t.replace(/\b(ET|HKT|EST|EDT)\b/g, ''));
    if (!Number.isNaN(d.getTime())) day = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  }
  if (!day) return null;
  const hm = t.match(/(\d{1,2}):(\d{2})(?::(\d{2}))?/);
  return { day, time: hm ? `${pad(hm[1])}:${hm[2]}:${hm[3] || '00'}` : '' };
}

function side(s) {
  const t = norm(s);
  if (/^(买入|買入|买|買|buy|b|证券买入|證券買入|融资买入|bought)/.test(t)) return 'BUY';
  if (/^(卖出|賣出|卖|賣|sell|s|卖空|賣空|short|证券卖出|證券賣出|sold)/.test(t)) return 'SELL';
  return null;
}

const DEAD = /撤|失败|失敗|废单|廢單|拒绝|拒絕|未成交|已过期|已過期|cancel|reject|fail|expire/i;

function hkCode(raw, market, currency) {
  const t = String(raw || '').normalize('NFKC').trim().toUpperCase();
  const m = t.match(/^(?:HK[.:]?)?0*(\d{1,5})(?:\.HK)?$/);
  if (m && !/^(US|SH|SZ)/.test(t)) {
    const cur = String(currency || '').toUpperCase();
    const mk = norm(market);
    if (cur && !/HKD|港/.test(cur)) return null;
    if (mk && !/hk|港/.test(mk)) return null;
    return m[1].padStart(5, '0');
  }
  return null;
}

/**
 * Fills from a broker export. A row without a stock or side is a fill of the order above it
 * (Futu lists an order, then its fills); an order with fills underneath counts by its fills.
 */
export function readFills(text) {
  const rows = parseCSV(text);
  const found = header(rows);
  if (!found) throw new ReadError('columns', rows[0] || []);
  const { hi, at } = found;

  const cell = (r, k) => (k in at ? r[at[k]] ?? '' : '');
  const feeCols = ['stamp', 'trading', 'levy', 'afrc', 'settlement', 'commission', 'platform'].filter((k) => k in at);
  const feesFrom = feeCols.length ? 'items' : 'total' in at ? 'total' : 'none';

  const groups = [];
  for (const r of rows.slice(hi + 1)) {
    const lead = cell(r, 'code').trim() || cell(r, 'side').trim();
    if (lead || !groups.length) groups.push({ order: r, fills: [] });
    else groups[groups.length - 1].fills.push(r);
  }

  const fills = [];
  const skipped = { foreign: 0, dead: 0, unreadable: 0 };
  for (const g of groups) {
    const o = g.order;
    const s = side(cell(o, 'side'));
    const code = hkCode(cell(o, 'code'), cell(o, 'market'), cell(o, 'currency'));
    if (!code) {
      if (cell(o, 'code').trim()) skipped.foreign += 1; else skipped.unreadable += 1;
      continue;
    }
    if (!s) { skipped.unreadable += 1; continue; }
    // A cancelled or partly filled order counts for what filled: an amount of 0 means nothing did.
    const parts = (g.fills.length ? g.fills : [o]).map((r) => {
      const qty = Math.abs(number(cell(r, 'qty')));
      const price = number(cell(r, 'price'));
      const written = cell(r, 'value').trim();
      let value = Math.abs(number(written));
      if (written === '' || !Number.isFinite(value)) value = qty * price;
      const at = when(cell(r, 'time')) || when(cell(o, 'time'));
      return { r, qty, price: price > 0 ? price : value / qty, value, at };
    }).filter((p) => p.qty > 0 && p.value > 0 && p.at);
    if (!parts.length) { if (DEAD.test(cell(o, 'status'))) skipped.dead += 1; else skipped.unreadable += 1; continue; }
    // Fees may sit on the order row, once for all its fills: spread them by value.
    const orderTotal = parts.reduce((a, p) => a + p.value, 0);
    const feeOf = (p, k) => {
      const own = number(cell(p.r, k));
      if (Number.isFinite(own) && cell(p.r, k).trim() !== '') return Math.abs(own);
      const shared = number(cell(o, k));
      return Number.isFinite(shared) ? Math.abs(shared) * (p.value / orderTotal) : 0;
    };
    for (const p of parts) {
      const law = statutory(p.value, p.at.day, { fund: isFund(code) });
      const lawExchange = law.exchange + law.levies + law.settlement;
      let fees;
      if (feesFrom === 'items') {
        const has = (k) => k in at;
        const stamp = has('stamp') ? feeOf(p, 'stamp') : law.stamp;
        // Futu's export has one levy column; read alone it carries both levies.
        const exchange = (has('trading') ? feeOf(p, 'trading') : law.exchange)
          + (has('levy') ? feeOf(p, 'levy') : law.sfc)
          + (has('afrc') ? feeOf(p, 'afrc') : has('levy') ? 0 : law.afrc)
          + (has('settlement') ? feeOf(p, 'settlement') : law.settlement);
        const brk = (has('commission') ? feeOf(p, 'commission') : 0) + (has('platform') ? feeOf(p, 'platform') : 0);
        fees = { stamp, exchange, broker: brk };
      } else if (feesFrom === 'total') {
        const total = feeOf(p, 'total');
        fees = { stamp: law.stamp, exchange: lawExchange, broker: Math.max(total - law.stamp - lawExchange, 0) };
      } else {
        // Futu charges its minimum commission and platform fee per order, not per fill.
        const b = broker(orderTotal, FUTU);
        fees = { stamp: law.stamp, exchange: lawExchange, broker: (b.commission + b.platform) * (p.value / orderTotal) };
      }
      fees.total = fees.stamp + fees.exchange + fees.broker;
      fills.push({
        day: p.at.day, time: p.at.time, seq: fills.length, side: s, code, name: cell(o, 'name').trim(),
        qty: p.qty, price: p.price, value: p.value, fees,
      });
    }
  }
  // Exports list the newest first; fills at the same moment keep the order they happened in.
  const key = (f) => `${f.day} ${f.time}`;
  const newestFirst = fills.length > 1 && key(fills[0]) > key(fills[fills.length - 1]);
  fills.sort((a, b) => (key(a) < key(b) ? -1 : key(a) > key(b) ? 1 : newestFirst ? b.seq - a.seq : a.seq - b.seq));
  return { fills, skipped, feesFrom };
}

const zero = () => ({ stamp: 0, exchange: 0, broker: 0, total: 0 });
const addTo = (acc, f, k = 1) => {
  acc.stamp += f.stamp * k; acc.exchange += f.exchange * k; acc.broker += f.broker * k; acc.total += f.total * k;
};

/**
 * What the fills cost, and what the round trips closed among them made before and after costs.
 * Buys are matched to sells first in, first out, per stock, across the whole file, so a trip
 * opened in one year and closed in the next is counted in the year it closed.
 */
export function statement(fills, year = null) {
  const inYear = (f) => year == null || f.day.startsWith(String(year));
  const paid = zero();
  const closed = { gross: 0, costs: zero(), trips: 0, basis: 0 };
  const stocks = new Map();
  const open = new Map();
  let unmatched = 0;
  let turnover = 0;
  let count = 0;
  let first = null;
  let last = null;
  for (const f of fills) {
    const lots = open.get(f.code) || [];
    open.set(f.code, lots);
    const st = stocks.get(f.code) || { code: f.code, name: f.name, fills: 0, turnover: 0, costs: 0, net: 0, closed: false };
    if (!st.name && f.name) st.name = f.name;
    if (f.side === 'BUY') {
      lots.push({ qty: f.qty, price: f.price, fee: f.fees, per: f.qty });
    } else {
      let left = f.qty;
      let matched = 0;
      while (left > 1e-9 && lots.length) {
        const lot = lots[0];
        const q = Math.min(lot.qty, left);
        if (inYear(f)) {
          closed.gross += (f.price - lot.price) * q;
          closed.basis += lot.price * q;
          addTo(closed.costs, lot.fee, q / lot.per);
          addTo(closed.costs, f.fees, q / f.qty);
          st.net += (f.price - lot.price) * q - lot.fee.total * (q / lot.per) - f.fees.total * (q / f.qty);
          st.closed = true;
        }
        lot.qty -= q;
        left -= q;
        matched += q;
        if (lot.qty <= 1e-9) lots.shift();
      }
      if (inYear(f)) {
        if (matched > 0) closed.trips += 1;
        if (left > 1e-9) unmatched += 1;
      }
    }
    if (inYear(f)) {
      addTo(paid, f.fees);
      turnover += f.value;
      count += 1;
      first = first || f.day;
      last = f.day;
      st.fills += 1;
      st.turnover += f.value;
      st.costs += f.fees.total;
      stocks.set(f.code, st);
    }
  }
  const years = [...new Set(fills.map((f) => f.day.slice(0, 4)))].sort();
  return {
    year, years, first, last, count, turnover, paid,
    closed: { ...closed, net: closed.gross - closed.costs.total },
    unmatched,
    stocks: [...stocks.values()].sort((a, b) => b.costs - a.costs),
  };
}
