"""A folder of strategies verified on one universe, one period and one fee plan, ranked by what
each keeps a year after Hong Kong costs.

The folder holds ``board.yaml`` (the shared terms) and ``strategies/*.yaml``, one strategy per
file. ``futu-algo board`` writes ``results.json`` and ``README.md`` beside them.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from futu_algo.data.public import PublicSource
from futu_algo.errors import ConfigError, FutuAlgoError
from futu_algo.i18n import t, using
from futu_algo.verify.card import judgment, pct
from futu_algo.verify.engine import Verdict, VerifyEngine, VerifyRequest
from futu_algo.verify.universe import load as load_universe

LANGS = ("zh-Hans", "zh-Hant", "en")


@dataclass(frozen=True)
class Terms:
    universe: str = "hsi"
    start: date | None = None
    end: date | None = None
    ticket: float = 100_000
    plan: str = "futu"
    slippage_ticks: float = 1.0


@dataclass(frozen=True)
class Entry:
    slug: str
    name: str
    author: str
    strategy: str
    params: dict[str, Any] = field(default_factory=dict)
    hold: int | None = None
    note: str | None = None


def load_terms(folder: Path) -> Terms:
    path = folder / "board.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}
    raw = raw or {}
    return Terms(
        universe=str(raw.get("universe", "hsi")),
        start=_day(raw.get("start")),
        end=_day(raw.get("end")),
        ticket=float(raw.get("ticket", 100_000)),
        plan=str(raw.get("plan", "futu")),
        slippage_ticks=float(raw.get("slippage_ticks", 1.0)),
    )


def _day(x: Any) -> date | None:
    if x is None or isinstance(x, date):
        return x
    return date.fromisoformat(str(x))


def load_entry(path: Path) -> Entry:
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name}: not valid YAML ({exc})") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name}: expected keys name, author and formula (or strategy)")
    formula, builtin = raw.get("formula"), raw.get("strategy")
    if bool(formula) == bool(builtin):
        raise ConfigError(f"{path.name}: give exactly one of formula or strategy")
    for key in ("name", "author"):
        if not str(raw.get(key) or "").strip():
            raise ConfigError(f"{path.name}: {key} is missing")
    unknown = set(raw) - {"name", "author", "formula", "strategy", "params", "hold", "note"}
    if unknown:
        raise ConfigError(f"{path.name}: unknown keys {', '.join(sorted(unknown))}")
    return Entry(
        slug=path.stem,
        name=str(raw["name"]).strip(),
        author=str(raw["author"]).strip().lstrip("@"),
        strategy=str(formula or builtin).strip(),
        params=dict(raw.get("params") or {}),
        hold=int(raw["hold"]) if raw.get("hold") else None,
        note=str(raw["note"]).strip() if raw.get("note") else None,
    )


def entries(folder: Path) -> list[Entry]:
    return [load_entry(p) for p in sorted((folder / "strategies").glob("*.yaml"))]


def verify_entry(entry: Entry, terms: Terms, engine: VerifyEngine) -> Verdict:
    req = VerifyRequest(
        strategy=entry.strategy,
        symbols=(),
        universe=terms.universe,
        start=terms.start,
        end=terms.end,
        ticket=terms.ticket,
        plan=terms.plan,
        slippage_ticks=terms.slippage_ticks,
        params=entry.params,
        hold=entry.hold,
        name=entry.name,
        tickets=(terms.ticket,),
    )
    return engine.run(req)


def row(entry: Entry, v: Verdict) -> dict[str, Any]:
    p = v.pooled
    assert p is not None
    c = p.costs
    return {
        "slug": entry.slug,
        "name": entry.name,
        "author": entry.author,
        "note": entry.note,
        "formula": v.formula,
        "strategy": v.strategy,
        "params": v.params_given,
        "hold_bars": entry.hold,
        "gross": p.gross,
        "net": p.net,
        "costs": {
            "stamp": c.stamp_duty,
            "exchange": c.statutory - c.stamp_duty,
            "broker": c.broker,
            "slippage": c.slippage,
            "total": c.total,
        },
        "trips_per_year": p.trades_per_year,
        "edge_per_trip": p.edge_per_trade,
        "cost_per_trip": p.cost_per_trade,
        "beat_hold": p.beat_hold,
        "stocks": p.stocks,
        "years": [{"year": y.year, "strategy": y.strategy, "hold": y.hold} for y in p.by_year],
        "lookahead_ok": v.lookahead_ok,
        "judgment": {lang: _in(lang, judgment, v) for lang in LANGS},
    }


def _in(lang: str, fn: Any, *args: Any) -> str:
    with using(lang):
        return str(fn(*args))


def run(folder: Path, source: PublicSource, only: list[str] | None = None) -> dict[str, Any]:
    terms = load_terms(folder)
    engine = VerifyEngine(source)
    rows: list[dict[str, Any]] = []
    failed: dict[str, str] = {}
    verdicts: list[Verdict] = []
    for entry in entries(folder):
        if only and entry.slug not in only:
            continue
        try:
            v = verify_entry(entry, terms, engine)
        except FutuAlgoError as exc:
            failed[entry.slug] = str(exc)
            continue
        verdicts.append(v)
        rows.append(row(entry, v))
    rows.sort(key=lambda r: r["net"], reverse=True)
    pooled = [v for v in verdicts if v.pooled is not None]
    if not pooled:
        return {"terms": None, "entries": rows, "failed": failed}
    # A long warm-up shortens a recently listed stock's first window, so the page's yardstick is
    # holding as measured by the entry that covers the most stock-years.
    first = max(pooled, key=lambda v: v.pooled.stock_years if v.pooled else 0.0)
    p = first.pooled
    assert p is not None
    members = load_universe(terms.universe)
    return {
        "terms": {
            "universe": terms.universe,
            "start": first.start,
            "end": first.end,
            "ticket": terms.ticket,
            "plan": terms.plan,
            "slippage_ticks": terms.slippage_ticks,
            "membership_until": members.known_until.isoformat(),
        },
        "hold": p.hold,
        "hold_years": [{"year": y.year, "hold": y.hold} for y in p.by_year],
        "market_per_year": first.market["hold_per_year"] if first.market else None,
        "stocks": p.stocks,
        "stock_years": p.stock_years,
        "missing": p.missing,
        "entries": rows,
        "failed": failed,
        "generated": datetime.now().date().isoformat(),
    }


def write(folder: Path, results: dict[str, Any]) -> None:
    (folder / "results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8"
    )
    (folder / "README.md").write_text(markdown(results), encoding="utf-8")


def _pp(x: float | None) -> str:
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:+.1f}%".replace("-", "−")


def markdown(results: dict[str, Any]) -> str:
    """The board as the repository shows it, in simplified Chinese with an English line."""
    terms = results["terms"]
    rows = results["entries"]
    with using("zh-Hans"):
        lines = [
            "# 港股策略榜",
            "",
            "每个策略都在同一份数据、同样的条件下验证：",
            f"{t('universe.hsi')}，{terms['start']} 到 {terms['end']}，"
            f"每只本金 {terms['ticket'] / 10_000:g} 万港元，"
            f"{t('verify.plan.short.' + terms['plan'])}，滑点每边 {terms['slippage_ticks']:g} 个价位。"
            f"每只股票从进入指数那天起才能买，被剔除前一天全部卖出。",
            "",
            f"同样的股票、同样的时段，拿着不动：年化 **{_pp(results['hold'])}**。"
            + (f"同期盈富基金 2800：年化 {_pp(results['market_per_year'])}。" if results.get("market_per_year") is not None else ""),
            "",
            "| | 策略 | 作者 | 不扣成本 | 成本 | 扣完成本 | 每年来回 | 跑赢拿着不动 |",
            "|--:|:--|:--|--:|--:|--:|--:|--:|",
        ]
        for i, r in enumerate(rows, 1):
            name = r["name"].replace("|", "\\|")
            lines.append(
                f"| {i} | [{name}](strategies/{r['slug']}.yaml) | {_author(r['author'])} | {_pp(r['gross'])} "
                f"| {pct(-r['costs']['total'], sign=True) if r['costs']['total'] else '0%'} "
                f"| **{_pp(r['net'])}** | {r['trips_per_year']:.1f} | {r['beat_hold']} / {r['stocks']} |"
            )
        lines += [
            "",
            "数字都是年化。成本 = 印花税 + 交易所收费 + 券商收费 + 滑点。"
            "跑赢拿着不动 = 扣完成本后，比同一只股票同一段时间拿着不动赚得多的股票数。",
            "",
            "## 上榜",
            "",
            "在 `board/strategies/` 加一个 YAML 文件，开 PR。CI 会在同一份数据上验证它，"
            "把结单写进检查结果；合并后榜单自动更新。",
            "",
            "```yaml",
            "name: 5 日线上穿 20 日线",
            "author: your-github-name",
            "formula: |",
            "  BUY: CROSS(MA(C,5), MA(C,20));",
            "  SELL: CROSS(MA(C,20), MA(C,5));",
            "```",
            "",
            "提交前可以在本地跑同一套验证：`futu-algo board board --only 文件名`（不带 .yaml）。",
            "",
            f"数据截至 {results['generated']}。指数名单来自恒生指数公司历次季度检讨公告，"
            f"已退市的成分股也算在内{_missing(results)}。",
            "",
            "*English: every strategy here is verified on Hang Seng Index members as they were at the time, "
            "after stamp duty, exchange fees, Futu's fees and one tick of slippage each side, "
            "beside just holding the same stocks for the same days. Figures are a year.*",
            "",
        ]
    return "\n".join(lines)


def _author(name: str) -> str:
    return f"[@{name}](https://github.com/{name})" if name.replace("-", "").isalnum() else name


def _missing(results: dict[str, Any]) -> str:
    missing = results.get("missing") or []
    if not missing:
        return ""
    codes = "、".join(m.split(".", 1)[-1] for m in missing)
    return f"；公开数据里找不到日线的 {len(missing)} 只没有算进去（{codes}）"
