// A broker's file as one ledger: a Futu or moomoo annual statement, an IBKR activity statement, or
// any table of fills. The kind is told by what is inside, never by the file's name. Names, account
// numbers and the remarks on transfers, which can hold both, stay out of the ledger.

import { isFund, isWarrant, statutory } from '../hkfees.js';
import { fromSerial, magic, ReadError, readXlsx } from './xlsx.js';

export { ReadError };

// ------------------------------------------------------------------ words, numbers, dates

const TRADITIONAL = '帳賬戶總覽類時間號碼稱幣種數價應計買賣開倉額費變動備註資產進證劃內電單狀態對稅徵匯財過經訂貨團優權購贖標獎勵贈轉撥銀補償圓結監會統敗廢絕銷滬場國強還認細歷報滙';
const SIMPLIFIED = '账账户总览类时间号码称币种数价应计买卖开仓额费变动备注资产进证划内电单状态对税征汇财过经订货团优权购赎标奖励赠转拨银补偿圆结监会统败废绝销沪场国强还认细历报汇';
const TO_SIMPLIFIED = new Map([...TRADITIONAL].map((c, i) => [c, [...SIMPLIFIED][i]]));

/** Full-width forms and Traditional characters as their plain ones, so one list of words is enough. */
const plain = (s) => String(s ?? '').normalize('NFKC').replace(/[㐀-鿿]/g, (c) => TO_SIMPLIFIED.get(c) ?? c).trim();
const norm = (s) => plain(s).toLowerCase().replace(/[\s_():@./\-&$#*'"]/g, '');

function number(s) {
  if (s == null) return NaN;
  let t = String(s).normalize('NFKC').replace(/[,\s$¥@+]|HKD|USD|CNH|CNY|港元|港币|港幣|美元|股|张|張/gi, '');
  let sign = 1;
  if (/^\(.*\)$/.test(t)) { sign = -1; t = t.slice(1, -1); }
  return t === '' ? NaN : sign * Number(t);
}

const pad = (n) => String(n).padStart(2, '0');
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const monthOf = (s) => MONTHS.indexOf(s.slice(0, 3).toLowerCase()) + 1;

function ymd(y, m, d) {
  const year = +y < 100 ? 2000 + +y : +y;
  return +m >= 1 && +m <= 12 && +d >= 1 && +d <= 31 && year > 1980 && year < 2100 ? `${year}-${pad(+m)}-${pad(+d)}` : null;
}

/** The day and time of day a cell names, read as written: no time zone shifts it. */
export function when(s, dayFirst = false) {
  let t = plain(s);
  if (/^[34]\d{4}(\.\d+)?$/.test(t)) t = fromSerial(Number(t));
  let day = null;
  let m = t.match(/(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})/) || t.match(/^(\d{4})(\d{2})(\d{2})(?!\d)/);
  if (m) day = ymd(m[1], m[2], m[3]);
  else if ((m = t.match(/(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?!\d)/))) {
    const flip = +m[1] > 12 || (dayFirst && +m[2] <= 12);
    day = flip ? ymd(m[3], m[2], m[1]) : ymd(m[3], m[1], m[2]);
  } else if ((m = t.match(/([a-z]{3,9})\.? (\d{1,2}),? (\d{4})/i))) day = ymd(m[3], monthOf(m[1]), m[2]);
  else if ((m = t.match(/(\d{1,2})[ -]?([a-z]{3})[a-z]*[ ,-]*(\d{4}|\d{2})(?!\d)/i))) day = ymd(m[3], monthOf(m[2]), m[1]);
  if (!day) return null;
  const zone = /\b(?:HKT|SGT)\b|香港|北京|新加坡/i.test(t) ? 'asia' : /\bE[SD]?T\b|美东|纽约/i.test(t) ? 'new york' : '';
  return { day, time: clock(t), zoned: zone || /\b(?:[CP][SD]?T|UTC|GMT)\b|\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:z\b|[+-]\d)/i.test(t) };
}

function clock(t) {
  const m = t.match(/(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap]m)?/i);
  if (!m) {
    const run = t.match(/^\d{8}[;, T]*(\d{2})(\d{2})(\d{2})$/);
    return run ? `${run[1]}:${run[2]}:${run[3]}` : '';
  }
  let h = +m[1];
  if (/pm/i.test(m[4] || '') || /下午/.test(t)) h = (h % 12) + 12;
  else if (/am/i.test(m[4] || '') || /上午/.test(t)) h %= 12;
  return `${pad(h)}:${m[2]}:${m[3] || '00'}`;
}

function currency(s) {
  const t = plain(s).toUpperCase();
  if (/HKD|HK\$|港/.test(t)) return 'HKD';
  if (/USD|US\$|美/.test(t)) return 'USD';
  if (/CN[YH]|RMB|人民/.test(t)) return 'CNY';
  return /^[A-Z]{3}$/.test(t) ? t : '';
}

/** 1 for a buy, -1 for a sell. A leading * is Futu's mark on a forced liquidation. */
function sideOf(s) {
  const t = norm(String(s ?? '').replace(/^you\s+/i, '')).replace(/^orderside/, '');
  if (/^(?:证券|融资|强制|限价|市价)?买|^(?:market|limit)?buy|^bought|^bot$|^b$|^bt[oc]$/.test(t)) return 1;
  if (/^(?:证券|融券|强制|限价|市价)?[卖沽]|^(?:market|limit)?sell|^sold|^short|^sld$|^s$|^st[oc]$/.test(t)) return -1;
  return 0;
}

/** A fee cell as a cost; null when it holds no number, which is not the same as a fee of 0. */
function feeOf(s) {
  const v = Math.abs(number(s));
  return Number.isFinite(v) ? v : null;
}

// ------------------------------------------------------------------ what was traded

const US_VENUE = /^(US|NASDAQ|NYSE|ARCA|AMEX|BATS|BYX|BEX|CBOE|EDGX|IEX|PINK|OTC|ISLAND|SMART|NMS|NCM|NGM|NSDQ)|美/;
const OTHER_VENUE = /^(SH|SZ|SS|CN|SG|SI|JP|TSE|AU|ASX|AX|CA|TSX|MY|LSE|IBIS|AEB|SBF|EBS|SWX|BVME|KR|TW)|沪|深|A股|新加坡|日本|澳|加拿大|马来/;

/** 'HK', 'US', 'other', or null when the cell does not say. */
function venueOf(s) {
  const t = plain(s).toUpperCase();
  if (!t) return null;
  if (/HK|XHKG|港/.test(t)) return 'HK';
  if (US_VENUE.test(t)) return 'US';
  return OTHER_VENUE.test(t) ? 'other' : null;
}

const callPut = (s) => s[0].toUpperCase();

function parseOption(text) {
  const t = text.replace(/\s+/g, ' ').trim();
  let m = t.match(/^(-?)([A-Z][A-Z0-9.]{0,5}?) ?(\d{2})(\d{2})(\d{2})([CP])(\d+(?:\.\d+)?)$/);
  if (m) {
    // Strikes come in thousandths; Fidelity's, marked by the leading dash, in dollars.
    const plainStrike = m[1] || m[7].includes('.') || (+m[7] < 500 && m[7].length < 8);
    const o = option(m[2], ymd(m[3], m[4], m[5]), m[6], plainStrike ? +m[7] : +m[7] / 1000);
    // C1100 is 1,100 to some and 1.1 in thousandths. `plain` keeps the other reading until something settles it.
    if (o && !plainStrike && m[7].length < 5) o.plain = +m[7];
    return o;
  }
  if ((m = t.match(/^([A-Z0-9]+(?: [A-Z])?) (\d{1,2})([A-Z]{3})(\d{2}) ([\d.]+) ([CP])$/))) {
    return option(m[1], ymd(m[4], monthOf(m[3]), m[2]), m[6], +m[5]);
  }
  if ((m = t.match(/^([A-Z][A-Z.]*) (\d{1,2})\/(\d{1,2})\/(\d{2,4}) \$?([\d.,]+) ?(C|P|CALL|PUT)$/))) {
    return option(m[1], ymd(m[4], m[2], m[3]), callPut(m[6]), number(m[5]));
  }
  if ((m = t.match(/^([A-Z][A-Z.]*) (\d{1,2})\/(\d{1,2})\/(\d{2,4}) (CALL|PUT) \$?([\d.,]+)$/))) {
    return option(m[1], ymd(m[4], m[2], m[3]), callPut(m[5]), number(m[6]));
  }
  if ((m = t.match(/^([A-Z][A-Z.]*) (?:20)?(\d{2})-?(\d{2})-?(\d{2}) (?:(C|P|CALL|PUT) ([\d.]+)|([\d.]+) ?(C|P|CALL|PUT))$/))) {
    return option(m[1], ymd(m[2], m[3], m[4]), callPut(m[5] || m[8]), +(m[6] || m[7]));
  }
  return null;
}

function option(root, expiry, right, strike) {
  return expiry && strike > 0 ? { root: root.replace(/ ([A-Z])$/, '.$1'), expiry, right, strike } : null;
}

const optionKey = (o) => `${o.root} ${o.expiry.slice(2).replace(/-/g, '')} ${o.right} ${o.strike}`;

/** The same contract with its strike settled. */
export function struck(x, strike) {
  const { plain: _, ...rest } = x.option;
  const o = { ...rest, strike };
  return { ...x, key: optionKey(o), code: optionKey(o), option: o };
}

const COMPACT = /[A-Z][A-Z0-9.]{0,5}? ?\d{6}[CP](\d+(?:\.\d+)?)/;

/** A file writes all its strikes one way: C200 or C7.5 says plainly, C100000 in thousandths. Null when nothing says. */
function plainStrikes(codes) {
  const digits = codes.map((c) => plain(c).toUpperCase().match(COMPACT)?.[1]).filter(Boolean);
  const [dollars, thousandths] = [digits.some((d) => d.includes('.') || +d < 500), digits.some((d) => !d.includes('.') && d.length > 4)];
  return dollars === thousandths ? null : dollars;
}

/**
 * What a cell names: {key, market, code, name, option}, or null when it names nothing traded.
 * `market` and `ccy` are the neighbouring cells; either may be missing. `place` is the venue when known.
 */
export function instrument(raw, { market = '', ccy = '', name = '', place = venueOf(market) } = {}) {
  let t = String(raw ?? '').normalize('NFKC').trim();
  let said = name.trim();
  const paren = t.match(/^([^(]+?)\s*\((.*?)\)?$/);
  if (paren) { t = paren[1]; said = said || paren[2].trim(); }
  t = t.toUpperCase();
  let venue = place;
  const front = t.match(/^(HK|US|SH|SZ|SG|JP|AU|CA|MY|CN)[.:]\s*(?=\S)/) || t.match(/^(NASDAQ|NYSE|AMEX|ARCA|SEHK|HKEX|HKG):\s*/);
  if (front) { venue = venueOf(front[1]); t = t.slice(front[0].length); }
  const back = t.match(/[.: ](HK|US|SH|SS|SZ|SG|SI|JP|AU|AX|TO)$/);
  if (back) { venue = venueOf(back[1]) ?? 'other'; t = t.slice(0, -back[0].length); }

  const o = parseOption(t);
  if (o) {
    const home = venue === 'HK' || (!venue && ccy === 'HKD') ? 'HK' : venue === 'US' || (!venue && (!ccy || ccy === 'USD')) ? 'US' : null;
    const key = optionKey(o);
    return { key, market: home, code: key, name: said, option: o };
  }
  // "00700 腾讯控股": a code with its name behind it.
  const pair = t.match(/^([A-Z0-9.]+)\s+(\S.*)$/);
  if (pair && (/^\d+$/.test(pair[1]) || /[^\x20-\x7e]/.test(pair[2]))) {
    t = pair[1];
    said = said || String(raw).normalize('NFKC').trim().slice(pair[1].length).trim();
  }
  if (/^\d{1,6}$/.test(t)) {
    const digits = t.replace(/^0+(?=\d)/, '');
    // 000001 is a stock in Shenzhen: Hong Kong codes are never written with six digits.
    if (digits.length <= 5 && (venue === 'HK' || (!venue && t.length <= 5 && ['', 'HKD', 'USD', 'CNY'].includes(ccy)))) {
      const code = digits.padStart(5, '0');
      return { key: `${code}.HK`, market: 'HK', code, name: said, option: null };
    }
    return { key: `${t}.${ccy || 'CNY'}`, market: null, code: t, name: said, option: null };
  }
  if (!/^[A-Z][A-Z0-9]*(?:[./ -][A-Z0-9]+)*$/.test(t) || t.length > 24) return null;
  const code = t.replace(/^([A-Z]+)[/ -]([A-Z])$/, '$1.$2');
  if (venue === 'US' || (!venue && (!ccy || ccy === 'USD'))) return { key: code, market: 'US', code, name: said, option: null };
  return { key: `${code}.${ccy || 'X'}`, market: null, code, name: said, option: null };
}

/** What a listing trades in when the file does not say: HKEX gives its yuan and US dollar counters their own codes. */
function nativeCurrency(k) {
  if (k.market !== 'HK') return k.market === 'US' ? 'USD' : /^\d{6}$/.test(k.code) ? 'CNY' : '';
  const n = Number(k.code);
  return n >= 80000 && n <= 89999 ? currency('CNH') : (n >= 9000 && n <= 9199) || (n >= 9800 && n <= 9849) ? 'USD' : 'HKD';
}

/** Shares a contract stands for: the file's own number, or what its amount says. */
function multiple(k, value, qty, price, given) {
  if (!k.option) return 1;
  if (given > 0) return given;
  // Hong Kong contracts come in every size.
  if (!(value > 0) && k.market === 'HK') return NaN;
  const m = value / (qty * price);
  const n = Math.round(m);
  if (n >= 1 && Math.abs(m - n) <= 0.01 * n) return n;
  // Without an amount nothing in the file says; a US contract is for 100 shares.
  return !(value > 0) && k.market === 'US' ? 100 : 1;
}

/** The size an amount is held against: a stock's 1, a US contract's 100 unless the amount says 1 or 10. */
function sizeOf(k, { value, qty, price }, given) {
  if (!k.option) return 1;
  if (given > 0) return given;
  if (k.market !== 'US') return multiple(k, value, qty, price, given);
  return [1, 10, 100].find((n) => near(value / (qty * price), n, 0.01)) ?? 100;
}

function trade(k, at, side, { qty, price, value, mult, fee, ccy }) {
  const m = multiple(k, value, qty, price, mult);
  const gross = value > 0 ? value : qty * price * m;
  return {
    day: at.day, time: at.time, key: k.key, market: k.market, code: k.code, name: k.name, option: k.option,
    side, qty, price: price >= 0 ? price : gross / (qty * m), mult: m, value: gross, fee, ccy, zoned: at.zoned,
  };
}

// ------------------------------------------------------------------ putting a ledger together

// Only for weighing one currency's turnover against another's before there are any rates.
const ROUGH = { USD: 1, HKD: 7.8, CNY: 7.2, JPY: 150, SGD: 1.3, AUD: 1.5, CAD: 1.4, EUR: 0.9, GBP: 0.8, MYR: 4.3 };

function largest(trades) {
  const sums = new Map();
  for (const t of trades) sums.set(t.ccy, (sums.get(t.ccy) ?? 0) + t.value / (ROUGH[t.ccy] ?? 1));
  return [...sums].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 'HKD';
}

/** Trades oldest first. A file that lists the newest first is turned round, so ties keep their order. */
function inOrder(trades) {
  const at = (t) => `${t.day} ${t.time}`;
  let down = 0;
  for (let i = 1; i < trades.length; i += 1) {
    const [a, b] = [at(trades[i - 1]), at(trades[i])];
    down += a > b ? 1 : a < b ? -1 : 0;
  }
  const list = down > 0 ? [...trades].reverse() : [...trades];
  return list.sort((a, b) => (at(a) < at(b) ? -1 : at(a) > at(b) ? 1 : 0));
}

/**
 * US trades listed on a Hong Kong clock fall after midnight in the second half of the session, a day
 * late for a dividend, a split or the year. When more of them are at Hong Kong's hours for New York
 * than at New York's own, they all go back twelve hours.
 */
function onUsClock(ledger) {
  if (ledger.source === 'ibkr') return;
  const move = (t, days) => {
    const h = Number(t.time.slice(0, 2));
    if (days < 0 ? h < 12 : h >= 12) t.day = new Date(Date.parse(`${t.day}T00:00:00Z`) + days * 864e5).toISOString().slice(0, 10);
    t.time = `${pad((h + 12) % 24)}${t.time.slice(2)}`;
  };
  // With its clock named, a trade goes by the day of its own market: moomoo Singapore writes a night in New York with two dates.
  for (const t of ledger.trades) {
    if (!t.time || /^00:00(?::00)?$/.test(t.time)) continue;
    if (t.market === 'US' && t.zoned === 'asia') move(t, -1);
    else if (t.market === 'HK' && t.zoned === 'new york') move(t, 1);
  }
  // A file of plain dates may write them all as midnight, which is no time of day.
  const us = ledger.trades.filter((t) => t.market === 'US' && t.time && !/^00:00(?::00)?$/.test(t.time) && !t.zoned);
  const there = us.filter((t) => t.time >= '09:30' && t.time < '16:00').length;
  const here = us.filter((t) => t.time >= '21:30' || t.time < '05:00').length;
  if (here <= there) return;
  for (const t of us) move(t, -1);
}

function finish(ledger) {
  onUsClock(ledger);
  for (const t of ledger.trades) delete t.zoned;
  const trades = inOrder(ledger.trades);
  // One contract has one size: where rounding makes a row disagree, the usual one stands.
  const sizes = new Map();
  for (const t of trades) {
    if (!t.option) continue;
    const seen = sizes.get(t.key) ?? new Map();
    sizes.set(t.key, seen.set(t.mult, (seen.get(t.mult) ?? 0) + 1));
  }
  for (const t of trades) if (sizes.get(t.key)?.size > 1) [[t.mult]] = [...sizes.get(t.key)].sort((a, b) => b[1] - a[1]);
  // Futu's statement names no currency of its own; its totals are in Hong Kong dollars.
  const hkd = ledger.source === 'futu-annual' && ([...trades, ...ledger.flows].some((x) => x.ccy === 'HKD')
    || [ledger.opening, ledger.closing].some((b) => b && 'HKD' in b.cash));
  return { ...ledger, base: ledger.base || (hkd ? 'HKD' : largest(trades)), trades };
}

/** Positions of one key from several accounts as one. */
function merged(positions) {
  const out = new Map();
  for (const p of positions) {
    const id = `${p.key} ${p.ccy}`;
    const seen = out.get(id);
    if (seen) { seen.qty += p.qty; seen.value += p.value; } else out.set(id, { ...p });
  }
  return [...out.values()].filter((p) => p.qty !== 0 || p.value !== 0);
}

// ------------------------------------------------------------------ Futu / moomoo annual statement

const SHEETS = { positions: /持仓总览/, cash: /资金总览/, trades: /交易流水/, moves: /资产进出/, flows: /资金进出/ };

function columns(head) {
  const names = head.map(plain);
  return (...wanted) => {
    for (const w of wanted) {
      const i = names.indexOf(w);
      if (i >= 0) return i;
    }
    return names.findIndex((n) => wanted.some((w) => n.includes(w)));
  };
}

const OWN_MOVE = /ACCOUNT UPGRADE|TRANSFER (?:FROM|TO)\b.*(?:ACCOUNT|A\/C|\d{6})|账户升级|账户间|内部划转/i;

function flowKind(type, note) {
  if (/出入金|入金|出金/.test(type)) return OWN_MOVE.test(note) ? 'other' : 'external';
  if (/基金|IPO|新股/i.test(type)) return 'other';
  if (/WITHH?OLD|\bTAX\b|预扣税|股息税|红利税/i.test(note)) return 'tax';
  if (/CHARGE|\bFEES?\b|手续费|代收费/i.test(note)) return 'other';
  if (/利息/.test(type) || /INTEREST/i.test(note)) return 'interest';
  if (/DIVIDEND|\b[A-Z]{1,2}\/D\b|股息|分红|派息|红利/i.test(`${type} ${note}`)) return 'dividend';
  return 'other';
}

/** The stock a corporate-action remark is about: "MRK 100.0 SHARES …" or "… <SEHK 1398 ICBC> …". */
function notedKey(note) {
  const hk = note.match(/<SEHK\s+(\d{1,5})\b/i);
  if (hk) return `${hk[1].padStart(5, '0')}.HK`;
  const us = note.match(/^\s*([A-Z][A-Z0-9. ]*?)\s+[\d.,]+\s+SHARES?\b/i);
  return us ? instrument(us[1], { market: 'US' })?.key ?? null : null;
}

function moveKind(type, note) {
  const t = `${type} ${note}`;
  if (/Opt\s*(?:EXP|ASS|EXE)|期权到期|行权|指派/i.test(t)) return 'expiry';
  if (/IPO|新股|配售|公开发售|ALLOT/i.test(t)) return 'ipo';
  if (/激励|奖励|赠|转入|转出|转仓|存入|提取|AWARD|GRANT|TRANSFER|ACATS|\bDRS\b/i.test(t)) return 'external';
  return 'corporate';
}

const outward = (s, amount) => (/OUT|减|出/i.test(s) ? -1 : /IN|增|入/i.test(s) ? 1 : amount < 0 ? -1 : 1);

function readAnnual(sheets) {
  const out = {
    source: 'futu-annual', base: '', start: null, end: null, trades: [], opening: null, closing: null, flows: [], moves: [], skipped: [],
  };
  const sides = { 期初: null, 期末: null };
  const book = (label) => (sides[label] ??= { cash: {}, positions: [], days: [] });
  let year = null;
  for (const { name, rows } of sheets) {
    const title = plain(name);
    const kind = Object.keys(SHEETS).find((k) => SHEETS[k].test(title));
    const hi = rows.findIndex((r) => r.filter((c) => c !== '').length > 2);
    if (hi < 0) continue;
    const at = columns(rows[hi]);
    if (!kind) {
      const y = at('年份');
      const said = y >= 0 ? rows.slice(hi + 1).map((r) => Number(r[y])).find((n) => n > 1990) : null;
      year = year ?? said ?? null;
      continue;
    }
    const skip = (i, why) => out.skipped.push({ where: name, row: i + 1, why });
    const c = {
      period: at('时期类型'), day: kind === 'trades' ? at('成交时间', '时间') : at('日期'), type: at('类型'), asset: at('品类'),
      code: at('代码名称', '代码'), market: at('交易所/市场', '交易所', '市场'), side: at('方向'), ccy: at('币种'), qty: at('数量/面值', '数量', '面值'),
      price: at('价格'), mult: at('乘数'), worth: at('市值'), amount: kind === 'trades' ? at('成交金额') : at('金额', '变动金额'), fee: at('总费用', '费用'), note: at('备注'),
    };
    if (kind === 'trades' && [c.day, c.code, c.side, c.qty].some((i) => i < 0)) throw new ReadError('columns', rows[hi]);
    for (let i = hi + 1; i < rows.length; i += 1) {
      const r = rows[i];
      const cell = (k) => (c[k] >= 0 ? String(r[c[k]] ?? '').trim() : '');
      if (!r.some((x) => String(x).trim())) continue;
      const ccy = currency(cell('ccy'));
      const day = when(cell('day'));
      if (kind === 'positions' || kind === 'cash') {
        const label = /期初/.test(plain(cell('period'))) ? '期初' : /期末/.test(plain(cell('period'))) ? '期末' : null;
        if (!label || !ccy) { skip(i, 'unreadable'); continue; }
        const b = book(label);
        if (day) b.days.push(day.day);
        if (kind === 'cash') {
          const amount = number(cell('amount'));
          if (Number.isFinite(amount)) b.cash[ccy] = (b.cash[ccy] ?? 0) + amount; else skip(i, 'number');
          continue;
        }
        const fund = /基金/.test(plain(cell('asset')));
        const known = fund ? null : instrument(cell('code'), { market: cell('market'), ccy });
        // Something without a ticker still counts in the account's value.
        const k = known ?? { key: cell('code'), market: null, code: cell('code'), name: '', option: null };
        const qty = number(cell('qty'));
        const price = number(cell('price'));
        const mult = number(cell('mult')) > 0 ? number(cell('mult')) : 1;
        const worth = number(cell('worth'));
        const value = Number.isFinite(worth) ? worth : qty * price * mult;
        if (!k.key || !Number.isFinite(qty) || !Number.isFinite(value)) { skip(i, 'number'); continue; }
        // Futu prints a short position's value as negative, but not every year's file signs the quantity.
        const signed = value < 0 && qty > 0 ? -qty : qty;
        b.positions.push({ ...k, qty: signed, price: Number.isFinite(price) ? price : value / (signed * mult), mult, value, ccy, fund });
      } else if (kind === 'trades') {
        const asset = plain(cell('asset'));
        if (/基金/.test(asset)) continue;
        if (asset && !/证券|股票|期权|ETF/i.test(asset)) { skip(i, 'asset'); continue; }
        const side = sideOf(cell('side'));
        const k = instrument(cell('code'), { market: cell('market'), ccy });
        const qty = Math.abs(number(cell('qty')));
        const price = number(cell('price'));
        const value = Math.abs(number(cell('amount')));
        const why = !day ? 'date' : !side ? 'side' : !k ? 'symbol' : !(qty > 0) || !(price > 0 || value > 0) ? 'number' : null;
        if (why) { skip(i, why); continue; }
        const fee = c.fee < 0 ? null : feeOf(cell('fee'));
        out.trades.push(trade(k, day, side, { qty, price, value, fee, ccy: ccy || nativeCurrency(k) }));
      } else {
        if (!day) { skip(i, 'date'); continue; }
        const note = cell('note');
        const type = plain(cell('type'));
        if (kind === 'moves') {
          const k = instrument(cell('code'), { market: cell('market'), ccy });
          const qty = number(cell('qty'));
          if (!k || !Number.isFinite(qty)) { skip(i, k ? 'number' : 'symbol'); continue; }
          const what = moveKind(type, plain(note));
          out.moves.push({ day: day.day, key: k.key, qty: outward(plain(cell('side')), qty) * Math.abs(qty), kind: what, note: what === 'external' ? '' : note });
        } else {
          const amount = number(cell('amount'));
          if (!Number.isFinite(amount) || !ccy) { skip(i, 'number'); continue; }
          const what = flowKind(type, plain(note));
          out.flows.push({
            day: day.day, ccy, amount: outward(plain(cell('side')), amount) * Math.abs(amount), kind: what,
            key: what === 'external' ? null : notedKey(note), note: /出入金|入金|出金/.test(type) ? '' : note,
          });
        }
      }
    }
  }
  const has = (k) => sheets.some((s) => SHEETS[k].test(plain(s.name)));
  if (has('positions') && has('cash')) {
    const side = (b) => ({ cash: b?.cash ?? {}, positions: merged(b?.positions ?? []) });
    out.opening = side(sides.期初);
    out.closing = side(sides.期末);
  }
  out.start = sides.期初?.days.sort()[0] ?? (year ? `${year}-01-01` : null);
  out.end = sides.期末?.days.sort().at(-1) ?? (year ? `${year}-12-31` : null);
  return finish(out);
}

// ------------------------------------------------------------------ IBKR activity statement

const isIbkr = (rows) => rows.slice(0, 40).filter((r) => r.length > 2 && /^(Header|Data)$/.test(r[1].trim())).length > 1;

const STOCKS = /^Stocks/;
const OPTIONS = /^Equity and Index Options/;
// Held for cash rather than margin, so their worth is part of the account.
const OTHER_HELD = /^(Warrants|Structured Products|Bonds|Treasury|Mutual Funds)/;

function readIbkr(rows) {
  const out = {
    source: 'ibkr', base: '', start: null, end: null, trades: [], opening: null, closing: null, flows: [], moves: [], skipped: [],
  };
  const heads = new Map();
  const data = new Map();
  rows.forEach((r, i) => {
    const section = r[0]?.trim();
    const what = r[1]?.trim();
    if (what === 'Header') heads.set(section, r.map(norm));
    else if (what === 'Data' && heads.has(section)) {
      const head = heads.get(section);
      const get = (...names) => {
        for (const n of names) {
          const j = head.indexOf(norm(n), 2);
          if (j >= 0) return String(r[j] ?? '').trim();
        }
        return '';
      };
      if (!data.has(section)) data.set(section, []);
      data.get(section).push({ get, head, r, row: i + 1 });
    }
  });
  if (!['Statement', 'Account Information', 'Trades'].some((s) => heads.has(s))) throw new ReadError('language', [...heads.keys()]);
  const each = (section, f) => (data.get(section) ?? []).forEach(f);
  const field = (section, name) => (data.get(section) ?? []).find((d) => d.get('Field Name') === name)?.get('Field Value') ?? '';
  const skip = (where, d, why) => out.skipped.push({ where, row: d.row, why });

  const period = field('Statement', 'Period').split(' - ').map((s) => when(s)?.day ?? null);
  [out.start] = period;
  out.end = period.at(-1);
  out.base = currency(field('Account Information', 'Base Currency'));

  // Symbols alone do not say where a stock trades or how big a contract is.
  const facts = new Map();
  each('Financial Instrument Information', (d) => {
    for (const s of d.get('Symbol').split(',')) facts.set(s.trim(), { exchange: d.get('Listing Exch'), mult: number(d.get('Multiplier')), name: d.get('Description') });
  });
  const know = (symbol, ccy) => {
    const f = facts.get(symbol);
    const k = instrument(symbol, { market: f?.exchange, ccy });
    return k && { ...k, name: k.name || (k.option ? '' : f?.name ?? '') };
  };

  const currencies = new Map();
  for (const s of ['Trades', 'Open Positions', 'Transfers', 'Corporate Actions']) {
    each(s, (d) => {
      const ccy = currency(d.get('Currency'));
      if (ccy && !/^Forex/.test(d.get('Asset Category')) && d.get('Symbol')) currencies.set(d.get('Symbol'), ccy);
    });
  }

  const once = new Set();
  each('Trades', (d) => {
    if (d.get('DataDiscriminator') !== 'Order') return;
    const asset = d.get('Asset Category');
    if (!STOCKS.test(asset) && !OPTIONS.test(asset)) {
      if (!once.has(asset)) skip('Trades', d, /^Forex/.test(asset) ? 'forex' : 'asset');
      once.add(asset);
      return;
    }
    const symbol = d.get('Symbol');
    const ccy = currency(d.get('Currency'));
    const k = know(symbol, ccy);
    const at = when(d.get('Date/Time'));
    const qty = number(d.get('Quantity'));
    const price = number(d.get('T. Price'));
    const value = Math.abs(number(d.get('Proceeds')));
    if (k?.option && at && qty && price === 0 && !value) {
      // An option that ran out or was exercised leaves at no price; the stock, if any, has its own row.
      out.moves.push({ day: at.day, key: k.key, qty, kind: 'expiry', note: d.get('Code') });
      return;
    }
    if (!k || !at || !qty || !(price > 0 || value > 0) || !ccy) { skip('Trades', d, !k ? 'symbol' : !at ? 'date' : 'number'); return; }
    const j = d.head.findIndex((h, n) => n > 1 && h.startsWith('comm'));
    // Charges are printed as negatives; a rebate larger than the charge comes out as no fee.
    const charged = j < 0 ? NaN : -number(d.r[j]);
    const fee = Number.isFinite(charged) ? Math.max(charged, 0) : null;
    out.trades.push(trade(k, at, Math.sign(qty), { qty: Math.abs(qty), price, value, mult: facts.get(symbol)?.mult, fee, ccy }));
  });
  const sizes = new Map(out.trades.map((t) => [t.key, t.mult]));

  const position = (d, qty, price, value, given) => {
    const asset = d.get('Asset Category');
    if (!STOCKS.test(asset) && !OPTIONS.test(asset) && !OTHER_HELD.test(asset)) return null;
    const symbol = d.get('Symbol');
    const ccy = currency(d.get('Currency')) || currencies.get(symbol) || (/^\d{1,5}( |$)/.test(symbol) ? 'HKD' : venueOf(facts.get(symbol)?.exchange) === 'US' ? 'USD' : '') || 'USD';
    const plainStock = STOCKS.test(asset) || OPTIONS.test(asset);
    const k = (plainStock && know(symbol, ccy)) || { key: symbol, market: null, code: symbol, name: '', option: null };
    const size = given > 0 ? given : facts.get(symbol)?.mult;
    const mult = k.option ? size || sizes.get(k.key) || 100 : 1;
    const per = /^(Bonds|Treasury)/.test(asset) ? 0.01 : 1;
    return { ...k, qty, price, mult, value: Number.isFinite(value) ? value : qty * price * mult * per, ccy, fund: false };
  };
  const [before, after, marked] = [[], [], []];
  each('Mark-to-Market Performance Summary', (d) => {
    for (const [list, word] of [[before, 'Prior'], [marked, 'Current']]) {
      const qty = number(d.get(`${word} Quantity`));
      const price = number(d.get(`${word} Price`));
      if (!qty || !Number.isFinite(price)) continue;
      const p = position(d, qty, price, NaN);
      if (p) list.push(p);
    }
  });
  each('Open Positions', (d) => {
    if (d.get('DataDiscriminator') !== 'Summary') return;
    const p = position(d, number(d.get('Quantity')), number(d.get('Close Price')), number(d.get('Value')), number(d.get('Mult')));
    if (p && Number.isFinite(p.value)) after.push(p);
  });
  const cash = { 'Starting Cash': {}, 'Ending Cash': {} };
  const summary = { 'Starting Cash': NaN, 'Ending Cash': NaN };
  each('Cash Report', (d) => {
    const line = d.get('Currency Summary');
    const amount = number(d.get('Total'));
    if (!(line in cash) || !Number.isFinite(amount)) return;
    if (d.get('Currency') === 'Base Currency Summary') summary[line] = amount;
    else {
      const ccy = currency(d.get('Currency'));
      if (ccy) cash[line][ccy] = (cash[line][ccy] ?? 0) + amount;
    }
  });
  const either = [...Object.keys(cash['Starting Cash']), ...Object.keys(cash['Ending Cash'])].length;
  if (!either && out.base) for (const line of Object.keys(cash)) if (Number.isFinite(summary[line])) cash[line][out.base] = summary[line];
  if (data.has('Cash Report') && data.has('Mark-to-Market Performance Summary')) {
    out.opening = { cash: cash['Starting Cash'], positions: merged(before) };
    out.closing = { cash: cash['Ending Cash'], positions: merged(data.has('Open Positions') ? after : marked) };
  }

  const flows = (section, kind) => each(section, (d) => {
    const ccy = d.get('Currency');
    if (!/^[A-Z]{3}$/.test(ccy)) return;
    const at = when(d.get('Settle Date', 'Date', 'Date/Time'));
    const amount = number(d.get('Amount'));
    if (!at || !Number.isFinite(amount)) { skip(section, d, at ? 'number' : 'date'); return; }
    const note = d.get('Description');
    const symbol = note.match(/^([A-Z0-9][A-Z0-9. ]*?)\s*\(/)?.[1];
    const about = symbol && (kind === 'dividend' || kind === 'tax') ? know(symbol, currency(ccy))?.key ?? null : null;
    out.flows.push({ day: at.day, ccy: currency(ccy), amount, kind, key: about, note: kind === 'external' ? '' : note });
  });
  flows('Deposits & Withdrawals', 'external');
  flows('Dividends', 'dividend');
  flows('Payment In Lieu Of Dividends', 'dividend');
  flows('Withholding Tax', 'tax');
  flows('Interest', 'interest');
  flows('Fees', 'other');
  flows('Option Cash Settlements', 'other');

  each('Transfers', (d) => {
    const ccy = currency(d.get('Currency'));
    if (!/^[A-Z]{3}$/.test(d.get('Currency'))) return;
    const at = when(d.get('Date'));
    if (!at) { skip('Transfers', d, 'date'); return; }
    const sign = outward(d.get('Direction'), number(d.get('Qty', 'Quantity')));
    const money = number(d.get('Cash Amount'));
    if (money) out.flows.push({ day: at.day, ccy, amount: sign * Math.abs(money), kind: 'external', key: null, note: '' });
    const qty = Math.abs(number(d.get('Qty', 'Quantity')));
    if (!(qty > 0)) return;
    const k = STOCKS.test(d.get('Asset Category')) || OPTIONS.test(d.get('Asset Category')) ? know(d.get('Symbol'), ccy) : null;
    if (!k) { skip('Transfers', d, 'asset'); return; }
    const worth = Math.abs(number(d.get('Market Value')));
    out.moves.push({ day: at.day, key: k.key, qty: sign * qty, kind: 'external', note: d.get('Type'), ccy, ...(worth > 0 ? { value: sign * worth } : {}) });
  });
  each('Corporate Actions', (d) => {
    const at = when(d.get('Date/Time') || d.get('Report Date'));
    const qty = number(d.get('Quantity'));
    if (!at || !qty) return;
    const note = d.get('Description');
    // "AAPL(US…) Split 4 for 1 (AAPL, APPLE INC, US…)": the shares that moved are in the last bracket.
    const symbol = note.match(/\(([A-Z0-9. ]+?)(?:,[^()]*)?\)\s*$/)?.[1] ?? note.match(/^([A-Z0-9. ]+?)\s*\(/)?.[1] ?? '';
    const k = know(symbol, currency(d.get('Currency')));
    if (k) out.moves.push({ day: at.day, key: k.key, qty, kind: 'corporate', note }); else skip('Corporate Actions', d, 'symbol');
  });
  return finish(out);
}

// ------------------------------------------------------------------ any table of fills

// Header names seen in broker exports, simplified and without spaces or punctuation. In a field the
// earlier name wins: a file with both the fill's price and the order's price means the fill's.
const COLUMNS = {
  side: ['方向', '买卖方向', '交易方向', '委托方向', '买卖', '买/卖', '买卖类别', '买卖标志', '操作', '交易类型', 'side', 'direction', 'buysell', 'bs', 'action', 'transcode', 'tradetype', 'transactiontype', 'type', '类型'],
  code: ['代码', '股票代码', '证券代码', '标的代码', '代码名称', 'symbol', 'code', 'ticker', 'stockcode', 'stocksymbol', 'instrument', 'symbolname', '标的', '股票'],
  name: ['名称', '股票名称', '证券名称', '标的名称', 'name', 'stockname', 'securityname', 'company', 'description'],
  qty: ['成交数量', '成交股数', '已成交数量', '成交量', 'fillqty', 'filledqty', 'filledquantity', 'executedqty', 'executedquantity', 'execqty', 'dealqty', 'filled', 'quantity', 'qty', 'shares', '数量/面值', '数量', '股数'],
  price: ['成交价格', '成交均价', '成交价', '平均成交价', 'fillprice', 'filledprice', 'avgprice', 'averageprice', 'avgfillprice', 'averagefilledprice', 'dealprice', 'tradeprice', 'executedprice', 'execprice', 'tprice', 'price', '价格', '均价'],
  value: ['成交金额', '成交额', 'fillamount', 'filledamount', 'dealamount', 'grossamount', 'proceeds', 'amount', 'turnover', 'grossproceeds', '金额', '交易金额'],
  time: ['成交时间', 'filltime', 'filledtime', 'dealtime', 'executiontime', 'executedtime', 'exectime', 'tradetime', 'datetime', '交易时间', 'time', '时间'],
  date: ['成交日期', '交易日期', 'filldate', 'tradedate', 'rundate', 'activitydate', 'transactiondate', 'date', '日期', 'td'],
  ordered: ['下单时间', '订单时间', '委托时间', 'ordertime', 'placedtime', 'createdtime'],
  summary: ['已成交均价', '成交数量均价', 'filledavgprice'],
  status: ['交易状态', '订单状态', '状态', 'status', 'orderstatus'],
  currency: ['币种', '货币', '交易币种', '结算币种', 'currency', 'ccy', 'currencyprimary'],
  market: ['市场', '交易所/市场', '交易所', '交易市场', 'market', 'markets', 'exchange', 'listingexchange'],
  mult: ['乘数', '合约乘数', 'multiplier', 'mult'],
  total: ['合计费用', '费用合计', '总费用', '费用', '交易费用', '手续费', '合计手续费', '总手续费', '费用总计', 'totalfees', 'totalfee', 'feetotal', 'feescomm', 'commfee', 'commissionsfees', 'commissionfees'],
  sum: ['total', '合计', '总计'],
  commission: ['佣金', 'commission', 'commissions', 'comm', 'ibcommission'],
  platform: ['平台使用费', '平台费', 'platformfee', 'platformfees'],
  stamp: ['印花税', 'stampduty'],
  trading: ['交易费', 'tradingfee', 'tradingfees'],
  levy: ['交易征费', '证监会征费', 'transactionlevy', 'sfclevy', 'levy'],
  afrc: ['财汇局征费', 'afrclevy', 'afrctransactionlevy', 'frclevy'],
  settlement: ['交收费', '结算交收费', '结算费', 'settlementfee', 'settlementfees', 'ccassfee'],
};
for (const k of Object.keys(COLUMNS)) COLUMNS[k] = COLUMNS[k].map(norm);
const ITEMS = ['commission', 'platform', 'stamp', 'trading', 'levy', 'afrc', 'settlement'];
const FILL_WORDS = /成交|fill|exec|deal/;
const A_FEE = /fees?$|费$|税$|levy$|tax$|charges?$/;

function locate(head) {
  const full = head.map(norm);
  // "Price (USD)" and "Amount ($)" say the same as "Price" and "Amount".
  const bare = head.map((h) => norm(plain(h).replace(/\([^)]*\)/g, '')));
  const at = {};
  const taken = new Set();
  for (const [field, names] of Object.entries(COLUMNS)) {
    for (const n of names) {
      const i = [full.indexOf(n), bare.indexOf(n)].find((x) => x >= 0 && !taken.has(x));
      if (i !== undefined) { at[field] = i; taken.add(i); break; }
    }
  }
  at.extras = full.flatMap((h, i) => (!taken.has(i) && A_FEE.test(bare[i] || h) ? [i] : []));
  at.fills = 'qty' in at && FILL_WORDS.test(full[at.qty]);
  // "Total" is the sum of the fees when fee columns lead up to it, and an amount when none do.
  if ('sum' in at) {
    if (!('total' in at) && (at.extras.length || ITEMS.some((k) => k in at))) at.total = at.sum;
    else if (!('value' in at)) at.value = at.sum;
  }
  // One column called just "fees" is all there is to pay.
  if (!('total' in at) && at.extras.length === 1 && !ITEMS.some((k) => k in at)) [at.total] = at.extras.splice(0, 1);
  return at;
}

/** The first row that names the columns. Without a side column the sign of the quantity has to do. */
function header(rows) {
  for (const need of [['side', 'code', 'qty'], ['code', 'qty', 'price']]) {
    for (let i = 0; i < Math.min(rows.length, 30); i += 1) {
      const at = locate(rows[i]);
      const dated = 'time' in at || 'date' in at || 'ordered' in at;
      if (need.every((k) => k in at) && ('price' in at || 'value' in at) && (need[0] === 'side' || dated)) return { hi: i, at };
    }
  }
  return null;
}

/**
 * Text from the file's bytes: UTF-8, then the Chinese code pages Windows exports use. Big5 bytes
 * also decode as GB18030 without an error, into nonsense, so the reading kept is the first whose
 * header names the columns.
 */
export function decode(buffer) {
  const bytes = new Uint8Array(buffer);
  if (bytes[0] === 0xff && bytes[1] === 0xfe) return new TextDecoder('utf-16le').decode(bytes);
  let first = null;
  for (const enc of ['utf-8', 'gb18030', 'big5']) {
    let text;
    try {
      text = new TextDecoder(enc, { fatal: true }).decode(bytes);
    } catch { continue; }
    first = first ?? text;
    const rows = parseCSV(text.slice(0, 20000));
    if (header(rows) || isIbkr(rows)) return text;
  }
  return first ?? new TextDecoder('utf-8').decode(bytes);
}

/** Rows of cells; row i is line i + 1 of the file as long as no cell holds a line break. */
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
  return rows;
}

function guessSeparator(text) {
  // A title above the header has no separators of its own, so more than the first line votes.
  const top = text.split(/\r?\n/, 12).join('\n');
  const counts = [',', '\t', ';'].map((s) => [s, top.split(s).length]);
  counts.sort((a, b) => b[1] - a[1]);
  return counts[0][0];
}

const DEAD = /撤|失败|废单|拒绝|未成交|已过期|等待|待成交|待报|失效|删除|提交|cancel|reject|fail|expire|pending|working|submitted|queued|deleted|inactive|withdrawn|not filled|^open$/i;
const PARTLY = /部分|部成|partial/i;
const DONE = /^(?:(?:全部|完全)?已?成交|(?:fully )?filled|executed|completed?|done|traded)$/i;
const TOTALS = /^(?:(?:grand|sub)[ -]?total|total|合计|总计|小计)\s*(?:[:：]|$)/i;
const SLASHED = /^(\d{1,2})[/.-](\d{1,2})[/.-](?:\d{4}|\d{2})(?!\d)/;

/** Whether slashed dates put the day first: one above 12 anywhere in the file settles it. Without one, `unsure` is the first that could be two days. */
function dayFirst(cells) {
  let unsure = null;
  for (const c of cells) {
    const m = plain(c).match(SLASHED);
    if (m && +m[1] > 12) return { flip: true, unsure: null };
    if (m && +m[2] > 12) return { flip: false, unsure: null };
    if (m && m[1] !== m[2] && +m[1] !== +m[2]) unsure ??= m[0];
  }
  return { flip: false, unsure };
}

const PAIRS = /^(\d{2})[/.-](\d{2})[/.-](\d{2})(?!\d)/;

/** Whether 25/03/04 puts the year first: read the other way it would be long ago, or the year would change by the day. */
function yearFirst(cells) {
  const dates = cells.map((c) => plain(c)).filter((c) => SLASHED.test(c)).map((c) => c.match(PAIRS));
  if (!dates.length || !dates.every((m) => m && +m[1] >= 15 && +m[2] >= 1 && +m[2] <= 12)) return false;
  const kinds = (i) => new Set(dates.map((m) => m[i])).size;
  return dates.some((m) => +m[3] < 15) || kinds(1) < kinds(3);
}

const COMMA = /^[^\d.,]*\d{1,3}(?:\.\d{3})+,\d+\D*$|^[^\d.,]*\d+,(?:\d{1,2}|\d{4,})\D*$/;

/**
 * The rows with their numbers and dates in the forms the readers know: 1,5 as 1.5, 25/03/04 as
 * 2025/03/04, and of a Flex query's levels of detail only one, or its orders would count twice.
 */
function tidied(rows, at, head) {
  const level = head.findIndex((h) => norm(h) === 'levelofdetail');
  if (level >= 0) {
    const of = (r) => plain(r[level]).toUpperCase();
    const one = ['EXECUTION', 'ORDER'].find((x) => rows.some((r) => of(r) === x));
    if (one) rows = rows.map((r) => (of(r) && of(r) !== one ? [] : r));
  }
  const dated = ['time', 'date', 'ordered'].filter((k) => k in at).map((k) => at[k]);
  for (const i of dated) if (yearFirst(rows.map((r) => r[i] ?? ''))) rows = rows.map((r) => (PAIRS.test(plain(r[i])) ? r.with(i, `20${plain(r[i])}`) : r));
  const figures = [...new Set([...['qty', 'price', 'value', 'mult', 'total', ...ITEMS].filter((k) => k in at).map((k) => at[k]), ...at.extras])];
  const cells = rows.flatMap((r) => figures.map((i) => plain(r[i])));
  if (!cells.some((c) => COMMA.test(c))) return rows;
  // Beside a decimal comma, 1.200 is twelve hundred; 1.25 is a point after all.
  const everywhere = !cells.some((c) => /\.(?:\d{1,2}|\d{4,})\D*$/.test(c));
  const point = (c) => (everywhere || COMMA.test(plain(c)) ? plain(c).replace(/\./g, '').replace(',', '.') : c);
  return rows.map((r) => r.map((c, i) => (figures.includes(i) ? point(c) : c)));
}

/** Half of the last digit a price is printed with. */
const grain = (s) => 0.5 / 10 ** (plain(s).match(/\.(\d+)/)?.[1].length ?? 0);

const near = (a, b, by = 1e-6) => Math.abs(a - b) <= by * Math.max(Math.abs(a), Math.abs(b));

/**
 * Fills from a broker export. A row without a stock or side is a fill of the order above it. Futu
 * leaves the order's row empty or puts its first fill, or their sum, on it.
 */
function readTableOfFills(rows, where) {
  const found = header(rows);
  if (!found) throw new ReadError('columns', rows.find((r) => r.some((c) => c.trim())) ?? []);
  const { hi, at } = found;
  const out = {
    source: 'fills', base: '', start: null, end: null, trades: [], opening: null, closing: null, flows: [], moves: [], skipped: [],
  };
  out.repeats = 0;
  // Rows whose amount is not what their quantity and price make.
  out.amounts = 0;
  const seen = new Set();
  const cell = (r, k) => (k in at ? String(r.cells[at[k]] ?? '').trim() : '');
  const num = (r, k) => number(cell(r, k));

  const below = tidied(rows.slice(hi + 1), at, rows[hi]);
  const { flip, unsure } = dayFirst(below.map((r) => r[at.time ?? at.date ?? at.ordered] ?? '').concat(below.map((r) => r[at.date] ?? '')));
  if (unsure) out.dates = { read: 'mdy', example: unsure };
  const moment = (r) => when(cell(r, 'time'), flip)
    ?? (cell(r, 'date') ? when(`${cell(r, 'date')} ${cell(r, 'time')}`, flip) : null) ?? when(cell(r, 'ordered'), flip);

  const groups = [];
  below.forEach((cells, i) => {
    const said = cells.map((c) => plain(c)).filter(Boolean);
    // The header again is where another file was joined on.
    if (!said.length || cells.join('\u0000') === rows[hi].join('\u0000')) return;
    const r = { cells, row: hi + i + 2 };
    const own = cell(r, 'code') || cell(r, 'side');
    if (own ? TOTALS.test(plain(cell(r, 'code'))) || TOTALS.test(said[0]) : said.some((c) => TOTALS.test(c))) return;
    if (own) groups.push({ order: r, fills: [] });
    // Without a stock and side it is one more fill of the order above, when it has all a fill needs.
    else if (groups.length && moment(r) && num(r, 'price') > 0 && Math.abs(num(r, 'qty')) > 0) groups.at(-1).fills.push(r);
    else if (said.length > 1) out.skipped.push({ where, row: r.row, why: 'row' });
  });

  // "Type" may name the side, or only the kind of order or account; then the sign has to do.
  const sided = 'side' in at && groups.some((g) => sideOf(cell(g.order, 'side')));
  const minus = groups.some((g) => num(g.order, 'qty') < 0);

  groups.forEach((g, order) => {
    const o = g.order;
    const skip = (why) => out.skipped.push({ where, row: o.row, why });
    const status = cell(o, 'status');
    const dead = DEAD.test(plain(status)) && !PARTLY.test(plain(status));
    let ccy = currency(cell(o, 'currency'));
    const ask = { market: cell(o, 'market'), ccy, name: cell(o, 'name') };
    let k = instrument(cell(o, 'code'), ask);
    // Robinhood names the stock in one column and the contract in the next.
    const contract = k && !k.option ? parseOption(ask.name.toUpperCase()) : null;
    if (contract) k = instrument(ask.name, { ...ask, name: '' });
    if (!k) { skip(cell(o, 'code') ? 'symbol' : 'unreadable'); return; }
    ccy = ccy || nativeCurrency(k);
    const signed = num(o, 'qty');
    const side = sided ? sideOf(cell(o, 'side')) : minus ? Math.sign(signed) || 0 : 0;
    if (!side) { skip(dead ? 'cancelled' : 'side'); return; }
    const [all, average] = cell(o, 'summary').split('@').map(number);
    const told = cell(o, 'summary').includes('@') && all >= 0;
    const partly = status && !DONE.test(plain(status));
    // Nothing but the status says whether this one was filled.
    if (partly && !at.fills && !g.fills.length && !told) { skip(dead ? 'cancelled' : 'status'); return; }
    let list = g.fills;
    if (list.length) {
      const own = Math.abs(num(o, 'qty'));
      const beneath = list.reduce((a, r) => a + (Math.abs(num(r, 'qty')) || 0), 0);
      // The order's own row is one more fill unless it adds up the ones below it.
      // One that was not filled whole asked for more than the fills below it.
      const extra = all > 0 ? near(own + beneath, all) : !near(own, beneath) && (at.fills || !partly);
      if (own > 0 && extra) list = [o, ...list];
    } else list = [o];
    const parts = list.map((r) => {
      // "100@180.5" is what was filled; without fills below, a plain quantity is only what was asked for.
      const summed = told && !g.fills.length && !(at.fills && Math.abs(num(r, 'qty')) > 0);
      const qty = summed ? all : Math.abs(num(r, 'qty'));
      const price = summed ? average : num(r, 'price');
      const value = summed ? NaN : Math.abs(num(r, 'value'));
      return { r, qty, price, value, at: moment(r) ?? moment(o) };
    }).filter((p) => p.qty > 0 && p.value !== 0 && (p.price > 0 || p.value > 0) && p.at);
    const none = at.fills && !(Math.abs(num(o, 'qty')) > 0) && !(status && !partly);
    if (!parts.length) { skip(dead || none || (told && !all) ? 'cancelled' : moment(o) ? 'number' : 'date'); return; }
    if (parts.some((p) => Number.isNaN(multiple(k, p.value, p.qty, p.price, num(p.r, 'mult'))))) { skip('multiplier'); return; }
    for (const p of parts) {
      const line = p.r.cells.join('\u0000');
      if (seen.has(line)) out.repeats += 1; else seen.add(line);
    }

    const total = 'total' in at ? feeOf(cell(o, 'total')) ?? 0 : 0;
    for (const p of parts) {
      const size = sizeOf(k, p, num(p.r, 'mult'));
      const base = p.qty * p.price * size;
      const slack = Math.max(0.05 * base, p.qty * size * grain(cell(p.r, 'price')), 1.5 * total, ccy === 'HKD' || ccy === 'CNY' ? 200 : 30);
      if (p.value > 0 && p.price > 0 && size > 0 && Math.abs(p.value - base) > slack) { p.value = NaN; out.amounts += 1; }
    }
    const made = parts.map((p) => trade(k, p.at, side, { ...p, mult: num(p.r, 'mult'), fee: null, ccy }));
    const worth = made.reduce((a, t) => a + t.value, 0);
    // Fees may sit on the order row, once for all its fills: spread them by value.
    const paid = (r, t, i) => {
      const own = feeOf(r.cells[i]);
      if (own !== null && (r !== o || list.length === 1)) return own;
      if (r === o && list.some((x) => x !== o && feeOf(x.cells[i]) !== null)) return own;
      const shared = feeOf(o.cells[i]);
      return shared === null ? null : shared * (t.value / worth);
    };
    made.forEach((t, j) => {
      const { r } = parts[j];
      const item = (name) => (name in at ? paid(r, t, at[name]) : null);
      const lines = Object.fromEntries(ITEMS.map((name) => [name, item(name)]));
      const others = at.extras.map((i) => paid(r, t, i));
      const other = others.reduce((a, x) => a + x, 0);
      if (ITEMS.some((name) => lines[name] !== null) && t.market === 'HK' && !t.option) {
        // A line the export leaves out was still charged. Futu has one levy column for both levies.
        const law = statutory(t.value, t.day, { fund: isFund(t.code), warrant: isWarrant(t.code) });
        const line = (name, by) => (name in at ? lines[name] ?? 0 : by);
        t.items = {
          stamp: line('stamp', law.stamp),
          exchange: line('trading', law.exchange) + line('levy', law.sfc) + line('afrc', 'levy' in at ? 0 : law.afrc) + line('settlement', law.settlement),
          broker: lines.commission + lines.platform + other,
        };
        t.fee = t.items.stamp + t.items.exchange + t.items.broker;
      } else if ([...Object.values(lines), ...others].some((x) => x !== null)) t.fee = ITEMS.reduce((a, name) => a + lines[name], other);
      t.fee = item('total') ?? t.fee;
      // The lines add up to the fee; what the file does not name is the broker's.
      if (t.items && item('total') !== null) t.items.broker = Math.max(t.fee - t.items.stamp - t.items.exchange, 0);
      // An amount that already has the fee in it is not the gross one.
      const gross = t.qty * t.price * t.mult;
      if (t.fee > 0.01 && Math.abs(t.value - (gross + side * t.fee)) < 0.006 && Math.abs(t.value - gross) > 0.006) t.value = gross;
      t.order = order;
      out.trades.push(t);
    });
  });
  const dollars = plainStrikes(groups.flatMap((g) => [cell(g.order, 'code'), cell(g.order, 'name')]));
  if (dollars !== null) out.trades = out.trades.map((t) => (t.option?.plain ? struck(t, dollars ? t.option.plain : t.option.strike) : t));
  return finish(out);
}

// ------------------------------------------------------------------ which one is it

/** The ledger of one file. `name` is only for messages; what the file is comes from its content. */
export async function readFile(name, buffer) {
  const bytes = new Uint8Array(buffer);
  if (!bytes.length) throw new ReadError('empty', name);
  const kind = magic(bytes);
  if (kind === 'pdf') throw new ReadError('pdf', name);
  if (kind) {
    const sheets = await readXlsx(buffer);
    if (sheets.some((s) => SHEETS.trades.test(plain(s.name)) || SHEETS.positions.test(plain(s.name)))) return readAnnual(sheets);
    const sheet = sheets.find((s) => header(s.rows)) ?? sheets.find((s) => s.rows.length) ?? { name: '', rows: [] };
    return readTableOfFills(sheet.rows, sheet.name);
  }
  const rows = parseCSV(decode(buffer).replace(/^\uFEFF/, ''));
  return isIbkr(rows) ? readIbkr(rows) : readTableOfFills(rows, 'fills');
}
