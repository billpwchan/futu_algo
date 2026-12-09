"""Build the daily-bar archive that `verify --universe` and the board start from.

Every stock that was ever in the universe, plus the Tracker Fund, from East Money, then Yahoo, then
Tencent for the delisted stocks Yahoo has dropped. Tencent comes last here, unlike for a single
stock, because it stops answering (HTTP 501) after about 500 requests and takes 12 per stock.
A series counts only if it reaches back to the stock's first day in the index: a code handed to
a new company would otherwise splice in someone else's prices. A source whose connection fails
for two stocks in a row is left out for the rest of the run: East Money answers a cloud runner
once and then hangs up.

    python scripts/data_bundle.py hsi hsi-daily.tar.gz
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import tarfile
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from futu_algo.data import public
from futu_algo.data.public import PublicSource, east_money_daily, tencent_daily, yahoo_daily
from futu_algo.errors import DataError
from futu_algo.market.instrument import parse_symbol
from futu_algo.verify.engine import MARKET_REFERENCE
from futu_algo.verify.universe import UNIVERSES, load

FROM = date(2005, 1, 1)
SOURCES = (("eastmoney", east_money_daily), ("yahoo", yahoo_daily), ("tencent", tencent_daily))
HOSTS = ("push2his.eastmoney.com", "query1.finance.yahoo.com", "web.ifzq.gtimg.cn")
DOWN_AFTER = 2


def fetch(symbol: str, need_from: date, strikes: dict[str, int]) -> tuple[str, pd.DataFrame]:
    market, code = parse_symbol(symbol)
    tried: list[str] = []
    for name, fn in SOURCES:
        if strikes[name] >= DOWN_AFTER:
            continue
        for wait in (0, 8, 40):
            time.sleep(wait)
            public._refused.clear()  # one dropped connection should not end the run
            try:
                frame = fn(market, code, FROM, date.today())
            except DataError as exc:
                tried.append(f"{name}: {exc}")
                # Only a failed request is worth a retry; "no bars" and 404 are answers.
                if not str(exc).startswith(HOSTS) or "404" in str(exc):
                    strikes[name] = 0
                    break
                continue
            strikes[name] = 0
            first = frame.index[0].date() if len(frame) else None
            if first is None or first > need_from + timedelta(days=7):
                tried.append(f"{name}: starts {first}, after {need_from}")
                break
            return name, frame
        else:
            strikes[name] += 1
            if strikes[name] == DOWN_AFTER:
                print(f"{name} dropped {DOWN_AFTER} stocks in a row; not asking it again this run", flush=True)
    raise DataError("; ".join(tried))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("universe", choices=UNIVERSES)
    ap.add_argument("out", type=Path)
    ap.add_argument("--gap", type=float, default=1.5, help="seconds between requests to one host")
    a = ap.parse_args()
    public._MIN_GAP["push2his.eastmoney.com"] = a.gap
    public._MIN_GAP["query1.finance.yahoo.com"] = a.gap
    public._MIN_GAP["web.ifzq.gtimg.cn"] = a.gap

    u = load(a.universe)
    first: dict[str, date] = {}
    for w in u.windows:
        first[w.symbol] = min(first.get(w.symbol, w.start), w.start)
    first.setdefault(MARKET_REFERENCE, u.known_from)

    manifest: dict[str, object] = {"universe": a.universe, "built": date.today().isoformat(), "stocks": {}}
    stocks: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as tmp:
        cache = PublicSource(Path(tmp))
        strikes = dict.fromkeys((name for name, _ in SOURCES), 0)
        for i, (symbol, since) in enumerate(sorted(first.items()), 1):
            try:
                source, frame = fetch(symbol, max(since, u.known_from), strikes)
            except DataError as exc:
                stocks[symbol] = {"missing": str(exc)}
                print(f"[{i}/{len(first)}] {symbol} missing: {exc}", flush=True)
                continue
            frame = cache.store(symbol, frame, source, FROM)
            stocks[symbol] = {"source": source, "from": str(frame.index[0].date()), "to": str(frame.index[-1].date())}
            print(f"[{i}/{len(first)}] {symbol} {source} {stocks[symbol]['from']} → {stocks[symbol]['to']}", flush=True)
        manifest["stocks"] = stocks
        # Board lots and names, so an offline run sizes the fund in whole lots.
        if MARKET_REFERENCE not in cache.info([MARKET_REFERENCE]) or not (cache.cache_dir / "hkex.json").exists():
            print("HKEX securities list unavailable; not publishing an archive without board lots")
            return 1
        with tarfile.open(a.out, "w:gz") as tar:
            for path in [*sorted(cache.cache_dir.glob("HK_*.parquet")), *sorted(cache.cache_dir.glob("*.json"))]:
                tar.add(path, arcname=path.name)
            body = json.dumps(manifest, ensure_ascii=False, indent=1).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    missing = [s for s, v in stocks.items() if isinstance(v, dict) and "missing" in v]
    print(f"{len(first) - len(missing)} of {len(first)} stocks; missing: {', '.join(missing) or 'none'}")
    # The reference fund is required; a few delisted names may be missing and are reported as such.
    return 1 if MARKET_REFERENCE in missing or len(missing) > len(first) // 10 else 0


if __name__ == "__main__":
    sys.exit(main())
