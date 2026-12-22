"""Write the trade review's sample account: one invented 2025 in three brokers' file formats.

    python scripts/sample_statement.py tests/fixtures/review

The account and its orders are made up; prices are the real closes of the day. The same trades
come out as a Futu annual statement, an IBKR activity statement and a Futu desktop export, so the
readers can be checked against each other. The site shows the first of them as its example.
"""

from __future__ import annotations

import csv
import io
import random
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent))
from price_tables import at, closes, events, fx

from futu_algo.market.costs import HKCostModel, MarketCostModel, USCostModel
from futu_algo.market.instrument import Instrument
from futu_algo.market.ticks import round_to_tick

NAMES = {
    "00700.HK": "腾讯控股", "09992.HK": "泡泡玛特", "01810.HK": "小米集团-W", "00981.HK": "中芯国际",
    "01211.HK": "比亚迪股份", "03690.HK": "美团-W", "00005.HK": "汇丰控股", "NVDA": "英伟达", "PLTR": "Palantir",
    "TSLA": "特斯拉", "NFLX": "奈飞", "AAPL": "苹果",
}
LOT = {"00700.HK": 100, "09992.HK": 200, "01810.HK": 200, "00981.HK": 500, "01211.HK": 500, "03690.HK": 100, "00005.HK": 400}
OPENING = {"00700.HK": 300, "09992.HK": 1200, "00981.HK": 4000, "00005.HK": 1200, "01211.HK": 500, "NVDA": 120, "PLTR": 150, "AAPL": 40}
CASH = {"HKD": 86_400.0, "USD": 5_200.0}
# day, stock, shares (+ bought, - sold)
ORDERS = [
    ("2025-01-08", "PLTR", -50), ("2025-01-14", "TSLA", 15), ("2025-01-23", "TSLA", -15), ("2025-01-28", "NVDA", 30),
    ("2025-02-07", "09992.HK", -400), ("2025-02-13", "00981.HK", -1500), ("2025-02-19", "PLTR", -100), ("2025-02-20", "TSLA", 18),
    ("2025-02-24", "01810.HK", 1000), ("2025-03-06", "01810.HK", -1000), ("2025-03-10", "TSLA", -18), ("2025-03-12", "TSLA", 20),
    ("2025-03-19", "01810.HK", 1200), ("2025-03-26", "TSLA", -20), ("2025-04-07", "01810.HK", -1200), ("2025-04-07", "00700.HK", -200),
    ("2025-04-08", "NVDA", -100), ("2025-04-08", "AAPL", -40), ("2025-04-10", "03690.HK", 600), ("2025-04-25", "00700.HK", 100),
    ("2025-05-02", "TSLA", 16), ("2025-05-07", "03690.HK", -600), ("2025-05-13", "NVDA", 50), ("2025-05-15", "TSLA", -16),
    ("2025-05-20", "01211.HK", -500), ("2025-05-28", "09992.HK", -400), ("2025-06-04", "TSLA", 14), ("2025-06-06", "TSLA", -14),
    ("2025-06-12", "09992.HK", 200), ("2025-06-23", "PLTR", 40), ("2025-07-04", "03690.HK", 500), ("2025-07-15", "01211.HK", 1500),
    ("2025-07-22", "09992.HK", -200), ("2025-08-05", "PLTR", -40), ("2025-08-13", "03690.HK", -500), ("2025-08-20", "09992.HK", 200),
    ("2025-08-27", "09992.HK", 200), ("2025-09-10", "00981.HK", -1500), ("2025-09-18", "TSLA", 12), ("2025-09-29", "TSLA", -12),
    ("2025-10-03", "00981.HK", 1000), ("2025-10-10", "NFLX", 3), ("2025-10-14", "00981.HK", -1000), ("2025-10-22", "NFLX", -3),
    ("2025-10-29", "NVDA", 30), ("2025-11-07", "NVDA", -30), ("2025-11-13", "PLTR", 30), ("2025-11-20", "PLTR", -30),
    ("2025-11-24", "NFLX", 40), ("2025-12-04", "09992.HK", -200), ("2025-12-10", "TSLA", 10), ("2025-12-17", "TSLA", -10),
]
# day, underlying, expiry, right, strike, contracts, premium
OPTIONS = [
    ("2025-03-03", "TSLA", "2025-03-21", "C", 300.0, 1, 11.20), ("2025-03-14", "TSLA", "2025-03-21", "C", 300.0, -1, 0.85),
    ("2025-04-22", "NVDA", "2025-05-16", "P", 95.0, -1, 5.10), ("2025-08-26", "NVDA", "2025-08-29", "C", 185.0, 2, 3.95),
]
DEPOSITS = [("2025-04-09", "HKD", 80_000.0), ("2025-10-02", "HKD", -30_000.0)]
S, E = date(2024, 12, 31), date(2025, 12, 31)
YEAR_ENDS = {  # Tencent's closes with the closing auction, which Yahoo misses on a half day
    "00700.HK": (417.0, 599.0), "09992.HK": (89.65, 187.7), "00981.HK": (31.8, 71.45), "03690.HK": (151.7, 103.3),
    "01810.HK": (34.5, 39.3), "01211.HK": (266.6, 95.35), "00005.HK": (75.8, 122.4),
}


class Account:
    def __init__(self) -> None:
        rng = random.Random(2025)
        names = list(NAMES)
        self.series = closes(names, "2y")
        self.events = events(names, "2y")
        self.rates = fx("2y")
        cost = MarketCostModel(HKCostModel(), USCostModel())
        self.trades: list[dict[str, object]] = []
        for day, k, n in ORDERS:
            d = date.fromisoformat(day)
            px = self.close(k, d) * (1 + rng.uniform(-0.006, 0.006))
            hk = k.endswith(".HK")
            stock = Instrument(f"HK.{k[:5]}" if hk else f"US.{k}")
            px = round_to_tick(px, stock, d, "nearest")
            value = round(px * abs(n), 2)
            fee = cost.fees("BUY" if n > 0 else "SELL", abs(n), px, stock, d).total
            clock = f"{rng.randint(10, 11) if hk else rng.randint(10, 15)}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}"
            self.trades.append({"day": d, "time": clock, "key": k, "n": n, "px": px, "mult": 1, "value": value, "fee": round(fee, 2),
                                "ccy": "HKD" if hk else "USD", "opt": None})
        for day, root, expiry, right, strike, n, px in OPTIONS:
            clock = f"{rng.randint(10, 15)}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}"
            self.trades.append({"day": date.fromisoformat(day), "time": clock, "key": root, "n": n, "px": px, "mult": 100,
                                "value": round(px * abs(n) * 100, 2), "fee": round(1.99 + 0.65 * abs(n), 2), "ccy": "USD",
                                "opt": (root, date.fromisoformat(expiry), right, strike)})
        self.trades.sort(key=lambda t: (t["day"], t["time"]))
        self.flows: list[tuple[date, str, str, float, str]] = [
            (date.fromisoformat(d), "出入金", c, a, "") for d, c, a in DEPOSITS]
        held = dict(OPENING)
        cash = dict(CASH)
        todo = sorted({t["day"] for t in self.trades} | {d for k in names for x in self.events[k] for d, _ in x if S < d <= E}
                      | {d for d, *_ in self.flows})
        self.splits: list[tuple[date, str, int]] = []
        for d in todo:
            for k in names:
                splits, divs = self.events[k]
                for day_, r in splits:
                    if day_ == d and held.get(k):
                        extra = round(held[k] * (r - 1))
                        held[k] += extra
                        self.splits.append((d, k, extra))
                for day_, a in divs:
                    if day_ == d and held.get(k):
                        gross = round(held[k] * a, 2)
                        if k.endswith(".HK"):
                            code = str(int(k[:5]))
                            self.flows.append((d, "公司行动", "HKD", gross, f"F/D-HKD{a:.4f}/SH <SEHK {code} {code}> {held[k]} shares"))
                            self.flows.append((d, "公司行动", "HKD", -min(30.0, round(gross * 0.005 + 1, 2)), f"Handling Charge <SEHK {code} {code}>"))
                        else:
                            self.flows.append((d, "公司行动", "USD", gross, f"{k} {held[k]:.8f} SHARES DIVIDENDS {a:g} USD PER SHARE"))
                            self.flows.append((d, "公司行动", "USD", -round(gross * 0.3, 2),
                                               f"{k} {held[k]:.8f} SHARES WITHHOLDING TAX -{a * 0.3:g} USD PER SHARE - TAX"))
            for t in self.trades:
                if t["day"] == d and not t["opt"]:
                    held[t["key"]] = held.get(t["key"], 0) + t["n"]
                    if held[t["key"]] < 0:
                        raise SystemExit(f"{t['key']} sold short on {d}")
        self.flows.append((date(2025, 12, 31), "利息", "USD", 41.27, "Credit interest"))
        self.flows.sort(key=lambda f: f[0])
        for t in self.trades:
            cash[t["ccy"]] += (-1 if t["n"] > 0 else 1) * t["value"] - t["fee"]
        for _, _, c, a, _ in self.flows:
            cash[c] += a
        self.held = {k: n for k, n in held.items() if n}
        self.cash = {c: round(a, 2) for c, a in cash.items()}
        if min(self.cash.values()) < 0:
            raise SystemExit(f"negative cash {self.cash}")

    def close(self, k: str, d: date) -> float:
        end = YEAR_ENDS.get(k)
        if end and d in (S, E):
            return end[d == E]
        later = 1.0
        for day, r in self.events[k][0]:
            if day > d:
                later *= r
        v = at(*self.series[k], d)
        assert v
        return round(v * later, 3)


def futu_code(t: dict[str, object]) -> str:
    if t["opt"]:
        root, ex, right, strike = t["opt"]
        return f"{root}{ex:%y%m%d}{right}{round(strike * 1000):08d}"
    return str(t["key"])[:5] if str(t["key"]).endswith(".HK") else str(t["key"])


def annual(a: Account, path: Path) -> None:
    wb = openpyxl.Workbook()
    who = ["保证金综合账户", "1000000000000001"]
    ws = wb.active
    ws.title = "账户信息"
    ws.append(["姓名", "牛牛号", "账户号码", "账户名称", "年份"])
    ws.append(["示例", "10000001", who[1], who[0], "2025"])
    ws = wb.create_sheet("证券-持仓总览")
    ws.append(["时期类型", "日期", "品类", "账户名称", "账户号码", "代码名称", "交易所/市场", "币种", "数量/面值", "价格", "乘数", "应计利息", "市值"])
    for label, d, book in (("期初", S, OPENING), ("期末", E, a.held)):
        for k, n in book.items():
            hk = k.endswith(".HK")
            ws.append([label, f"{d:%Y%m%d}", "证券", *who, k[:5] if hk else k, "SEHK" if hk else "US", "HKD" if hk else "USD",
                       f"{n}", f"{a.close(k, d):.3f}", "1", "-", f"{n * a.close(k, d):.2f}"])
    ws = wb.create_sheet("证券-资金总览")
    ws.append(["时期类型", "日期", "账户名称", "账户号码", "币种", "金额"])
    for label, d, book in (("期初", S, CASH), ("期末", E, a.cash)):
        for c, x in book.items():
            ws.append([label, f"{d:%Y%m%d}", *who, c, f"{x:.2f}"])
    ws = wb.create_sheet("证券-交易流水")
    ws.append(["成交时间", "账户名称", "账户号码", "品类", "代码名称", "交易所/市场", "方向", "交收日期", "币种", "数量/面值", "价格", "成交金额", "总费用", "变动金额"])
    book: dict[str, int] = defaultdict(int, OPENING)
    for t in a.trades:
        code, buy = futu_code(t), t["n"] > 0
        opening = book[code] >= 0 if buy else book[code] <= 0
        book[code] += t["n"]
        hk = t["ccy"] == "HKD"
        if not hk or t["opt"] or code in book:
            opening = opening if t["opt"] else buy
        gross = -t["value"] if buy else t["value"]
        ws.append([f"{t['day']} {t['time']}", *who, "期权" if t["opt"] else "证券", code, "SEHK" if hk else "US",
                   ("买入" if buy else "卖出") + ("开仓" if opening else "平仓"), f"{t['day'] + timedelta(days=2):%Y%m%d}", t["ccy"],
                   f"{abs(t['n'])}", f"{t['px']}", f"{gross:.2f}", f"{t['fee']:.2f}", f"{gross - t['fee']:.2f}"])
    ws = wb.create_sheet("证券-资产进出")
    ws.append(["日期", "账户名称", "账户号码", "类型", "代码名称", "交易所/市场", "方向", "数量", "备注"])
    for d, k, n in a.splits:
        ws.append([f"{d:%Y%m%d}", *who, "公司行动", k[:5] if k.endswith(".HK") else k, "SEHK" if k.endswith(".HK") else "US", "In", f"{n}", "Stock Split"])
    left: dict[tuple[object, ...], int] = defaultdict(int)
    for t in a.trades:
        if t["opt"]:
            left[t["opt"]] += t["n"]
    for opt, n in left.items():
        if n and opt[1] <= E:
            code = futu_code({"opt": opt})
            ws.append([f"{opt[1]:%Y%m%d}", *who, "公司行动", code, "US", "Out" if n > 0 else "In", f"{abs(n)}", f"Opt EXP-US-{code}-{opt[1]:%Y%m%d}"])
    ws = wb.create_sheet("证券-资金进出")
    ws.append(["日期", "账户名称", "账户号码", "类型", "方向", "币种", "变动金额", "备注"])
    for d, kind, c, x, note in a.flows:
        ws.append([f"{d:%Y%m%d}", *who, kind, "In" if x > 0 else "Out", c, f"{x:.2f}", note])
    wb.properties.creator = "futu-algo sample"
    wb.properties.created = wb.properties.modified = datetime(2026, 1, 5)
    wb.save(path)


def ibkr(a: Account, path: Path) -> None:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")

    def sym(t: dict[str, object]) -> str:
        if t["opt"]:
            root, ex, right, strike = t["opt"]
            return f"{root} {ex:%d%b%y} {strike:g} {right}".upper()
        return str(int(str(t["key"])[:5])) if str(t["key"]).endswith(".HK") else str(t["key"])

    w.writerow(["Statement", "Header", "Field Name", "Field Value"])
    w.writerow(["Statement", "Data", "Title", "Activity Statement"])
    w.writerow(["Statement", "Data", "Period", "January 1, 2025 - December 31, 2025"])
    w.writerow(["Account Information", "Header", "Field Name", "Field Value"])
    w.writerow(["Account Information", "Data", "Base Currency", "HKD"])
    w.writerow(["Mark-to-Market Performance Summary", "Header", "Asset Category", "Symbol", "Prior Quantity", "Current Quantity", "Prior Price", "Current Price"])
    for k in sorted({*OPENING, *a.held}):
        w.writerow(["Mark-to-Market Performance Summary", "Data", "Stocks", sym({"opt": None, "key": k}), OPENING.get(k, 0), a.held.get(k, 0),
                    f"{a.close(k, S):.4f}", f"{a.close(k, E):.4f}"])
    w.writerow(["Cash Report", "Header", "Currency Summary", "Currency", "Total", "Securities", "Futures"])
    for c in CASH:
        w.writerow(["Cash Report", "Data", "Starting Cash", c, CASH[c], CASH[c], 0])
        w.writerow(["Cash Report", "Data", "Ending Cash", c, a.cash[c], a.cash[c], 0])
    w.writerow(["Open Positions", "Header", "DataDiscriminator", "Asset Category", "Currency", "Symbol", "Quantity", "Mult", "Cost Price", "Cost Basis", "Close Price", "Value", "Unrealized P/L", "Code"])
    for k, n in a.held.items():
        px = a.close(k, E)
        w.writerow(["Open Positions", "Data", "Summary", "Stocks", "HKD" if k.endswith(".HK") else "USD", sym({"opt": None, "key": k}), n, 1, px, round(n * px, 2), px, round(n * px, 2), 0, ""])
    w.writerow(["Trades", "Header", "DataDiscriminator", "Asset Category", "Currency", "Symbol", "Date/Time", "Quantity", "T. Price", "C. Price", "Proceeds", "Comm/Fee", "Basis", "Realized P/L", "MTM P/L", "Code"])
    for t in a.trades:
        w.writerow(["Trades", "Data", "Order", "Equity and Index Options" if t["opt"] else "Stocks", t["ccy"], sym(t), f"{t['day']}, {t['time']}", f"{t['n']:,}", t["px"], t["px"],
                    round(-t["value"] if t["n"] > 0 else t["value"], 2), -t["fee"], 0, 0, 0, "O" if t["n"] > 0 else "C"])
    w.writerow(["Trades", "SubTotal", "", "Stocks", "USD", "TSLA", "", 0, "", "", 0, 0, 0, 0, 0, ""])
    w.writerow(["Deposits & Withdrawals", "Header", "Currency", "Settle Date", "Description", "Amount"])
    for d, kind, c, x, _ in a.flows:
        if kind == "出入金":
            w.writerow(["Deposits & Withdrawals", "Data", c, d, "Electronic Fund Transfer", x])
    w.writerow(["Deposits & Withdrawals", "Data", "Total", "", "", 0])
    for title, want in (("Dividends", lambda n: "DIVIDENDS" in n or "F/D" in n), ("Withholding Tax", lambda n: "WITHHOLDING" in n)):
        w.writerow([title, "Header", "Currency", "Date", "Description", "Amount"])
        for d, _, c, x, note in a.flows:
            if want(note):
                name = note.split("SEHK ")[1].split(" ")[0] if "SEHK" in note else note.split(" ")[0]
                w.writerow([title, "Data", c, d, f"{name}(US0000000000) Cash Dividend", x])
    w.writerow(["Interest", "Header", "Currency", "Date", "Description", "Amount"])
    for d, kind, c, x, note in a.flows:
        if kind == "利息":
            w.writerow(["Interest", "Data", c, d, note, x])
    w.writerow(["Fees", "Header", "Subtitle", "Currency", "Date", "Description", "Amount"])
    for d, _, c, x, note in a.flows:
        if "Handling" in note:
            w.writerow(["Fees", "Data", "Other Fees", c, d, note, x])
    w.writerow(["Corporate Actions", "Header", "Asset Category", "Currency", "Report Date", "Date/Time", "Description", "Quantity", "Proceeds", "Value", "Realized P/L", "Code"])
    for d, k, n in a.splits:
        s = sym({"opt": None, "key": k})
        w.writerow(["Corporate Actions", "Data", "Stocks", "HKD" if k.endswith(".HK") else "USD", d, f"{d}, 20:25:00", f"{s}(US0000000000) Split ({s})", n, 0, 0, 0, ""])
    path.write_text("\ufeff" + out.getvalue(), encoding="utf-8")


def desktop(a: Account, path: Path) -> None:
    """Futu's desktop fills export, simplified Chinese, newest first."""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["方向", "代码", "名称", "交易状态", "成交数量", "成交价格", "成交金额", "币种", "市场", "成交时间", "合计费用"])
        for t in reversed(a.trades):
            w.writerow(["买入" if t["n"] > 0 else "卖出", futu_code(t), "" if t["opt"] else NAMES[str(t["key"])], "全部成交", abs(t["n"]), t["px"], f"{t['value']:.2f}",
                        "港元" if t["ccy"] == "HKD" else "美元", "港股" if t["ccy"] == "HKD" else "美股", f"{t['day']} {t['time']}", f"{t['fee']:.2f}"])


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    a = Account()
    annual(a, out / "futu-annual-2025.xlsx")
    ibkr(a, out / "ibkr-activity-2025.csv")
    desktop(a, out / "futu-fills-2025.csv")
    print(f"{len(a.trades)} trades, cash {a.cash}, held {a.held}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
