// The cells of an .xlsx workbook as text: a zip of XML parts, read with what the browser already
// has. Brokers write these files with different libraries, so only the parts of the format that
// carry values are read and everything else is skipped.

export class ReadError extends Error {
  constructor(code, detail) { super(code); this.code = code; this.detail = detail; }
}

const utf8 = new TextDecoder('utf-8');

export async function inflate(bytes, format) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream(format));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

/** What the first bytes say a file is: 'zip', 'ole' (an old .xls, or a locked .xlsx), 'pdf' or null. */
export function magic(bytes) {
  const [a, b, c, d] = bytes;
  if (a === 0x50 && b === 0x4b) return 'zip';
  if (a === 0xd0 && b === 0xcf && c === 0x11 && d === 0xe0) return 'ole';
  if (a === 0x25 && b === 0x50 && c === 0x44 && d === 0x46) return 'pdf';
  return null;
}

/**
 * The entries of a zip, by path. Sizes come from the directory at the end of the file: a writer that
 * streams its entries leaves them out of the header in front of each one.
 */
function entries(bytes) {
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let end = bytes.length - 22;
  while (end >= 0 && v.getUint32(end, true) !== 0x06054b50) end -= 1;
  if (end < 0) throw new ReadError('xlsx', 'no zip directory');
  let count = v.getUint16(end + 10, true);
  let at = v.getUint32(end + 16, true);
  if ((count === 0xffff || at === 0xffffffff) && end >= 20 && v.getUint32(end - 20, true) === 0x07064b50) {
    const big = Number(v.getBigUint64(end - 12, true));
    count = Number(v.getBigUint64(big + 32, true));
    at = Number(v.getBigUint64(big + 48, true));
  }
  const out = new Map();
  for (let i = 0; i < count; i += 1) {
    if (v.getUint32(at, true) !== 0x02014b50) throw new ReadError('xlsx', 'broken zip directory');
    const nameLength = v.getUint16(at + 28, true);
    const extraLength = v.getUint16(at + 30, true);
    const e = {
      flags: v.getUint16(at + 8, true), method: v.getUint16(at + 10, true),
      size: v.getUint32(at + 20, true), start: v.getUint32(at + 42, true),
    };
    const extra = at + 46 + nameLength;
    // Sizes too long for 32 bits, or written long by habit, sit in the zip64 field in this order.
    for (let x = extra; x + 4 <= extra + extraLength; x += 4 + v.getUint16(x + 2, true)) {
      if (v.getUint16(x, true) !== 1) continue;
      let p = x + 4;
      if (v.getUint32(at + 24, true) === 0xffffffff) p += 8;
      if (e.size === 0xffffffff) { e.size = Number(v.getBigUint64(p, true)); p += 8; }
      if (e.start === 0xffffffff) e.start = Number(v.getBigUint64(p, true));
    }
    out.set(utf8.decode(bytes.subarray(at + 46, extra)).replace(/\\/g, '/').replace(/^\//, '').toLowerCase(), e);
    at = extra + extraLength + v.getUint16(at + 32, true);
  }
  return out;
}

async function part(bytes, e) {
  if (e.flags & 1) throw new ReadError('password');
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const from = e.start + 30 + v.getUint16(e.start + 26, true) + v.getUint16(e.start + 28, true);
  const body = bytes.subarray(from, from + e.size);
  if (e.method === 0) return utf8.decode(body);
  if (e.method === 8) return utf8.decode(await inflate(body, 'deflate-raw'));
  throw new ReadError('xlsx', `zip method ${e.method}`);
}

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };

function unescape(s) {
  if (!s.includes('&')) return s;
  return s.replace(/&(#x?[0-9a-f]+|\w+);/gi, (all, e) => {
    if (e[0] !== '#') return ENTITIES[e] ?? all;
    const code = /^#x/i.test(e) ? parseInt(e.slice(2), 16) : Number(e.slice(1));
    return code <= 0x10ffff ? String.fromCodePoint(code) : all;
  });
}

const NAME_END = /[\s/]/;

/** Walk XML, calling open(name, attr, closed), close(name) and text(string); prefixes are dropped. */
function walk(xml, { open, close = () => {}, text = () => {} }) {
  let i = 0;
  for (;;) {
    const lt = xml.indexOf('<', i);
    if (lt < 0) return;
    if (lt > i) text(unescape(xml.slice(i, lt)));
    if (xml.startsWith('<![CDATA[', lt)) {
      const to = xml.indexOf(']]>', lt);
      if (to < 0) return;
      text(xml.slice(lt + 9, to));
      i = to + 3;
      continue;
    }
    if (xml.startsWith('<!--', lt)) {
      const to = xml.indexOf('-->', lt);
      if (to < 0) return;
      i = to + 3;
      continue;
    }
    let gt = xml.indexOf('>', lt);
    // A quoted attribute may hold a ">" of its own.
    while (gt >= 0 && (xml.slice(lt, gt).split('"').length % 2 === 0)) gt = xml.indexOf('>', gt + 1);
    if (gt < 0) return;
    i = gt + 1;
    const c = xml[lt + 1];
    if (c === '?' || c === '!') continue;
    const tag = xml.slice(lt + (c === '/' ? 2 : 1), gt);
    const cut = tag.search(NAME_END);
    const name = (cut < 0 ? tag : tag.slice(0, cut)).replace(/^.*:/, '');
    if (c === '/') { close(name); continue; }
    const closed = tag.endsWith('/');
    open(name, (key) => attribute(tag, key), closed);
    if (closed) close(name);
  }
}

function attribute(tag, key) {
  const m = tag.match(new RegExp(`(?:^|[\\s:])${key}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`));
  return m ? unescape(m[1] ?? m[2]) : null;
}

/** The strings the cells point to, without the reading aids Japanese and Chinese text can carry. */
function sharedStrings(xml) {
  const out = [];
  let on = false;
  let aside = false;
  let s = '';
  walk(xml, {
    open(name) {
      if (name === 'si') s = '';
      else if (name === 't') on = !aside;
      else if (name === 'rPh') aside = true;
    },
    close(name) {
      if (name === 'si') out.push(s);
      else if (name === 't') on = false;
      else if (name === 'rPh') aside = false;
    },
    text(t) { if (on) s += t; },
  });
  return out;
}

const isDateId = (id) => (id >= 14 && id <= 22) || (id >= 27 && id <= 36) || (id >= 45 && id <= 47) || (id >= 50 && id <= 58);

/** For each cell style, whether it shows a number as a date or time. */
function dateStyles(xml) {
  const custom = new Map();
  const out = [];
  let inside = false;
  walk(xml, {
    open(name, attr) {
      if (name === 'numFmt') {
        // Quoted text, [Red] and escaped letters are not date codes; [h] is an hour count and is.
        const code = (attr('formatCode') || '').replace(/"[^"]*"|\\.|_.|\*.|\[(?!h+\]|m+\]|s+\])[^\]]*\]/gi, '');
        custom.set(Number(attr('numFmtId')), /[ymdhs]/i.test(code) && !/general/i.test(code));
      } else if (name === 'cellXfs') inside = true;
      else if (name === 'xf' && inside) {
        const id = Number(attr('numFmtId') || 0);
        out.push(custom.get(id) ?? isDateId(id));
      }
    },
    close(name) { if (name === 'cellXfs') inside = false; },
  });
  return out;
}

/** An Excel day count as 'YYYY-MM-DD', with the time when it has one, or the time alone below one day. */
export function fromSerial(n, since1904 = false) {
  const seconds = Math.round(n * 86400);
  const day = Math.floor(seconds / 86400);
  // Excel counts a 29 February 1900 that never was, so days before it sit one off.
  const ms = Date.UTC(since1904 ? 1904 : 1899, since1904 ? 0 : 11, since1904 ? 1 : day < 60 ? 31 : 30) + seconds * 1000;
  const iso = new Date(ms).toISOString();
  if (day === 0 && !since1904) return iso.slice(11, 19);
  return seconds % 86400 ? `${iso.slice(0, 10)} ${iso.slice(11, 19)}` : iso.slice(0, 10);
}

function columnOf(ref) {
  let n = 0;
  for (let i = 0; i < ref.length; i += 1) {
    const c = ref.charCodeAt(i) & 0xdf;
    if (c < 65 || c > 90) break;
    n = n * 26 + c - 64;
  }
  return n - 1;
}

function sheetRows(xml, strings, dates, since1904) {
  const rows = [];
  let row = null;
  let col = -1;
  let type = 'n';
  let style = 0;
  let value = '';
  let on = false;
  let aside = false;
  const show = () => {
    if (type === 's') return strings[Number(value)] ?? '';
    if (type !== 'n' || value === '') return value;
    const n = Number(value);
    if (!Number.isFinite(n)) return value;
    return dates[style] && n >= 0 && n < 2958466 ? fromSerial(n, since1904) : String(n);
  };
  walk(xml, {
    open(name, attr) {
      if (name === 'row') {
        const at = Number(attr('r')) || rows.length + 1;
        while (rows.length < at - 1 && rows.length < 1048576) rows.push([]);
        row = [];
        rows.push(row);
        col = -1;
      } else if (name === 'c') {
        const ref = attr('r');
        col = ref ? columnOf(ref) : col + 1;
        type = attr('t') || 'n';
        style = Number(attr('s') || 0);
        value = '';
      } else if (name === 'v' || name === 't') on = !aside;
      else if (name === 'rPh') aside = true;
    },
    close(name) {
      if (name === 'v' || name === 't') on = false;
      else if (name === 'rPh') aside = false;
      else if (name === 'c' && row && col >= 0 && col < 16384) {
        while (row.length < col) row.push('');
        row[col] = show();
      }
    },
    text(t) { if (on) value += t; },
  });
  return rows;
}

const resolve = (target) => (target.startsWith('/') ? target.slice(1) : `xl/${target.replace(/^\.\//, '')}`).toLowerCase();

/** Every sheet of a workbook, in its own order; row i of `rows` is row i + 1 of the sheet. */
export async function readXlsx(buffer) {
  const bytes = new Uint8Array(buffer);
  const kind = magic(bytes);
  if (kind === 'ole') {
    // A locked workbook is an old-style container around the encrypted one, and names it so.
    const name = 'EncryptedPackage';
    const locked = new TextDecoder('utf-16le').decode(bytes.subarray(0, bytes.length & ~1)).includes(name);
    throw new ReadError(locked ? 'password' : 'xls');
  }
  if (kind !== 'zip') throw new ReadError('xlsx', 'not a zip');
  try {
    const files = entries(bytes);
    const read = async (path) => (files.has(path) ? part(bytes, files.get(path)) : '');
    const book = await read('xl/workbook.xml');
    if (!book) throw new ReadError('xlsx', 'no workbook inside');
    const [rels, shared, styles] = await Promise.all(['xl/_rels/workbook.xml.rels', 'xl/sharedstrings.xml', 'xl/styles.xml'].map(read));
    const targets = new Map();
    walk(rels, { open(name, attr) { if (name === 'Relationship') targets.set(attr('Id'), resolve(attr('Target') || '')); } });
    const sheets = [];
    let since1904 = false;
    walk(book, {
      open(name, attr) {
        if (name === 'workbookPr') since1904 = /^(1|true)$/.test(attr('date1904') || '');
        else if (name === 'sheet') sheets.push({ name: attr('name') || '', path: targets.get(attr('id')) || `xl/worksheets/sheet${sheets.length + 1}.xml` });
      },
    });
    const strings = sharedStrings(shared);
    const dates = dateStyles(styles);
    return await Promise.all(sheets.map(async (s) => ({ name: s.name, rows: sheetRows(await read(s.path), strings, dates, since1904) })));
  } catch (e) {
    if (e instanceof ReadError) throw e;
    throw new ReadError('xlsx', String(e?.message || e));
  }
}
