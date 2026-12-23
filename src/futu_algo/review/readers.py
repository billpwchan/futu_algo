"""Read a broker's file into a :class:`~futu_algo.review.ledger.Ledger`.

What the file is comes from what is in it, never from its name: Futu's annual statement (a
workbook with a 交易流水 sheet), an IBKR activity statement (``Statement,Header,…`` lines), or any
table with a row of column names that says side, code, quantity and price. One unreadable row
never stops the rest; it goes to ``skipped``.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator
from datetime import date, datetime, timedelta
from datetime import time as clock
from pathlib import Path
from typing import Any

import openpyxl

from futu_algo.review.fees import counter_currency, hk_fees
from futu_algo.review.ledger import (
    Book,
    Flow,
    FlowKind,
    Ledger,
    Market,
    Move,
    MoveKind,
    Option,
    Position,
    ReviewError,
    Security,
    Side,
    Skipped,
    Trade,
    busiest_currency,
    in_order,
    struck,
)

Row = list[Any]

# --------------------------------------------------------------------------- cells

_SIMPLIFIED = str.maketrans(
    "時類總數額價幣種稱號碼賬帳戶備註開倉賣買轉換證權進產資費變動應計場間覽細紅債構貨贖購獎勵併後滬監會單態狀稅徵財匯結敗廢絕過強現盤圓億對銀據內訂訊規紐約續減刪別騰虛擬東",
    "时类总数额价币种称号码账账户备注开仓卖买转换证权进产资费变动应计场间览细红债构货赎购奖励并后沪监会单态状税征财汇结败废绝过强现盘圆亿对银据内订讯规纽约续减删别腾虚拟东",
)


def _text(cell: Any) -> str:
    if cell is None:
        return ""
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)
    return unicodedata.normalize("NFKC", str(cell)).strip()


def _plain(cell: Any) -> str:
    """Comparable wording: simplified characters, lower case."""
    return _text(cell).lower().translate(_SIMPLIFIED)


def _norm(cell: Any) -> str:
    return re.sub(r"[\s_():@./$&*-]", "", _plain(cell))


def _number(cell: Any) -> float | None:
    if isinstance(cell, (int, float)) and not isinstance(cell, bool):
        return float(cell) if math.isfinite(cell) else None
    s = re.sub(r"HK\$|US\$|HKD|USD|CNH|CNY|RMB|港元|港币|港幣|美元|股|[,\s$¥]", "", _text(cell), flags=re.I)
    s = s.replace("−", "-")
    negative = s.startswith("(") and s.endswith(")")
    try:
        x = float(s[1:-1] if negative else s)
    except ValueError:
        return None
    if not math.isfinite(x):
        return None
    return -x if negative else x


_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def moment(cell: Any, day_first: bool = False) -> tuple[date, str] | None:
    """The day and time a cell names, read as written: no time zone moves it."""
    if isinstance(cell, datetime):
        return cell.date(), "" if cell.time() == clock() else f"{cell:%H:%M:%S}"
    if isinstance(cell, date):
        return cell, ""
    if isinstance(cell, (int, float)) and 20000 < cell < 80000:  # a spreadsheet's day number
        return moment(datetime(1899, 12, 30) + timedelta(seconds=round(cell * 86400)))
    s = _text(cell)
    y = m = d = 0
    if hit := (re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", s)
               or re.match(r"(\d{4})(\d{2})(\d{2})(?=\D|\d{6}$|$)", s)):
        y, m, d = (int(x) for x in hit.groups())
    elif hit := re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)", s):
        a, b, y = (int(x) for x in hit.groups())
        m, d = (b, a) if day_first or a > 12 else (a, b)
    elif hit := re.search(r"(\d{1,2})[- ]?([a-z]{3})[a-z]*[-, ]*(\d{4}|\d{2})(?!\d)", s, re.I):
        d, m, y = int(hit[1]), _MONTHS.get(hit[2].lower(), 0), int(hit[3])
    elif hit := re.search(r"([a-z]{3})[a-z]*\.? (\d{1,2}),? (\d{4})", s, re.I):
        m, d, y = _MONTHS.get(hit[1].lower(), 0), int(hit[2]), int(hit[3])
    if not hit:
        return None
    rest = s[hit.end():]
    try:
        day = date(y + 2000 if y < 100 else y, m, d)
    except ValueError:
        return None
    if hm := re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", rest):
        hour, minute, second = int(hm[1]), int(hm[2]), int(hm[3] or 0)
        if hour < 12 and re.search(r"pm|下午", rest, re.I):
            hour += 12
        elif hour == 12 and re.search(r"am|上午", rest, re.I):
            hour = 0
    elif hm := re.fullmatch(r"[;, T]*(\d{2})(\d{2})(\d{2})", rest):
        hour, minute, second = int(hm[1]), int(hm[2]), int(hm[3])
    else:
        return day, ""
    return day, f"{hour:02d}:{minute:02d}:{second:02d}" if hour < 24 and minute < 60 and second < 60 else ""


def _day(cell: Any) -> date | None:
    at = moment(cell)
    return at[0] if at else None


def _currency(cell: Any) -> str:
    s = _plain(cell)
    for word, ccy in (("港", "HKD"), ("hk", "HKD"), ("美", "USD"), ("us", "USD"), ("人民币", "CNY"), ("rmb", "CNY"),
                      ("离岸", "CNY"), ("cnh", "CNY"), ("新加坡", "SGD"), ("日", "JPY")):
        if word in s:
            return ccy
    return s.upper() if re.fullmatch(r"[a-z]{3}", s) else ""


# --------------------------------------------------------------------------- what was traded

_ELSEWHERE = re.compile(
    r"hkcc|^(?:sh|sz|cn)|sse|szse|沪|深|a股|sg|新加坡|jp|日本|tse|lse|ibis|xetra|aeb|sbf|ebs|asx|venture|北交")
_PREFIX = re.compile(r"^(HK|US|SH|SZ|SG|JP|CN|AU|CA|MY)[.:](?=.)|^(SEHK|HKEX|HKG|NASDAQ|NYSE|AMEX|ARCA):\s*(?=.)")
_SUFFIX = re.compile(r"\.(HK|US|SH|SZ|SS|SG|SI|JP|CN|TO|AX|L)$")


def _listed(code: str, hint: str, exchange: str, ccy: str) -> Market | None:
    """The market whose prices this code belongs to; None is a listing the price table lacks."""
    ex = _plain(exchange)
    if hint:
        return "HK" if hint == "HK" else "US" if hint == "US" else None
    if ex and _ELSEWHERE.search(ex):
        return None
    if re.search(r"hk|港", ex):
        return "HK"
    if code.isdigit():
        return "HK" if len(code) <= 5 and ccy in ("", "HKD", "USD", "CNH", "CNY") else None
    return "US" if ccy in ("", "USD") else None


def _option(s: str) -> Option | None:
    """An option in any of the ways brokers write one: AAPL250117C00200000, AAPL 17JAN25 200 C, …"""
    root = right = ""
    expiry: date | None = None
    strike = 0.0
    plain: float | None = None
    try:
        if m := re.fullmatch(r"([-.]?)([A-Z][A-Z0-9.]{0,6}?)\s*(\d{6})([CP])(\d+(?:\.\d+)?)", s):
            lead, root, ymd, right, digits = m.groups()
            expiry = datetime.strptime(ymd, "%y%m%d").date()
            strike = float(digits)
            # OCC and Futu write thousandths; Fidelity (-AAPL250117C200) and others the plain strike.
            if not lead and "." not in digits and (len(digits) == 8 or strike >= 500):
                plain = strike if len(digits) < 5 else None
                strike /= 1000
        elif m := re.fullmatch(r"([A-Z0-9.]+) (\d{1,2}[A-Z]{3}\d{2}) ([\d.]+) ([CP])", s):
            root, ymd, right = m[1], m[2], m[4]
            expiry, strike = _day(ymd), float(m[3])
        elif m := re.fullmatch(r"([A-Z0-9.]+) (\d{1,2}/\d{1,2}/\d{4}) ([\d.]+) ([CP])", s):
            root, right = m[1], m[4]
            expiry, strike = _day(m[2]), float(m[3])
        elif m := re.fullmatch(r"([A-Z0-9.]+) (\d{1,2}/\d{1,2}/\d{4}) (CALL|PUT) \$?([\d.]+)", s):
            root, right = m[1], m[3][0]
            expiry, strike = _day(m[2]), float(m[4])
        elif m := re.fullmatch(r"([A-Z0-9.]+) (\d{6}) ([CP]) ([\d.]+)", s):
            root, right = m[1], m[3]
            expiry, strike = datetime.strptime(m[2], "%y%m%d").date(), float(m[4])
    except ValueError:
        return None
    if expiry is None:
        return None
    return Option(root, expiry, "C" if right == "C" else "P", strike, plain)


_COMPACT = re.compile(r"[A-Z][A-Z0-9.]{0,6}?\s*\d{6}[CP](\d+(?:\.\d+)?)")


def _settle_strikes(trades: list[Trade], codes: Iterable[Any]) -> None:
    """A file writes all its strikes one way: C200 or C7.5 says plainly, C100000 in thousandths. When
    nothing in it says, the review asks the price of the stock."""
    digits = [m[1] for m in (_COMPACT.search(_text(c).upper()) for c in codes) if m]
    plain = any("." in d or float(d) < 500 for d in digits)
    if plain == any("." not in d and len(d) > 4 for d in digits):
        return
    for x in trades:
        if (option := x.security.option) and option.plain:
            x.security = struck(x.security, option.plain if plain else option.strike)


def security(cell: Any, exchange: Any = "", ccy: str = "", name: Any = "") -> Security | None:
    """The stock or option a cell names: ``00700(腾讯控股)``, ``HK.00700``, ``AAPL``, ``BRK B`` …"""
    raw = _text(cell)
    label = _text(name)
    head, bracket, inside = raw.partition("(")
    if bracket:
        raw, label = head.strip(), label or inside.rstrip(") ").strip()
    code = raw.upper()
    hint = ""
    if m := _PREFIX.match(code):
        hint = m[1] or ("HK" if m[2] in ("SEHK", "HKEX", "HKG") else "US")
        code = code[m.end():]
    opt = _option(code)
    if opt is None and " " in code:
        first, rest = code.split(None, 1)
        # "BRK B" and "BAC PRB" are share classes; anything else after a space is the name.
        if (opt := _option(first)) is not None or not re.fullmatch(r"[A-Z]|PR[A-Z]?|WS[A-Z]?|RT|WT", rest):
            code, label = first, label or raw.split(None, 1)[1].strip()
    ex = _text(exchange)
    if opt is not None:
        hk = hint == "HK" or (not hint and (bool(re.search(r"hk|港", _plain(ex))) or ccy == "HKD"))
        market: Market | None = "HK" if hk else "US" if hint in ("", "US") and ccy in ("", "USD") else None
        return Security(opt.key, market, opt.key, label, opt)
    if m := _SUFFIX.search(code):
        hint, code = m[1], code[:m.start()]
    code = re.sub(r"[ /-](?=[A-Z]+$)", ".", code)
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.]*", code):
        return None
    market = _listed(code, hint, ex, ccy)
    if market == "HK" and code.isdigit() and len(code) <= 5:
        return Security(f"{int(code):05d}.HK", "HK", f"{int(code):05d}", label)
    if market == "US" and not code.isdigit():
        return Security(code, "US", code, label)
    return Security(f"{code}.{hint or ccy or _norm(ex).upper() or '?'}", None, code, label)


def side_of(cell: Any) -> Side | None:
    s = re.sub(r"^(?:you|证券|股票|融资|融券|担保品|信用|普通|强制|强平|平仓|开仓|限价|市价|现)+", "", _norm(cell))
    if re.match(r"买|buy|bought|bot|cover|shortcover", s) or s in ("b", "bto", "btc"):
        return 1
    if re.match(r"卖|沽|sell|sold|sld|short(?!term)", s) or s in ("s", "ss", "sto", "stc"):
        return -1
    return None


def _multiplier(value: float | None, qty: float, price: float | None) -> float:
    """The contract size a gross amount implies; 1 when it implies none."""
    if value and price and qty:
        x = abs(value) / (qty * price)
        if round(x) >= 1 and abs(x - round(x)) <= 0.01 * x:
            return float(round(x))
    return 1.0


def _contract(sec: Security, told: float | None, value: float | None, qty: float, price: float | None) -> float | None:
    """Shares in one unit: as told, as the amount implies, or a US contract's hundred. A Hong Kong
    contract has no usual size, so without either there is no telling."""
    if told:
        return told
    if not sec.option:
        return 1.0
    if value and price:
        return _multiplier(value, qty, price)
    return 100.0 if sec.market == "US" else None


_CLOCK = re.compile(r"\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?")
_ASIA = re.compile(r"\b(?:hkt|sgt)\b|香港|北京|新加坡")
_NEW_YORK = re.compile(r"\be[sd]?t\b|美东|纽约")
_ZONE = re.compile(r"\b(?:e[sd]?t|[cmp][sd]?t|hkt|sgt|gmt|utc)\b|美东|纽约|香港|北京|夏令|冬令")


def _bare_clock(x: Trade, *cells: Any) -> bool:
    """A US trade with a time of day and no word on whose. A file of plain dates may write them
    all as midnight, which is no time of day."""
    if x.security.market != "US" or x.time in ("", "00:00:00"):
        return False
    for s in map(_plain, cells):
        rest = s[m.end():] if (m := _CLOCK.search(s)) else ""
        if _ZONE.search(s) or re.match(r"\s*(?:z\b|[+-]\d)", rest):
            return False
    return True


def _to_its_market(x: Trade, *cells: Any) -> None:
    """A trade with its clock named goes by the day of its own market: moomoo Singapore writes a night in
    New York with two dates."""
    told = " ".join(map(_plain, cells))
    hours = -12 if x.security.market == "US" and _ASIA.search(told) else 12 if x.security.market == "HK" and _NEW_YORK.search(told) else 0
    if hours and x.time not in ("", "00:00:00"):
        _shift(x, hours)


def _shift(x: Trade, hours: int) -> None:
    at = datetime.combine(x.day, clock.fromisoformat(x.time)) + timedelta(hours=hours)
    x.day, x.time = at.date(), f"{at:%H:%M:%S}"


def _to_new_york(trades: list[Trade]) -> None:
    """Put the trades of a file kept on a Hong Kong clock on New York's: one night's session has two
    dates there, and a trade after midnight belongs to the day before."""
    new_york = sum("09:30:00" <= x.time < "16:00:00" for x in trades)
    hong_kong = sum(x.time >= "21:30:00" or x.time < "05:00:00" for x in trades)
    if hong_kong <= new_york:
        return
    for x in trades:
        _shift(x, -12)


def _repeats(rows: list[Row]) -> int:
    """How many of the rows are an earlier one over again."""
    seen = Counter(tuple(map(_text, row)) for row in rows)
    return sum(n - 1 for n in seen.values())


# --------------------------------------------------------------------------- entry


def read_file(path: Path) -> Ledger:
    try:
        return read(path.read_bytes())
    except FileNotFoundError:
        raise ReviewError("no_file", path=str(path)) from None
    except OSError as exc:
        raise ReviewError("open", path=str(path), detail=exc.strerror or str(exc)) from None


def read(data: bytes) -> Ledger:
    if not data.strip():
        raise ReviewError("empty")
    if data[:4] == b"PK\x03\x04":
        return _workbook(data)
    if data[:4] == b"%PDF":
        raise ReviewError("pdf")
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ReviewError("xls")
    return _delimited(data)


def _workbook(data: bytes) -> Ledger:
    try:
        # Not read_only: Futu's files declare a wrong sheet size, and that mode believes it.
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:
        raise ReviewError("xlsx") from exc
    sheets = {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    if any("交易流水" in _plain(name) for name in sheets):
        ledger = _Annual(sheets).read()
    else:
        found = next((rows for rows in sheets.values() if _header(rows)), None)
        if found is None:
            raise _unreadable([rows for rows in sheets.values() if rows])
        ledger = _fills(found)
    return _with_trades(ledger)


def _delimited(data: bytes) -> Ledger:
    tried: list[list[Row]] = []
    codecs = ["utf-16"] if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "gb18030", "big5hkscs"]
    for codec in codecs:
        # Big5 bytes also decode as GB18030 without an error, into nonsense, so the reading kept is
        # the first whose header names the columns.
        try:
            text = data.decode(codec)
        except UnicodeError:
            continue
        rows = _split(text)
        # One section saved by itself has no title; its own header says whose it is.
        if any(r[:2] in (["Statement", "Header"], ["Statement", "Data"]) or r[:3] == ["Trades", "Header", "DataDiscriminator"] for r in rows[:50]):
            return _with_trades(_Ibkr(rows).read())
        if sum(len(r) > 2 and r[1] in ("Header", "Data") for r in rows[:20]) > 5:
            raise ReviewError("ibkr_language")
        if _header(rows):
            return _with_trades(_fills(rows))
        tried.append(rows)
    raise _unreadable(tried[:1])


def _split(text: str) -> list[Row]:
    first = text.lstrip("\r\n").split("\n", 1)[0]
    by_width = sorted((",", "\t", ";"), key=lambda s: -first.count(s))
    best: list[Row] = []
    for sep in by_width:
        try:
            rows: list[Row] = [r for r in csv.reader(io.StringIO(text, newline=""), delimiter=sep)
                               if any(c.strip() for c in r)]
        except csv.Error:
            continue
        if _header(rows):
            return rows
        best = best or rows
    return best


def _with_trades(ledger: Ledger) -> Ledger:
    if not ledger.trades:
        raise ReviewError("no_trades")
    return ledger


def _unreadable(tables: list[list[Row]]) -> ReviewError:
    """Name the columns found. A row with a number or a date in it is somebody's trade, not a
    header, and is never repeated back."""
    for rows in tables:
        for row in rows[:30]:
            cells = [c for c in map(_text, row) if c]
            if len(cells) >= 2 and not any(re.search(r"\d", c) or len(c) > 30 for c in cells):
                return ReviewError("columns", columns=", ".join(cells[:12]) + (" …" if len(cells) > 12 else ""))
    return ReviewError("no_header")


# --------------------------------------------------------------------------- Futu annual statement


class _Annual:
    """Futu and moomoo's yearly workbook: holdings and cash at both ends, trades, money in and out."""

    def __init__(self, sheets: dict[str, list[Row]]) -> None:
        self.skipped: list[Skipped] = []
        self.repeats = 0
        names = list(sheets)
        # A futures account adds its own sheets under the same names; this review is of securities.
        ours = [n for n in names if "证券" in _plain(n)] or names
        self.sheets = {n: sheets[n] for n in ours}
        for n in names:
            if n not in ours and "交易流水" in _plain(n):
                self.skipped += [Skipped(n, i, "kind") for i, r in enumerate(sheets[n], 1) if i > 1 and any(r)]
        self.info = next((sheets[n] for n in names if "账户信息" in _plain(n) or "账户资料" in _plain(n)), [])

    def _rows(self, title: str) -> Iterator[tuple[str, int, Callable[..., Any], Row]]:
        for name, rows in self.sheets.items():
            if title not in _plain(name) or not rows:
                continue
            heads = [_plain(h) for h in rows[0]]
            for i, row in enumerate(rows[1:], 2):
                if not any(_text(c) for c in row):
                    continue

                def cell(*wanted: str, _row: Row = row, _heads: list[str] = heads) -> Any:
                    for w in wanted:
                        for k, h in enumerate(_heads):
                            if w in h and k < len(_row):
                                return _row[k]
                    return None

                yield name, i, cell, row

    def read(self) -> Ledger:
        trades, moves = self._trades()
        opening, closing, start, end = self._books()
        year = self._year()
        if start is None and year:
            start = date(year - 1, 12, 31)
        if end is None and year:
            end = date(year, 12, 31)
        moves += self._moves()
        flows = self._flows()
        used = {x.ccy for x in trades} | {f.ccy for f in flows} | set(opening.cash) | set(closing.cash)
        # The statement names no display currency. Futu's own totals are in Hong Kong dollars.
        base = "HKD" if "HKD" in used else busiest_currency(trades)
        return Ledger("futu-annual", base, in_order(trades), start, end, opening, closing, flows, moves, self.skipped,
                      repeats=self.repeats)

    def _year(self) -> int | None:
        if len(self.info) < 2:
            return None
        k = next((i for i, h in enumerate(self.info[0]) if "年份" in _plain(h)), None)
        y = _number(self.info[1][k]) if k is not None and k < len(self.info[1]) else None
        return int(y) if y and 1990 < y < 2100 else None

    def _trades(self) -> tuple[list[Trade], list[Move]]:
        out: list[Trade] = []
        gone: list[Move] = []
        clocks: list[Trade] = []
        counted: list[Row] = []
        for where, i, cell, row in self._rows("交易流水"):
            kind = _plain(cell("品类"))
            if "基金" in kind:
                continue
            if re.search(r"债|票据|结构|期货|数字|虚拟|加密", kind):
                self.skipped.append(Skipped(where, i, "kind"))
                continue
            ccy = _currency(cell("币种"))
            sec = security(cell("代码"), cell("交易所", "市场"), ccy)
            side = side_of(cell("方向"))
            at = moment(cell("成交时间", "日期"))
            qty = abs(_number(cell("数量")) or 0.0)
            price, value = _number(cell("价格")), _number(cell("成交金额"))
            why = "code" if sec is None else "side" if side is None else "date" if at is None else \
                "quantity" if not qty else "price" if price is None and not value else ""
            if why or sec is None or side is None or at is None:
                self.skipped.append(Skipped(where, i, why))
                continue
            if not price and not value:
                if sec.option:
                    gone.append(Move(at[0], sec.key, side * qty, "expiry"))
                else:
                    self.skipped.append(Skipped(where, i, "price"))
                continue
            mult = _contract(sec, _number(cell("乘数")), value, qty, price)
            if mult is None:
                self.skipped.append(Skipped(where, i, "multiplier"))
                continue
            gross = abs(value) if value else qty * (price or 0.0) * mult
            fee = _number(cell("总费用", "费用"))
            counted.append(row)
            out.append(Trade(at[0], at[1], sec, side, qty, price or gross / (qty * mult), mult, gross,
                             None if fee is None else abs(fee), ccy or ("HKD" if sec.market == "HK" else "USD")))
            if _bare_clock(out[-1], cell("成交时间", "日期")):
                clocks.append(out[-1])
            else:
                _to_its_market(out[-1], cell("成交时间", "日期"))
        _to_new_york(clocks)
        self.repeats = _repeats(counted)
        return out, gone

    def _books(self) -> tuple[Book, Book, date | None, date | None]:
        books = {"期初": Book(), "期末": Book()}
        days: dict[str, date | None] = {"期初": None, "期末": None}

        def period(cell: Callable[..., Any]) -> str | None:
            which = next((p for p in books if p in _plain(cell("时期"))), None)
            if which and (d := _day(cell("日期"))):
                days[which] = d
            return which

        for where, i, cell, _ in self._rows("持仓总览"):
            which = period(cell)
            ccy = _currency(cell("币种"))
            qty, price, value = _number(cell("数量")), _number(cell("价格")), _number(cell("市值"))
            if which is None or not ccy or (qty is None and value is None):
                self.skipped.append(Skipped(where, i, "position"))
                continue
            kind = _plain(cell("品类"))
            sec = security(cell("代码"), cell("交易所", "市场"), ccy)
            fund = bool(re.search(r"基金|债|票据|结构", kind)) or sec is None
            sec = sec or Security(_text(cell("代码")), None, _text(cell("代码")))
            qty = qty or 0.0
            mult = _number(cell("乘数")) or (_multiplier(value, abs(qty), price) if sec.option else 1.0)
            if value is None:
                value = qty * (price or 0.0) * mult
            if value < 0 < qty:
                qty = -qty
            if qty or value:
                books[which].positions.append(Position(sec, qty, price or 0.0, mult, value, ccy, fund))
        for where, i, cell, _ in self._rows("资金总览"):
            which = period(cell)
            ccy, amount = _currency(cell("币种")), _number(cell("金额"))
            if which is None or not ccy or amount is None:
                self.skipped.append(Skipped(where, i, "cash"))
                continue
            books[which].cash[ccy] += amount
        return books["期初"], books["期末"], days["期初"], days["期末"]

    def _moves(self) -> list[Move]:
        out = []
        for where, i, cell, _ in self._rows("资产进出"):
            day, qty = _day(cell("日期")), _number(cell("数量"))
            sec = security(cell("代码"), cell("交易所", "市场"), _currency(cell("币种")))
            if day is None or not qty or sec is None:
                self.skipped.append(Skipped(where, i, "move"))
                continue
            note = _text(cell("备注"))
            sign = _in_or_out(cell("方向")) or (1 if qty > 0 else -1)
            out.append(Move(day, sec.key, sign * abs(qty), _move_kind(f"{_text(cell('类型'))} {note}"), note))
        return out

    def _flows(self) -> list[Flow]:
        out = []
        for where, i, cell, _ in self._rows("资金进出"):
            day, ccy, amount = _day(cell("日期")), _currency(cell("币种")), _number(cell("金额"))
            if day is None or not ccy or amount is None:
                self.skipped.append(Skipped(where, i, "cash"))
                continue
            note = _text(cell("备注"))
            sign = _in_or_out(cell("方向")) or (1 if amount >= 0 else -1)
            kind = _flow_kind(_plain(cell("类型")), note.upper())
            out.append(Flow(day, ccy, sign * abs(amount), kind, _note_key(note), note))
        return out


def _in_or_out(cell: Any) -> int:
    s = _plain(cell)
    if re.search(r"^in|入|增", s):
        return 1
    return -1 if re.search(r"^out|出|减", s) else 0


def _move_kind(s: str) -> MoveKind:
    p = _plain(s)
    if re.search(r"opt (exp|ass|exe)", p) or re.search(r"到期|行权|被指派", p):
        return "expiry"
    if re.search(r"ipo|新股|配售|allot", p):
        return "ipo"
    if re.search(r"split|consolidat|bonus|scrip|拆|合股|合并|送股|红股|以股代息|公司行动|account upgrade", p):
        return "corporate"
    return "external"


def _flow_kind(kind: str, note: str) -> FlowKind:
    if re.search(r"出入金|入金|出金", kind):
        # Money moving between the holder's own sub-accounts neither enters nor leaves.
        return "other" if re.search(r"ACCOUNT UPGRADE|TRANSFER (?:FROM|TO)\b", note) else "external"
    if re.search(r"HANDL?ING (?:CHARGE|FEE)|SCRIP CHARGE|ADR FEE|DIVIDEND FEE", note):
        return "other"
    if re.search(r"WITHHOLD(?:ING)? TAX|DIVIDEND TAX|预扣税|預扣稅", note):
        return "tax"
    if "INTEREST" in note or "利息" in kind:
        return "interest"
    if "基金" not in kind and re.search(r"DIVIDEND|\b[FIS]/D\b|股息|派息", note):
        return "dividend"
    return "other"


def _note_key(note: str) -> str | None:
    if m := re.search(r"<SEHK\s+(\d{1,5})\b", note):
        return f"{int(m[1]):05d}.HK"
    if m := re.match(r"([A-Z][A-Z0-9.]*) [\d.,]+ SHARES", note.upper()):
        return m[1]
    return None


# --------------------------------------------------------------------------- IBKR activity statement


class _Ibkr:
    """IBKR's activity statement: every line starts with its section, columns come from the
    section's latest header."""

    def __init__(self, rows: list[Row]) -> None:
        self.sections: dict[str, list[tuple[int, dict[str, str]]]] = defaultdict(list)
        self.skipped: list[Skipped] = []
        heads: dict[str, Row] = {}
        for i, row in enumerate(rows, 1):
            if len(row) < 3:
                continue
            name, kind = row[0].strip(), row[1].strip()
            if kind == "Header":
                heads[name] = row[2:]
            elif kind == "Data" and name in heads:
                r = dict(zip(heads[name], (c.strip() for c in row[2:]), strict=False))
                if r.get("Currency") == "CNH":
                    r["Currency"] = "CNY"
                self.sections[name].append((i, r))
        self.info: dict[str, dict[str, str]] = {}
        for _, r in self.sections["Financial Instrument Information"]:
            for symbol in r.get("Symbol", "").split(","):
                self.info[symbol.strip()] = r
        self.ccy: dict[str, str] = {}
        for section in ("Open Positions", "Trades"):
            for _, r in self.sections[section]:
                if r.get("Symbol") and r.get("Currency"):
                    self.ccy[r["Symbol"]] = r["Currency"]

    def _dated(self, section: str, column: str) -> Iterator[tuple[date, str, float, dict[str, str]]]:
        """Rows in one currency; the statement's own totals have none."""
        for i, r in self.sections[section]:
            ccy = r.get("Currency", "")
            if not re.fullmatch(r"[A-Z]{3}", ccy):
                continue
            day, amount = _day(r.get(column) or r.get("Date")), _number(r.get("Amount"))
            if day is None or amount is None:
                self.skipped.append(Skipped(section, i, "cash"))
                continue
            yield day, ccy, amount, r

    def _security(self, symbol: str, ccy: str = "") -> Security | None:
        info = self.info.get(symbol, {})
        ccy = ccy or self.ccy.get(symbol, "")
        name = "" if "Strike" in info else info.get("Description", "")
        return security(symbol, info.get("Listing Exch", ""), ccy, name)

    def read(self) -> Ledger:
        fields = {r.get("Field Name", ""): r.get("Field Value", "")
                  for s in ("Statement", "Account Information") for _, r in self.sections[s]}
        days = [d for d in map(_day, re.split(r"\s+-\s+", fields.get("Period", ""))) if d]
        trades, moves = self._trades()
        opening, closing = self._books()
        base = fields.get("Base Currency", "")[:3].upper() or busiest_currency(trades)
        flows = self._flows()
        for i, r in self.sections["Transfers"]:
            self._transfer(i, r, moves, flows)
        for _i, r in self.sections["Corporate Actions"]:
            day, qty = _day(r.get("Date/Time") or r.get("Report Date")), _number(r.get("Quantity"))
            sec = self._security(r.get("Description", "").partition("(")[0].strip(), r.get("Currency", ""))
            if day and qty and sec:
                moves.append(Move(day, sec.key, qty, "corporate", r["Description"]))
        return Ledger("ibkr", base, in_order(trades), days[0] if days else None, days[-1] if days else None,
                      opening, closing, flows, moves, self.skipped)

    def _trades(self) -> tuple[list[Trade], list[Move]]:
        out: list[Trade] = []
        gone: list[Move] = []
        forex = False
        for i, r in self.sections["Trades"]:
            if r.get("DataDiscriminator") != "Order":
                continue
            category = r.get("Asset Category", "")
            if category not in ("Stocks", "Equity and Index Options"):
                # A currency conversion is not a trade in anything: one entry says there were some.
                if category != "Forex" or not forex:
                    self.skipped.append(Skipped("Trades", i, "forex" if category == "Forex" else "kind"))
                forex = forex or category == "Forex"
                continue
            symbol, ccy = r.get("Symbol", ""), r.get("Currency", "")
            sec, at = self._security(symbol, ccy), moment(r.get("Date/Time"))
            signed, price = _number(r.get("Quantity")), _number(r.get("T. Price"))
            value = _number(r.get("Proceeds"))
            if sec is None or at is None or not signed or price is None:
                self.skipped.append(Skipped("Trades", i, "code" if sec is None else "date" if at is None else
                                            "quantity" if not signed else "price"))
                continue
            qty = abs(signed)
            side: Side = 1 if signed > 0 else -1
            if not price and not value:
                # Expired, exercised or assigned: the option leaves at nothing, any stock has its own row.
                if sec.option:
                    gone.append(Move(at[0], sec.key, signed, "expiry", r.get("Code", "")))
                else:
                    self.skipped.append(Skipped("Trades", i, "price"))
                continue
            mult = 1.0
            if sec.option:
                mult = _number(self.info.get(symbol, {}).get("Multiplier")) or _multiplier(value, qty, price)
            gross = abs(value) if value else qty * price * mult
            fee = next((_number(v) for k, v in r.items() if k.startswith("Comm")), None)
            out.append(Trade(at[0], at[1], sec, side, qty, price, mult, gross,
                             None if fee is None else max(-fee, 0.0), ccy))
        return out, gone

    def _books(self) -> tuple[Book | None, Book | None]:
        report = self.sections["Cash Report"]
        prior = self.sections["Mark-to-Market Performance Summary"]
        if not report or not prior:
            return None, None
        opening, closing = Book(), Book()
        single = all(r.get("Currency") == "Base Currency Summary" for _, r in report)
        base = next((r.get("Field Value", "") for _, r in self.sections["Account Information"]
                     if r.get("Field Name") == "Base Currency"), "")
        for _, r in report:
            ccy = base if single else r.get("Currency", "")
            book = {"Starting Cash": opening, "Ending Cash": closing}.get(r.get("Currency Summary", ""))
            amount = _number(r.get("Total"))
            if book is not None and re.fullmatch(r"[A-Z]{3}", ccy) and amount is not None:
                book.cash[ccy] += amount
        for i, r in prior:
            self._position(opening, "Mark-to-Market Performance Summary", i, r, "Prior Quantity", "Prior Price")
        for i, r in self.sections["Open Positions"]:
            if r.get("DataDiscriminator", "Summary") == "Summary":
                self._position(closing, "Open Positions", i, r, "Quantity", "Close Price")
        return opening, closing

    def _position(self, book: Book, where: str, i: int, r: dict[str, str], quantity: str, close: str) -> None:
        category, symbol = r.get("Asset Category", ""), r.get("Symbol", "")
        qty, price = _number(r.get(quantity)), _number(r.get(close))
        if not qty or category == "Forex" or not symbol or symbol.startswith("Total"):
            return
        ccy = r.get("Currency") or self.ccy.get(symbol) or ("HKD" if symbol.isdigit() else "USD")
        sec = self._security(symbol, ccy)
        plain = category in ("Stocks", "Equity and Index Options")
        if price is None or (sec is None and plain):
            self.skipped.append(Skipped(where, i, "position"))
            return
        mult = 1.0
        if sec is not None and sec.option:
            mult = _number(r.get("Mult")) or _number(self.info.get(symbol, {}).get("Multiplier")) or 100.0
        value = _number(r.get("Value"))
        if value is None:
            value = qty * price * mult * (0.01 if "Bond" in category else 1.0)
        book.positions.append(Position(sec or Security(symbol, None, symbol), qty, price, mult, value, ccy, not plain))

    def _flows(self) -> list[Flow]:
        out: list[Flow] = []
        kinds: tuple[tuple[str, FlowKind], ...] = (
            ("Deposits & Withdrawals", "external"), ("Dividends", "dividend"), ("Payment In Lieu Of Dividends", "dividend"),
            ("Withholding Tax", "tax"), ("Interest", "interest"), ("Fees", "other"), ("Transaction Fees", "other"))
        for section, kind in kinds:
            for day, ccy, amount, r in self._dated(section, "Settle Date" if kind == "external" else "Date"):
                note = r.get("Description", "")
                sec = self._security(note.partition("(")[0].strip(), ccy) if kind in ("dividend", "tax") else None
                out.append(Flow(day, ccy, amount, kind, sec.key if sec else None, note))
        return sorted(out, key=lambda f: f.day)

    def _transfer(self, i: int, r: dict[str, str], moves: list[Move], flows: list[Flow]) -> None:
        ccy, day = r.get("Currency", ""), _day(r.get("Date"))
        if not re.fullmatch(r"[A-Z]{3}", ccy):
            return
        if day is None:
            self.skipped.append(Skipped("Transfers", i, "date"))
            return
        out = r.get("Direction", "").strip().lower() == "out"
        qty, cash = _number(r.get("Qty") or r.get("Quantity")), _number(r.get("Cash Amount"))
        note = " ".join(x for x in (r.get("Type"), r.get("Direction")) if x)
        sec = self._security(r.get("Symbol", ""), ccy)
        if qty and sec:
            moves.append(Move(day, sec.key, -abs(qty) if out else abs(qty), "external", note))
        if cash:
            flows.append(Flow(day, ccy, -abs(cash) if out else abs(cash), "external", None, note))


# --------------------------------------------------------------------------- any table of fills

# Names seen in Futu, moomoo and US brokers' exports, in order of preference; compared without
# spaces and punctuation and in simplified characters.
_COLUMNS: dict[str, tuple[str, ...]] = {
    "side": ("方向", "买卖方向", "交易方向", "买卖", "买卖类别", "买卖标志", "交易类型", "side", "direction", "buysell", "bs", "action",
             "transcode", "transactiontype", "tradetype"),
    "code": ("代码", "股票代码", "证券代码", "代码名称", "股票代号", "symbol", "code", "ticker", "stockcode", "instrument",
             "stocksymbol", "tickersymbol"),
    "name": ("名称", "股票名称", "证券名称", "name", "stockname", "description", "companyname"),
    "qty": ("成交数量", "成交股数", "fillqty", "filledqty", "filledquantity", "dealqty", "execqty", "executedquantity", "filled",
            "quantity", "qty", "shares", "数量", "股数", "委托数量", "订单数量", "orderqty", "orderquantity"),
    "price": ("成交价格", "成交均价", "成交价", "平均成交价", "fillprice", "filledprice", "avgfillprice", "avgprice", "averageprice",
              "dealprice", "execprice", "tradeprice", "tprice", "price", "价格", "均价"),
    "value": ("成交金额", "成交额", "fillamount", "filledamount", "dealamount", "grossamount", "tradevalue", "amount", "proceeds",
              "turnover", "principal", "金额"),
    "time": ("成交时间", "成交日期时间", "filltime", "filledtime", "dealtime", "tradetime", "executiontime", "exectime",
             "datetime", "交易时间", "下单时间", "ordertime", "time", "时间"),
    "date": ("成交日期", "交易日期", "tradedate", "activitydate", "rundate", "transactiondate", "date", "日期"),
    # Futu's "Filled@Avg Price": 100@180.5.
    "summary": ("filledavgprice", "已成交均价"),
    "status": ("交易状态", "订单状态", "状态", "status", "orderstatus"),
    "currency": ("币种", "货币", "交易币种", "currency", "ccy", "currencyprimary"),
    "market": ("市场", "交易市场", "交易所", "market", "markets", "exchange", "listingexchange"),
    "mult": ("乘数", "合约乘数", "multiplier"),
    "total": ("合计费用", "费用合计", "总费用", "total", "totalfees", "totalfee", "totalcost", "commfee"),
    "commission": ("佣金", "commission", "commissions", "ibcommission"),
    "platform": ("平台使用费", "平台费", "platformfee", "platformfees"),
    "stamp": ("印花税", "stampduty"),
    "trading": ("交易费", "tradingfee", "tradingfees"),
    "levy": ("交易征费", "证监会征费", "transactionlevy", "sfclevy", "levy"),
    "afrc": ("财汇局征费", "afrclevy", "afrctransactionlevy", "frclevy"),
    "settlement": ("交收费", "结算交收费", "settlementfee", "settlementfees", "ccassfee"),
    "fees": ("费用", "手续费", "交易费用", "fees", "fee", "feescomm", "feescommissions"),
    "sec": ("证监会规费", "secfee", "secfees"),
    "taf": ("交易活动费", "taf", "tradingactivityfee", "finrafee"),
    "orf": ("期权监管费", "orf", "optionsregulatoryfee"),
    "occ": ("期权清算费", "occfee", "clearingfee"),
    "gst": ("消费税", "gst"),
}
_FILLED = {"成交数量", "成交股数", "fillqty", "filledqty", "filledquantity", "dealqty", "execqty", "executedquantity", "filled"}
_HK_LINES = ("trading", "levy", "afrc", "settlement")
_LINES = ("stamp", *_HK_LINES, "commission", "platform", "sec", "taf", "orf", "occ", "gst")
_DONE = {"filled", "executed", "complete", "completed", "done", "traded", "全部成交", "已成交", "成交", "完全成交"}
_PARTIAL = re.compile(r"部分|部成|partial")
_DEAD = re.compile(r"撤|失败|失效|废单|拒绝|删除|未成交|已过期|cancel|reject|fail|expire|delete|inactive|withdrawn|not ?filled")
_PENDING = re.compile(r"等待|待成交|待提交|已提交|排队|pending|submitted|working|queued|^open$")
_TOTAL = re.compile(r"(?:(?:grand|sub)[ -]?total|total|合计|总计|小计)\s*(?::|$)")


def _locate(row: Row) -> dict[str, int]:
    heads = [_norm(c) for c in row]
    at: dict[str, int] = {}
    for field, names in _COLUMNS.items():
        for n in names:
            i = next((i for i, h in enumerate(heads) if h == n and i not in at.values()), None)
            if i is not None:
                at[field] = i
                break
    # "Fees" beside a commission column is a further charge; alone it is all of them.
    if "fees" in at and "total" not in at and "commission" not in at:
        at["total"] = at.pop("fees")
    return at


def _header(rows: list[Row]) -> tuple[int, dict[str, int]] | None:
    for i, row in enumerate(rows[:30]):
        at = _locate(row)
        if {"code", "qty"} <= at.keys() and at.keys() & {"price", "value", "summary"} and ("time" in at or "date" in at) \
                and ("side" in at or _signed(rows[i + 1:], at["qty"])):
            return i, at
    return None


def _signed(rows: Iterable[Row], k: int) -> bool:
    """Without a side column, a minus sign on the quantity has to say which rows are sales."""
    return any((_number(r[k]) or 0) < 0 for r in rows if k < len(r))


def _fills(rows: list[Row]) -> Ledger:
    """Fills from an order or fill export. A row without a code or side is a fill of the order above
    it (Futu lists an order, then its fills), if it says when, how many and at what price. The order's
    own row is one more fill unless it adds up the ones below. Totals and notes are neither."""
    found = _header(rows)
    assert found is not None
    top, at = found
    rows = [*rows[:top + 1], *_tidy(rows[top + 1:], rows[top], at)]
    amounts = 0
    skipped: list[Skipped] = []

    def cell(row: Row, field: str) -> Any:
        k = at.get(field)
        return row[k] if k is not None and k < len(row) and row[k] is not None else ""

    day_first, unsure = _day_first(cell(r, f) for f in ("time", "date") for r in rows[top + 1:])
    counted_filled = _norm(rows[top][at["qty"]]) in _FILLED

    def own(row: Row) -> bool:
        return bool(_number(cell(row, "qty"))) and (_number(cell(row, "price")) or 0.0) > 0 \
            and _row_time(cell(row, "time"), cell(row, "date"), day_first) is not None

    groups: list[tuple[int, Row, list[Row]]] = []
    for i, row in enumerate(rows[top + 1:], top + 2):
        if row == rows[top]:
            continue  # the header again, in files joined end to end
        said = [s for s in map(_plain, row) if s]
        if _text(cell(row, "code")) or _text(cell(row, "side")):
            if not (_TOTAL.match(_plain(cell(row, "code"))) or _TOTAL.match(said[0])):
                groups.append((i, row, []))
        elif any(map(_TOTAL.match, said)):
            continue
        elif groups and own(row):
            groups[-1][2].append(row)
        elif len(said) > 1:
            skipped.append(Skipped("fills", i, "row"))

    out: list[Trade] = []
    clocks: list[Trade] = []
    counted: list[Row] = []
    for order, (i, head, fills) in enumerate(groups):
        ccy = _currency(cell(head, "currency"))
        sec = security(cell(head, "code"), cell(head, "market"), ccy, cell(head, "name"))
        if sec and not sec.option and (told := _option(_text(cell(head, "name")).upper())):
            # Robinhood lists an option under its stock's symbol and names it in the description.
            sec = Security(told.key, sec.market, told.key, "", told)
        side = side_of(cell(head, "side")) if "side" in at else (-1 if (_number(cell(head, "qty")) or 0) < 0 else 1)
        if sec is None or side is None:
            skipped.append(Skipped("fills", i, "code" if sec is None else "side"))
            continue
        if not ccy:
            mainland = sec.market is None and re.fullmatch(r"\d{6}", sec.code)
            ccy = counter_currency(sec.code) if sec.market == "HK" else "CNY" if mainland else "USD"
        idle = _unfilled(cell(head, "status"))
        filled = _summary(cell(head, "summary"))
        asked = abs(_number(cell(head, "qty")) or 0.0)
        if not fills and not counted_filled and filled is None and idle:
            skipped.append(Skipped("fills", i, idle))
            continue
        if fills:
            below = math.fsum(abs(_number(cell(r, "qty")) or 0.0) for r in fills)
            if filled and filled[0]:
                extra = math.isclose(asked + below, filled[0], rel_tol=1e-6)
            else:
                # An order that was not filled whole asked for more than the fills below it.
                extra = not math.isclose(asked, below, rel_tol=1e-6) and (counted_filled or not idle)
            if asked and extra:
                fills = [head, *fills]
        shown = bool(fills) or counted_filled or filled is not None
        if fills or (counted_filled and asked):
            filled = None
        parts: list[tuple[Row, float, float, float, tuple[date, str], float]] = []
        why = "quantity"
        for r in fills or [head]:
            when = _row_time(cell(r, "time"), cell(r, "date"), day_first)
            qty, price, value = abs(_number(cell(r, "qty")) or 0.0), _number(cell(r, "price")), _number(cell(r, "value"))
            if filled is not None:
                (qty, price), value = filled, None
            if not qty:
                if shown and (filled is not None or not _text(cell(r, "qty")) or _number(cell(r, "qty")) == 0):
                    # Nothing of it was filled, unless the status says it was and the number is missing.
                    done = filled is None and _norm(cell(head, "status")) in _DONE
                    why = "quantity" if done else "cancelled"
                continue
            if when is None:
                why = "date"
                continue
            if value == 0 or (value is None and not price):
                why = "price"
                continue
            told_size = _number(cell(r, "mult"))
            if value and filled is None and _disagrees(sec, told_size, value, qty, cell(r, "price"), ccy,
                                                       _number(cell(head, "total")) or 0.0):
                value = None
                amounts += 1
            mult = _contract(sec, told_size, value, qty, price)
            if mult is None:
                why = "multiplier"
                continue
            gross = abs(value) if value else qty * (price or 0.0) * mult
            parts.append((r, qty, price or gross / (qty * mult), mult, when, gross))
        if not parts:
            skipped.append(Skipped("fills", i, why))
            continue
        whole = sum(p[5] for p in parts)

        def charged(row: Row, gross: float, field: str, _head: Row = head, _whole: float = whole,
                    _rows: tuple[Row, ...] = tuple(p[0] for p in parts)) -> float | None:
            # Fees may sit on the order row, once for all its fills: spread them by value.
            own = _number(cell(row, field))
            if own is not None and (row is not _head or len(_rows) == 1 or any(
                    r is not _head and _number(cell(r, field)) is not None for r in _rows)):
                return abs(own)
            shared = _number(cell(_head, field))
            return None if shared is None else abs(shared) * gross / _whole

        for r, qty, price, mult, when, gross in parts:
            paid = {f: x for f in (*_LINES, "fees", "total") if f in at and (x := charged(r, gross, f)) is not None}
            fee, items = _fee(sec, when[0], gross, at, paid)
            if fee and abs(abs(gross - qty * price * mult) - fee) < 0.006:
                gross = qty * price * mult  # the amount column is what settled, fees included
            out.append(Trade(when[0], when[1], sec, side, qty, price, mult, gross, fee, ccy, items, order))
            counted.append(r)
            if _bare_clock(out[-1], cell(r, "time"), cell(r, "date")):
                clocks.append(out[-1])
            else:
                _to_its_market(out[-1], cell(r, "time"), cell(r, "date"))
    _to_new_york(clocks)
    _settle_strikes(out, (cell(head, f) for _, head, _ in groups for f in ("code", "name")))
    return Ledger("fills", busiest_currency(out), in_order(out), skipped=skipped,
                  dates={"read": "mdy", "example": unsure} if unsure else None,
                  repeats=_repeats(counted), amounts=amounts)


def _summary(cell: Any) -> tuple[float, float] | None:
    """What was filled and at what average, from 100@180.5."""
    count, at, price = _text(cell).partition("@")
    n = _number(count)
    return None if not at or n is None else (abs(n), _number(price) or 0.0)


def _unfilled(cell: Any) -> str | None:
    """Why an order does not count, where its status is all there is to go by: a partly filled one
    shows what was asked for and not what was filled."""
    if not _text(cell) or _norm(cell) in _DONE:
        return None
    s = _plain(cell)
    if not _PARTIAL.search(s) and (_DEAD.search(s) or _PENDING.search(s)):
        return "cancelled"
    return "status"


def _fee(sec: Security, day: date, gross: float, at: dict[str, int],
         paid: dict[str, float]) -> tuple[float | None, dict[str, float] | None]:
    """The fee of one fill and, for a Hong Kong stock the file itemises, how it splits."""
    total = paid.pop("total", None)
    if total is not None and total > 0.9 * gross:
        total = None  # a column called "Total" that holds the amount
    if total is None and not paid:
        return None, None
    if sec.market != "HK" or sec.option:
        return (sum(paid.values()) if total is None else total), None
    if not paid:
        return total, None
    # The law fixes the lines a file leaves out. Futu's export has one levy column that carries both levies.
    law = hk_fees(gross, day, sec.code)
    known = {"stamp": law.stamp_duty, "trading": law.exchange, "levy": law.levies, "settlement": law.settlement}
    line = {k: paid.get(k, 0.0) if k in at else known.get(k, 0.0) for k in ("stamp", *_HK_LINES)}
    stamp = line.pop("stamp")
    exchange = sum(line.values())
    if total is None:
        total = stamp + exchange + sum(v for k, v in paid.items() if k != "stamp" and k not in _HK_LINES)
    return total, {"stamp": stamp, "exchange": exchange, "broker": max(total - stamp - exchange, 0.0)}


def _row_time(time_cell: Any, date_cell: Any, day_first: bool) -> tuple[date, str] | None:
    if at := moment(time_cell, day_first):
        return at
    if at := moment(date_cell, day_first):
        if at[1] or not _text(time_cell):
            return at
        hm = moment(f"2000-01-01 {_text(time_cell)}")
        return at[0], hm[1] if hm else ""
    return None


_SLASHED = re.compile(r"(\d{1,2})[-/.](\d{1,2})[-/.](?:\d{4}|\d{2})(?!\d)")


# --- a table's own habits, undone before it is read

_NUMERIC = ("qty", "price", "value", "mult", "total", "fees", *_LINES)
_TWOS = re.compile(r"(\d\d)[-/.](\d\d)[-/.](\d\d)(?!\d)")
_DECIMAL_COMMA = re.compile(r"[^\d.,]*(?:\d{1,3}(?:\.\d{3})+,\d+|\d+,(?:\d{1,2}|\d{4,}))\D*")


def _one_level(rows: list[Row], head: Row) -> list[Row]:
    """An IBKR Flex query can list an order and then its executions; one of the two is enough."""
    k = next((i for i, c in enumerate(head) if _norm(c) == "levelofdetail"), None)
    if k is None:
        return rows
    levels = [_norm(r[k]) if k < len(r) else "" for r in rows]
    keep = next((x for x in ("execution", "order") if x in levels), None)
    return [[] if keep and x and x != keep else r for r, x in zip(rows, levels, strict=True)]


def _year_leads(cells: Iterable[Any]) -> bool:
    """Whether 25/03/04 is a day in 2025: read as one in 2004 it would be too long ago, or the year
    would change from row to row and the day would not."""
    written = [s for s in map(_text, cells) if _SLASHED.match(s)]
    parts = [m for m in map(_TWOS.match, written) if m]
    if not parts or len(parts) < len(written) or any(int(m[1]) < 15 or not 1 <= int(m[2]) <= 12 for m in parts):
        return False
    return any(int(m[3]) < 15 for m in parts) or len({m[1] for m in parts}) < len({m[3] for m in parts})


def _tidy(rows: list[Row], head: Row, at: dict[str, int]) -> list[Row]:
    """The rows with one level of detail, years in full and decimal points. Each stays in its place."""
    rows = [list(r) for r in _one_level(rows, head)]
    for k in {at[f] for f in ("time", "date") if f in at}:
        mine = [r for r in rows if k < len(r)]
        if _year_leads(r[k] for r in mine):
            for r in mine:
                if _TWOS.match(_text(r[k])):
                    r[k] = "20" + _text(r[k])
    columns = {at[f] for f in _NUMERIC if f in at}
    cells = [(r, k) for r in rows for k in columns if k < len(r) and isinstance(r[k], str)]
    commas = [_DECIMAL_COMMA.fullmatch(_text(r[k])) is not None for r, k in cells]
    if any(commas):
        # Beside a decimal comma, 1.200 is twelve hundred; 1.25 is a point after all.
        points = any(re.search(r"\.(?:\d{1,2}|\d{4,})\D*$", _text(r[k])) for r, k in cells)
        for (r, k), comma in zip(cells, commas, strict=True):
            if comma or not points:
                r[k] = _text(r[k]).replace(".", "").replace(",", ".")
    return rows


def _expected(sec: Security, told: float | None, value: float, qty: float, price: float) -> float | None:
    """What a fill's quantity and price come to. A US contract is a hundred shares unless the amount
    says one or ten; a Hong Kong one without a size leaves nothing to hold the amount against."""
    if told or not sec.option:
        return qty * price * (told or 1.0 if sec.option else 1.0)
    if sec.market != "US":
        return None
    size = next((n for n in (1.0, 10.0, 100.0) if math.isclose(abs(value), qty * price * n, rel_tol=0.01)), 100.0)
    return qty * price * size


def _disagrees(sec: Security, told: float | None, value: float, qty: float, price: Any, ccy: str, fee: float) -> bool:
    """Whether an amount is further from quantity times price than fees and a rounded price explain."""
    p = _number(price) or 0.0
    base = _expected(sec, told, value, qty, p) if p > 0 else None
    if not base:
        return False
    digits = re.search(r"\.(\d+)", _text(price))
    rounding = 0.5 / 10 ** (len(digits[1]) if digits else 0) * base / p
    return abs(abs(value) - base) > max(0.05 * base, rounding, 1.5 * abs(fee), 200.0 if ccy in ("HKD", "CNY") else 30.0)


def _day_first(cells: Iterable[Any]) -> tuple[bool, str]:
    """13/02/2025 anywhere in the file settles how its 03/02/2025 is read. When nothing does, also the
    first date that would be another day read the other way round."""
    unsure = ""
    for c in cells:
        if m := _SLASHED.match(_text(c)):
            if int(m[1]) > 12 or int(m[2]) > 12:
                return int(m[1]) > 12, ""
            if int(m[1]) != int(m[2]):
                unsure = unsure or m[0]
    return False, unsure
