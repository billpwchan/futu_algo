"""``futu-algo`` command line.

    futu-algo ask sell 100 NVDA            what doing nothing has to say about it; writes the idea down
    futu-algo score                        the ideas so far against doing nothing, the index and a dart
    futu-algo race "claude -p"             enter a model into the race against doing nothing (or: deepseek, my_rule.py)
    futu-algo score trades.csv             the same for the trades in a file, a broker's or a bot's
    futu-algo review statement.xlsx        did this year's trades beat doing nothing (file or --opend)
    futu-algo verify "<formula>" 00700     what a strategy keeps after HK costs (no account needed)
    futu-algo init config.yaml             write a commented starter config (+ .env.example)
    futu-algo check -c config.yaml         validate config and test the OpenD connection
    futu-algo web -c config.yaml           web console (add --engine to start trading)
    futu-algo web --demo                   web console on a simulated OpenD, no account needed
    futu-algo trade -c config.yaml         run the paper-trading engine headless
    futu-algo backtest -c config.yaml      run the configured backtest (flags override)
    futu-algo replay -c config.yaml        replay cached bars through the live engine
    futu-algo screen -c config.yaml -p X   run a screener preset
    futu-algo data fetch|list|quota        manage the local bar cache
    futu-algo strategies                   list strategies and parameters
    futu-algo account|positions|orders     inspect the Futu account
    futu-algo cancel-all | flatten         emergency order/position controls
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import os
import shutil
import signal
import sys
import tempfile
import threading
import uuid
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from futu_algo import __version__
from futu_algo.config import EXAMPLE_CONFIG, AppConfig, apply_overrides, load_config, secret
from futu_algo.errors import FutuAlgoError
from futu_algo.logging_setup import setup_logging

log = logging.getLogger("futu_algo.cli")

ENV_EXAMPLE = """\
# Secrets for futu_algo. Copy to .env next to your config (never commit it).
FUTU_TRADE_PASSWORD_MD5=
FUTU_ALGO_SMTP_PASSWORD=
FUTU_ALGO_TELEGRAM_TOKEN=
FUTU_ALGO_WEB_TOKEN=
# Only if you deliberately enable REAL trading (trading.allow_real: true):
# FUTU_ALGO_ALLOW_REAL=1
"""


# --------------------------------------------------------------------------- helpers


def _load(args: argparse.Namespace) -> AppConfig:
    cfg = load_config(args.config)
    cfg = apply_overrides(cfg, getattr(args, "set", None) or [])
    return cfg


def _setup(cfg: AppConfig, args: argparse.Namespace, bus: Any = None) -> None:
    level = "DEBUG" if getattr(args, "verbose", False) else cfg.logging.level
    setup_logging(level, cfg.path(cfg.logging.dir) if cfg.logging.dir else None, bus)


def _pct(x: Any) -> str:
    return "" if x is None or x != x else f"{x:+.2%}"


def _num(x: Any, digits: int = 2) -> str:
    return "" if x is None or x != x else f"{x:,.{digits}f}"


def _table(rows: list[dict[str, Any]], cols: list[str]) -> str:
    if not rows:
        return "(none)"
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    line = "  ".join(c.ljust(widths[c]) for c in cols)
    out = [line, "  ".join("-" * widths[c] for c in cols)]
    out += ["  ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols) for r in rows]
    return "\n".join(out)


def _parse_params(items: list[str] | None) -> dict[str, Any]:
    import yaml

    out: dict[str, Any] = {}
    for item in items or []:
        if "=" not in item:
            raise FutuAlgoError(f"Parameter {item!r} must look like name=value")
        k, v = item.split("=", 1)
        out[k.strip()] = yaml.safe_load(v)
    return out


# --------------------------------------------------------------------------- commands


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if target.exists() and not args.force:
        print(f"{target} exists; use --force to overwrite", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(EXAMPLE_CONFIG, target)
    env_example = target.parent / ".env.example"
    if not env_example.exists():
        env_example.write_text(ENV_EXAMPLE, encoding="utf-8")
    print(f"Wrote {target} and {env_example}. Edit trading.universe, then run: futu-algo check -c {target}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    from futu_algo.app import App

    print(f"Config OK: {cfg.source_path}")
    print(f"  trading: {cfg.trading.env}/{cfg.trading.mode}, {cfg.trading.timeframe}, {len(cfg.trading.symbols)} symbol(s)")
    app = App(cfg)
    ok = True
    real_gate_open = True
    try:
        app.check_real_allowed()
    except FutuAlgoError as exc:
        print(f"  REAL trading gate: {exc}")
        ok = False
        real_gate_open = False
    try:
        _, state = app.gateway.call("default", "get_global_state", lambda ctx: ctx.get_global_state())
        print(f"  OpenD quote connection OK at {cfg.futu.host}:{cfg.futu.port}: market_hk={state.get('market_hk')}, logined={state.get('qot_logined')}")
        quota = app.data.source.quota()
        if quota:
            print(f"  history K-line quota: {quota.used} used, {quota.remaining} remaining")
        if cfg.trading.symbols:
            inst = app.instruments(cfg.trading.symbols)
            for sym, i in inst.items():
                print(f"    {sym} {i.name} lot {i.lot_size}")
    except FutuAlgoError as exc:
        print(f"  OpenD quote connection FAILED: {exc}")
        ok = False
    if cfg.trading.mode == "paper" and not real_gate_open:
        print("  Trade connection: skipped; the REAL account is not connected or unlocked while the gate is closed")
    elif cfg.trading.mode == "paper":
        try:
            from futu_algo.live.futu_broker import FutuBroker

            broker = FutuBroker(host=cfg.futu.host, port=cfg.futu.port, env=cfg.trading.env,
                                security_firm=cfg.futu.security_firm,
                                password_md5=os.environ.get(cfg.futu.trade_password_md5_env),
                                encrypt=bool(cfg.futu.rsa_private_key))
            broker.connect()
            acct = broker.account()
            print(f"  {cfg.trading.env} account {broker.acc_id}: equity {acct.equity:,.2f} {acct.currency}, cash {acct.cash:,.2f}")
            broker.close()
        except FutuAlgoError as exc:
            print(f"  Trade connection FAILED: {exc}")
            ok = False
    for name in ("email", "telegram"):
        ch = getattr(cfg.notify, name)
        if ch.enabled:
            has_credential = bool(secret(ch.password_env if name == "email" else ch.token_env))
            print(f"  notify.{name}: enabled, credential {'found' if has_credential else 'MISSING'}")
    app.shutdown()
    return 0 if ok else 2


def cmd_strategies(args: argparse.Namespace) -> int:
    from futu_algo.strategy.registry import available, load_strategy_paths

    if args.config:
        cfg = load_config(args.config)
        if cfg.strategy_paths:
            load_strategy_paths([cfg.path(p) for p in cfg.strategy_paths])
    out: list[dict[str, Any]] = []
    for name, cls in available().items():
        inst = cls()
        out.append({"name": name, "title": cls.title, "params": inst.params.model_dump(),
                    "warmup_bars": inst.warmup_bars(), "description": cls.description,
                    **({"schema": cls.param_schema()} if args.json else {})})
    if args.json:
        print(json.dumps(out, indent=2, default=str))
    else:
        for s in out:
            params = ", ".join(f"{k}={v}" for k, v in s["params"].items())
            print(f"{s['name']:<12} {s['title']}\n{'':<12} {s['description']}\n{'':<12} params: {params}\n")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    from futu_algo.app import App
    from futu_algo.backtest.runner import run_backtest, save_result

    updates: dict[str, Any] = {}
    if args.strategy:
        updates["strategy"] = {"name": args.strategy, "params": _parse_params(args.param)}
    elif args.param:
        updates["strategy"] = {"name": cfg.backtest.strategy.name, "params": {**cfg.backtest.strategy.params, **_parse_params(args.param)}}
    for field in ("symbols", "timeframe", "start", "end", "mode", "capital"):
        value = getattr(args, field)
        if value not in (None, []):
            updates[field] = value
    bt = cfg.backtest.model_validate({**cfg.backtest.model_dump(), **updates})
    app = App(cfg)
    result = run_backtest(cfg, app.fresh_data(True if args.offline else None), bt)
    out = save_result(result, cfg.path(args.out or bt.output_dir))
    summary = result.summary()
    rows = [
        {"book": name, "return": _pct(r["total_return"]), "cagr": _pct(r["cagr"]), "sharpe": _num(r["sharpe"]),
         "max_dd": _pct(r["max_drawdown"]), "trades": int(r["trades"] or 0), "win": _pct(r["win_rate"]).lstrip("+"),
         "fees": _num(r["total_fees"], 0), "buy&hold": _pct(r["buy_hold_return"])}
        for name, r in summary.iterrows()
    ]
    print(f"\n{result.strategy['name']} {result.strategy['params']} on {bt.timeframe}, {bt.start}..{bt.end or 'today'} ({bt.mode})\n")
    print(_table(rows, ["book", "return", "cagr", "sharpe", "max_dd", "trades", "win", "fees", "buy&hold"]))
    for w in result.warnings:
        print(f"  ! {w}")
    print(f"\nReport: {out}/result.json (open it in the web console's Backtest page)")
    app.shutdown()
    return 0


def cmd_replay(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    from futu_algo.app import App
    from futu_algo.live.replay import replay
    from futu_algo.timeframe import Timeframe

    app = App(cfg)
    tc = cfg.trading
    symbols = args.symbols or tc.symbols
    tf = Timeframe.parse(tc.timeframe)
    end = args.end or date.today()
    start = args.start or (end - timedelta(days=5))
    dm = app.fresh_data(True if args.offline else None)
    instruments = dm.instruments(symbols, cfg.data.lot_sizes)
    from futu_algo.strategy.registry import create_strategy

    warm = max(create_strategy(tc.strategy_for(s).name, tc.strategy_for(s).params).warmup_bars() for s in symbols)
    bars = {s: dm.load_bars(s, tf, start, end, warmup_bars=warm + 5) for s in symbols}
    tz = app.market.tz
    result = replay(cfg, bars, instruments, start=pd.Timestamp(start, tz=tz), capital=tc.capital or 1_000_000)
    fills = result.fills
    print(_table([{k: f[k] for k in ("time", "symbol", "side", "quantity", "price")} for f in fills[-50:]],
                 ["time", "symbol", "side", "quantity", "price"]))
    acct = result.broker.account()
    print(f"\n{len(fills)} fill(s); final equity {acct.equity:,.2f} (P/L {acct.equity - (tc.capital or 1_000_000):+,.2f}); fees {result.broker.fees_paid:,.2f}")
    app.shutdown()
    return 0


def cmd_screen(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    from futu_algo.app import App

    if args.preset not in cfg.screener.presets:
        print(f"Unknown preset {args.preset!r}; available: {', '.join(cfg.screener.presets)}", file=sys.stderr)
        return 1
    app = App(cfg)
    if args.notify:
        app.notifier.start()
    result = app.screener().run(args.preset, cfg.screener.presets[args.preset], notify=args.notify)
    cols = [c for c in ("symbol", "name", "last_price", "change_pct", "turnover_today", "signal") if any(c in r for r in result.rows)]
    rows = [{c: (_num(r.get(c)) if isinstance(r.get(c), float) else r.get(c, "")) for c in cols} for r in result.rows]
    print(_table(rows, cols))
    print(f"\n{len(result.rows)} of {result.matched} matched; saved {result.path}")
    for w in result.warnings:
        print(f"  ! {w}")
    if args.notify:
        import time as _t

        _t.sleep(2)  # let the background sender flush
        app.notifier.stop()
    app.shutdown()
    return 0


def cmd_data(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    from futu_algo.app import App
    from futu_algo.timeframe import Timeframe

    app = App(cfg)
    if args.data_cmd == "list":
        rows = [{"symbol": m["symbol"], "ktype": m["ktype"], "adjust": m["adjust"], "rows": m["rows"],
                 "coverage": " .. ".join(m["coverage"]), "updated": m["updated_at"]} for m in app.store.list_series()]
        print(_table(rows, ["symbol", "ktype", "adjust", "rows", "coverage", "updated"]))
    elif args.data_cmd == "quota":
        q = app.data.source.quota()
        print("quota unavailable" if q is None else f"{q.used} used, {q.remaining} remaining: {', '.join(sorted(q.codes))}")
    else:
        tf = Timeframe.parse(args.timeframe)
        symbols = args.symbols or cfg.trading.symbols
        dm = app.fresh_data(False)
        dm.instruments(symbols, cfg.data.lot_sizes)
        for sym in symbols:
            bars = dm.load_bars(sym, tf, args.start, args.end or date.today())
            print(f"{sym} {tf}: {len(bars)} bars")
        for w in dm.warnings:
            print(f"  ! {w}")
    app.shutdown()
    return 0


def _run_until_signal(stop: threading.Event) -> None:
    def handler(signum: int, _frame: Any) -> None:
        stop.set()

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)
    while not stop.wait(1):
        pass


def cmd_trade(args: argparse.Namespace) -> int:
    cfg = _load(args)
    if args.dry_run:
        cfg = apply_overrides(cfg, ["trading.mode=dry_run"])
    from futu_algo.app import App

    app = App(cfg)
    _setup(cfg, args, app.bus)
    app.start_services()
    engine = app.start_engine()
    print(f"Engine running ({engine.env}, {engine.tf}) on {', '.join(engine.symbols)}. Ctrl-C to stop.")
    stop = threading.Event()
    _run_until_signal(stop)
    print("Stopping...")
    app.shutdown()
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    import uvicorn

    from futu_algo.app import App
    from futu_algo.web.server import create_app

    if args.demo:
        from futu_algo.demo import build_demo_app

        work = Path(args.workdir) if args.workdir else Path(tempfile.mkdtemp(prefix="futu_algo_demo_"))
        app, _opend, _clock = build_demo_app(work, speed=args.speed)
        cfg = app.cfg
        token: str | None = ""
        print(f"Demo mode: simulated OpenD, synthetic prices, virtual clock x{args.speed}. Workspace: {work}")
    else:
        cfg = _load(args)
        if not args.config:
            # Verify needs no account; keep the console's own files out of the current folder.
            from futu_algo.data.public import default_cache_dir

            cfg.base_dir = default_cache_dir()
        app = App(cfg)
        token = secret(cfg.web.token_env)
    host = args.host or cfg.web.host
    port = args.port or cfg.web.port
    if host not in ("127.0.0.1", "localhost", "::1") and not token:
        print(f"Refusing to listen on {host} without a token: set {cfg.web.token_env}.", file=sys.stderr)
        return 1
    _setup(cfg, args, app.bus)
    app.start_services()
    if args.engine or cfg.web.autostart_engine:
        try:
            app.start_engine()
        except FutuAlgoError as exc:
            log.error("Engine not started: %s", exc)
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}/"
    print(f"Console: {url}{'?token=<your token>' if token else ''}")
    try:
        uvicorn.run(create_app(app, token=token, allowed_hosts=[host]), host=host, port=port, log_level="warning")
    finally:
        app.shutdown()
    return 0


def _broker(cfg: AppConfig) -> Any:
    from futu_algo.live.futu_broker import FutuBroker

    if cfg.trading.env == "REAL" and (not cfg.trading.allow_real or os.environ.get("FUTU_ALGO_ALLOW_REAL") != "1"):
        raise FutuAlgoError("REAL account access is gated: set trading.allow_real and FUTU_ALGO_ALLOW_REAL=1")
    broker = FutuBroker(host=cfg.futu.host, port=cfg.futu.port, env=cfg.trading.env,
                        security_firm=cfg.futu.security_firm,
                        password_md5=os.environ.get(cfg.futu.trade_password_md5_env),
                        encrypt=bool(cfg.futu.rsa_private_key))
    broker.connect()
    return broker


def cmd_account(args: argparse.Namespace) -> int:
    cfg = _load(args)
    _setup(cfg, args)
    broker = _broker(cfg)
    try:
        if args.command == "account":
            a = broker.account()
            print(json.dumps(a.to_dict(), indent=2))
        elif args.command == "positions":
            rows = [{"symbol": p.symbol, "name": p.name, "qty": p.quantity, "can_sell": p.can_sell,
                     "cost": _num(p.cost_price, 3), "last": _num(p.last_price, 3), "value": _num(p.market_value),
                     "pl": _num(p.unrealized_pl)} for p in broker.positions().values()]
            print(_table(rows, ["symbol", "name", "qty", "can_sell", "cost", "last", "value", "pl"]))
        elif args.command == "orders":
            rows = [{"id": o.order_id, "symbol": o.symbol, "side": o.side, "qty": o.quantity, "price": o.price,
                     "state": str(o.state), "filled": o.filled_qty, "avg": _num(o.avg_fill_price, 3), "remark": o.remark}
                    for o in broker.orders()]
            print(_table(rows, ["id", "symbol", "side", "qty", "price", "state", "filled", "avg", "remark"]))
        elif args.command == "cancel-all":
            n = 0
            for o in broker.orders():
                if o.state.is_open:
                    broker.cancel(o.order_id)
                    n += 1
            print(f"Cancelled {n} open order(s)")
        elif args.command == "flatten":
            from futu_algo.app import App
            from futu_algo.live.executor import limit_price
            from futu_algo.live.futu_broker import FutuQuoteProvider
            from futu_algo.live.models import OrderRequest

            app = App(cfg)
            quotes = FutuQuoteProvider(app.gateway)
            positions = broker.positions()
            targets = [p for s, p in positions.items() if not args.symbol or s == args.symbol]
            if not targets:
                print("No positions to flatten")
            inst = app.instruments([p.symbol for p in targets]) if targets else {}
            for p in targets:
                if not args.yes:
                    reply = input(f"Sell {p.can_sell} {p.symbol}? [y/N] ")
                    if reply.strip().lower() != "y":
                        continue
                q = quotes.quotes([p.symbol])[p.symbol]
                price = limit_price("SELL", q, inst[p.symbol], cfg.trading.order, pd.Timestamp.now(tz=app.market.tz).to_pydatetime())
                o = broker.place(OrderRequest(p.symbol, "SELL", p.can_sell, price, reason="cli flatten", remark="futu_algo:cli"))
                print(f"Sent SELL {p.can_sell} {p.symbol} @ {price}: {o.order_id} {o.state}")
            app.shutdown()
    finally:
        broker.close()
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    from futu_algo.data.public import PublicSource
    from futu_algo.errors import FormulaError
    from futu_algo.i18n import set_lang, t
    from futu_algo.market.costs import HKBrokerFees
    from futu_algo.verify import VerifyEngine, VerifyRequest
    from futu_algo.verify.card import render

    set_lang(args.lang)
    if bool(args.symbols) == bool(args.universe):
        key = "universe.with_symbols" if args.symbols else "universe.no_symbols"
        print(f"{t('verify.error')}{t(key)}", file=sys.stderr)
        return 2
    strategy = sys.stdin.read() if args.strategy == "-" else args.strategy
    params = _parse_params(args.param)
    broker = None
    if any(x is not None for x in (args.commission, args.min_commission, args.platform_fee)):
        base = HKBrokerFees()
        broker = HKBrokerFees(
            commission_rate=base.commission_rate if args.commission is None else args.commission / 100,
            commission_min=base.commission_min if args.min_commission is None else args.min_commission,
            platform_fee=base.platform_fee if args.platform_fee is None else args.platform_fee,
        )
    req = VerifyRequest(
        strategy=strategy,
        symbols=tuple(args.symbols),
        ticket=args.ticket,
        start=args.start,
        end=args.end,
        plan=args.plan,
        broker=broker,
        slippage_ticks=args.slippage_ticks,
        params=params,
        hold=args.hold,
        name=args.name,
        universe=args.universe,
    )
    try:
        verdict = VerifyEngine(PublicSource(offline=args.offline)).run(req)
    except (FormulaError, FutuAlgoError) as exc:
        print(f"{t('verify.error')}{exc}", file=sys.stderr)
        return 2
    payload = verdict.to_dict()
    if args.out:
        Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        render(verdict, detail=args.detail)
    if args.card is not None:
        from futu_algo.verify.share import card_name, save_png

        if len(verdict.symbols) != 1 or verdict.pooled is not None:
            print(f"{t('verify.error')}{t('share.one_stock')}", file=sys.stderr)
            return 2
        path = Path(args.card) if args.card else Path.cwd() / card_name(verdict)
        save_png(verdict, path, theme=args.theme)
        print(t("share.saved", path=str(path)), file=sys.stderr if args.json else sys.stdout)
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    from futu_algo.i18n import current, set_lang, t
    from futu_algo.review import PriceTables, ReviewError, read, read_file, review_year
    from futu_algo.review.render import render

    set_lang(args.lang)
    tables = PriceTables(Path(args.prices) if args.prices else None, offline=args.offline)
    try:
        if bool(args.file) == args.opend:
            raise ReviewError("source")
        if args.opend:
            from futu_algo.review.opend import read_opend

            ledger = read_opend(args.year or date.today().year, host=args.host, port=args.port)
        elif args.file == "-":
            ledger = read(sys.stdin.buffer.read())
        else:
            ledger = read_file(Path(args.file))
        report = review_year(ledger, tables.load, args.year)
    except FutuAlgoError as exc:
        print(f"{t('verify.error')}{exc}", file=sys.stderr)
        return 2
    payload = json.dumps(report.to_dict(), ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        Path(args.out).write_text(payload, encoding="utf-8")
    if args.json:
        print(payload)
    else:
        listed = any(x["key"].endswith(".HK") for x in report.stocks)
        render(report, detail=args.detail, names=tables.hk_names(current()) if listed else None)
    return 0


def cmd_ask(args: argparse.Namespace) -> int:
    from futu_algo import nothing
    from futu_algo.i18n import current, set_lang, t
    from futu_algo.nothing import render
    from futu_algo.review import PriceTables

    set_lang(args.lang)
    tables = PriceTables(Path(args.prices) if args.prices else None, offline=args.offline)
    try:
        answer = nothing.ask(args.idea, tables.load, by=args.by, note=args.note,
                             book=Path(args.book).expanduser() if args.book else None)
    except FutuAlgoError as exc:
        print(f"{t('verify.error')}{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(answer.to_dict(), ensure_ascii=False, indent=2))
    else:
        render.answer(answer, tables.hk_names(current()) if answer.idea.key.endswith(".HK") else None)
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    from futu_algo import nothing
    from futu_algo.i18n import current, set_lang, t
    from futu_algo.nothing import render
    from futu_algo.nothing.book import default_book, edited, read_file
    from futu_algo.review import PriceTables

    set_lang(args.lang)
    tables = PriceTables(Path(args.prices) if args.prices else None, offline=args.offline)
    try:
        book = Path(args.book).expanduser() if args.book else default_book()
        ideas = [i for f in args.files for i in read_file(Path(f).expanduser())] if args.files else nothing.read_book(book)
        chosen = [i for i in ideas if args.by in (None, i.by)]
        if not chosen:
            raise nothing.NothingError("nobody", by=args.by, book=book, names=", ".join(sorted({i.by for i in ideas})))
        result = replace(nothing.score(chosen, tables.load, daily=tables.month, base=args.base),
                         edited=[] if args.files else edited(book))
    except FutuAlgoError as exc:
        print(f"{t('verify.error')}{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        listed = any(r.idea.key.endswith(".HK") for r in result.rows)
        render.score(result, tables.hk_names(current()) if listed else None)
    return 0


def cmd_race(args: argparse.Namespace) -> int:
    from futu_algo.i18n import set_lang, t
    from futu_algo.race import fork
    from futu_algo.race.brain import brain_of
    from futu_algo.race.entry import Entry, enter, public
    from futu_algo.race.player import RaceError
    from futu_algo.race.render import nobody, show, summary
    from futu_algo.review import PriceTables

    set_lang(args.lang)
    # The page of the workflow run, when a fork plays there.
    page = os.environ.get("GITHUB_STEP_SUMMARY") if args.public else None
    entry: Entry | None = None
    try:
        tables = PriceTables(Path(args.prices)) if args.prices else None
        if args.player is None:
            if args.public or args.again or args.words:
                raise RaceError(t("race.no_player"))
            entry = Entry(public()["standing"])
        elif args.public and (args.name or args.folder):
            raise RaceError(t("race.own_only"))
        elif brain := brain_of(args.player, args.words or ""):
            if args.public:
                entry = fork.enter_public(fork.find(), brain, again=args.again, tables=tables)
            else:
                folder = Path(args.folder).expanduser() if args.folder else None
                entry = enter(brain, name=args.name, folder=folder, tables=tables, again=args.again)
    except FutuAlgoError as exc:
        print(f"{t('verify.error')}{exc}", file=sys.stderr)
        if page:
            _append(page, f"<pre>\n{html.escape(str(exc))}\n</pre>\n")
        return 2
    if page:
        _append(page, summary(entry))
    # GitHub obeys lines that begin with ::, and a model may write one.
    token = uuid.uuid4().hex if os.environ.get("GITHUB_ACTIONS") == "true" else ""
    if token:
        print(f"::stop-commands::{token}")
    if entry is None:
        nobody()
    elif args.json:
        print(json.dumps(entry.own or entry.public, ensure_ascii=False, indent=2))
    else:
        show(entry)
    if token:
        print(f"::{token}::")
    return 0


def _append(path: str, text: str) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def cmd_board(args: argparse.Namespace) -> int:
    from futu_algo.data.public import PublicSource
    from futu_algo.i18n import set_lang
    from futu_algo.verify import board

    set_lang(args.lang or "zh-Hans")
    folder = Path(args.folder)
    source = PublicSource(offline=args.offline)
    if args.summary is not None:
        return _board_summary(folder, source, args.only or [], Path(args.summary))
    results = board.run(folder, source, only=args.only)
    for slug, error in results["failed"].items():
        print(f"{slug}: {error}", file=sys.stderr)
    if results["terms"] is None:
        return 2
    if not args.only:
        board.write(folder, results)
    for i, r in enumerate(results["entries"], 1):
        print(f"{i:>3}  {r['net'] * 100:+6.1f}%  {r['name']}")
    return 2 if results["failed"] else 0


def _board_summary(folder: Path, source: Any, slugs: list[str], out: Path) -> int:
    """Each named entry's full statement, as Markdown for a pull request's check summary."""
    import io

    from rich.console import Console

    from futu_algo.errors import FormulaError
    from futu_algo.verify import VerifyEngine, board
    from futu_algo.verify.card import render

    terms = board.load_terms(folder)
    engine = VerifyEngine(source)
    parts: list[str] = []
    failed = False
    for slug in slugs:
        path = folder / "strategies" / f"{slug}.yaml"
        try:
            entry = board.load_entry(path)
            verdict = board.verify_entry(entry, terms, engine)
        except (FormulaError, FutuAlgoError, OSError) as exc:
            failed = True
            parts.append(f"### {slug}\n\n**没有通过：** {exc}\n")
            continue
        buf = io.StringIO()
        render(verdict, Console(file=buf, width=80, color_system=None, highlight=False))
        parts.append(f"### {entry.name}\n\n```\n{buf.getvalue().strip()}\n```\n")
    with out.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(parts) + "\n")
    print("\n".join(parts))
    return 1 if failed else 0


# --------------------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="futu-algo", description="Algorithmic trading for HK equities on Futu OpenAPI.")
    p.add_argument("--version", action="version", version=f"futu-algo {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def with_config(sp: argparse.ArgumentParser, required: bool = True) -> argparse.ArgumentParser:
        sp.add_argument("-c", "--config", required=required, help="YAML config file")
        sp.add_argument("--set", action="append", metavar="KEY=VALUE", help="override a config value (repeatable)")
        sp.add_argument("-v", "--verbose", action="store_true")
        return sp

    s = sub.add_parser(
        "verify",
        help="what a strategy keeps after Hong Kong costs; public data, no account",
        description="Run a strategy or a 通达信/富途 formula on public daily data and show what it keeps "
        "after stamp duty, fees and slippage, against simply holding the stock.",
    )
    s.add_argument("strategy", help="built-in name (macd, ma_cross, ...), a formula file, formula text, or - for stdin")
    s.add_argument("symbols", nargs="*", help="00700, 0700.HK, HK.00700 ...")
    s.add_argument("--universe", choices=["hsi"],
                   help="every Hang Seng Index member while it was in the index, in place of symbols")
    s.add_argument("--ticket", type=float, default=100_000, help="money put in, HKD (default 100000)")
    s.add_argument("--start", type=date.fromisoformat,
                   help="default: ten years ago; with --universe, the last ten full years")
    s.add_argument("--end", type=date.fromisoformat, help="default: the last full day")
    s.add_argument("--plan", choices=["futu", "statutory"], default="futu",
                   help="broker fees: Futu HK fixed plan, or none (statutory costs only)")
    s.add_argument("--commission", type=float, metavar="PCT", help="custom commission, percent of value")
    s.add_argument("--min-commission", type=float, metavar="HKD", help="custom minimum commission per order")
    s.add_argument("--platform-fee", type=float, metavar="HKD", help="custom platform fee per order")
    s.add_argument("--slippage-ticks", type=float, default=1.0, help="ticks lost on each fill (default 1)")
    s.add_argument("-p", "--param", action="append", metavar="NAME=VALUE", help="formula or strategy parameter")
    s.add_argument("--hold", type=int, metavar="N", help="sell N bars after buying (for formulas without SELL)")
    s.add_argument("--name", help="what to call the strategy on the statement and the share image")
    s.add_argument("--detail", action="store_true", help="also show year by year, other tickets and the fee schedule")
    s.add_argument("--card", nargs="?", const="", metavar="PNG",
                   help="also save a share image (one stock); default name in the current folder")
    s.add_argument("--theme", choices=["paper", "ink"], default="paper", help="share image ground (default paper)")
    s.add_argument("--json", action="store_true", help="print every number as JSON")
    s.add_argument("--out", help="also write the JSON to this file")
    s.add_argument("--lang", help="en, zh-Hans or zh-Hant (default: system language)")
    s.add_argument("--offline", action="store_true", help="use cached data only")
    s.set_defaults(func=cmd_verify)
    s = sub.add_parser(
        "ask",
        help="before a trade: what doing nothing has to say about it; writes the idea down",
        description="Say what you, or your agent, want to do. Do Nothing answers with what stocks did after a move "
        "like this one and what the trade costs, and writes the idea down so that `score` can tell who was right.",
    )
    s.add_argument("idea", nargs="+", metavar="WORD", help="sell 100 NVDA; buy 200 00700 at 610. Without a price, the last close")
    s.add_argument("--by", default="me", metavar="NAME", help="whose idea it is, such as the agent's name (default: me)")
    s.add_argument("--note", default="", help="the reason, for later")
    s.set_defaults(func=cmd_ask)
    ask = s
    s = sub.add_parser(
        "score",
        help="the ideas written down so far, or the trades in a file, against doing nothing, the index and a dart",
        description="Price every idea in the book as if it had been done, dividends, splits and fees included, and "
        "compare it with leaving the account alone, with the same money in the index, and with random stocks.",
    )
    s.add_argument("files", nargs="*", metavar="FILE", help="trades instead of the book: a broker's export, a bot's log "
                   "as CSV, or other books; each file is scored under its name")
    s.add_argument("--by", metavar="NAME", help="only the ideas of this person or agent")
    s.add_argument("--base", metavar="CCY", help="currency of the result (default: the one most ideas are in)")
    s.set_defaults(func=cmd_score)
    race = sub.add_parser(
        "race",
        help="AI models against doing nothing, on the same US stocks; enter your own",
        description="Without a player, the standing of the public race and the orders for the next session. With one, "
        "it gets the same material and the same portfolio as the others, and its record is kept on this computer, or in your "
        "fork on GitHub with --public.",
    )
    race.add_argument("player", nargs="?", metavar="PLAYER", help='a command that reads a question and prints an answer, in quotes: "claude -p"; '
                      "or a model whose key you have: deepseek, openrouter/z-ai/glm-5.3:free; or a file with a function trade(portfolio, market, news); "
                      "or a folder like race/ in the repository")
    race.add_argument("--words", metavar="TEXT", help="your own instructions to the model or command")
    race.add_argument("--public", action="store_true", help="enter the race for everybody to see: the orders go to the branch player of your fork")
    race.add_argument("--again", action="store_true", help="answer once more for a session that has its orders, as long as there is time")
    race.add_argument("--name", help="what to call your player (default: from the command, the model or the file)")
    race.add_argument("--folder", metavar="DIR", help="where its record is kept (default: ~/.do-nothing-race)")
    race.add_argument("--json", action="store_true", help="print the answer as JSON")
    race.add_argument("--lang", help="en, zh-Hans or zh-Hant (default: system language)")
    race.add_argument("--prices", metavar="DIR", help="folder with prices-YEAR.bin, instead of downloading them")
    race.set_defaults(func=cmd_race)
    for x in (ask, s):
        x.add_argument("--book", metavar="PATH", help="the book (default: $DO_NOTHING_BOOK or ~/.do-nothing.csv)")
        x.add_argument("--json", action="store_true", help="print the answer as JSON")
        x.add_argument("--lang", help="en, zh-Hans or zh-Hant (default: system language)")
        x.add_argument("--prices", metavar="DIR", help="folder with prices-YEAR.bin, instead of downloading them")
        x.add_argument("--offline", action="store_true", help="use cached prices only")
    s = sub.add_parser(
        "review",
        help="did this year's trades beat doing nothing; from your broker's file, read on this computer",
        description="Read a Futu/moomoo annual statement (.xlsx), an IBKR activity statement (.csv) or any list of "
        "fills, price every trade again at the end of the year, and show what the trades added or cost "
        "against making none of them. The file stays on this computer.",
    )
    s.add_argument("file", nargs="?", metavar="FILE", help="the statement or list of fills, or - for stdin")
    s.add_argument("--opend", action="store_true",
                   help="read your own fills from a running Futu OpenD instead of a file (only queries, never orders)")
    s.add_argument("--host", default="127.0.0.1", help="OpenD address (default 127.0.0.1)")
    s.add_argument("--port", type=int, default=11111, help="OpenD port (default 11111)")
    s.add_argument("--year", type=int, help="default: the latest year with trades, in January and February the one before; "
                        "with --opend, this year")
    s.add_argument("--detail", action="store_true", help="also show every stock and every trade")
    s.add_argument("--json", action="store_true", help="print every number as JSON")
    s.add_argument("--out", metavar="PATH", help="also write the JSON to this file")
    s.add_argument("--lang", help="en, zh-Hans or zh-Hant (default: system language)")
    s.add_argument("--prices", metavar="DIR", help="folder with prices-YEAR.bin, instead of downloading them")
    s.add_argument("--offline", action="store_true", help="use cached prices only")
    s.set_defaults(func=cmd_review)

    s = sub.add_parser(
        "board",
        help="verify every strategy in a board folder on one universe and rank them",
        description="Verify every strategy in FOLDER/strategies/*.yaml on the terms in FOLDER/board.yaml "
        "and write FOLDER/results.json and FOLDER/README.md.",
    )
    s.add_argument("folder", nargs="?", default="board")
    s.add_argument("--only", nargs="+", metavar="SLUG", help="verify just these entries (file names without .yaml)")
    s.add_argument("--summary", metavar="MD", help="append each --only entry's statement to this Markdown file")
    s.add_argument("--offline", action="store_true", help="use cached data only")
    s.add_argument("--lang", help="language of the statements (default zh-Hans)")
    s.set_defaults(func=cmd_board)

    s = sub.add_parser("init", help="write a starter config")
    s.add_argument("path", nargs="?", default="config.yaml")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    with_config(sub.add_parser("check", help="validate config and connectivity")).set_defaults(func=cmd_check)

    s = sub.add_parser("strategies", help="list strategies")
    s.add_argument("-c", "--config")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_strategies)

    s = with_config(sub.add_parser("backtest", help="run a backtest"))
    s.add_argument("-s", "--strategy")
    s.add_argument("-p", "--param", action="append", metavar="NAME=VALUE")
    s.add_argument("--symbols", nargs="+")
    s.add_argument("-t", "--timeframe")
    s.add_argument("--start", type=date.fromisoformat)
    s.add_argument("--end", type=date.fromisoformat)
    s.add_argument("--mode", choices=["portfolio", "scan"])
    s.add_argument("--capital", type=float)
    s.add_argument("--offline", action="store_true", help="use cached data only")
    s.add_argument("--out", help="report directory (default backtest.output_dir)")
    s.set_defaults(func=cmd_backtest)

    s = with_config(sub.add_parser("replay", help="replay cached bars through the live engine"))
    s.add_argument("--symbols", nargs="+")
    s.add_argument("--start", type=date.fromisoformat)
    s.add_argument("--end", type=date.fromisoformat)
    s.add_argument("--offline", action="store_true")
    s.set_defaults(func=cmd_replay)

    s = with_config(sub.add_parser("screen", help="run a screener preset"))
    s.add_argument("-p", "--preset", required=True)
    s.add_argument("--notify", action="store_true", help="send the result via the configured channels")
    s.set_defaults(func=cmd_screen)

    s = with_config(sub.add_parser("data", help="bar cache"))
    s.add_argument("data_cmd", choices=["fetch", "list", "quota"])
    s.add_argument("--symbols", nargs="+")
    s.add_argument("-t", "--timeframe", default="DAY")
    s.add_argument("--start", type=date.fromisoformat, default=date.today() - timedelta(days=365))
    s.add_argument("--end", type=date.fromisoformat)
    s.set_defaults(func=cmd_data)

    s = with_config(sub.add_parser("trade", help="run the live (paper) engine headless"))
    s.add_argument("--dry-run", action="store_true", help="fill locally; send nothing to Futu")
    s.set_defaults(func=cmd_trade)

    s = with_config(sub.add_parser("web", help="web console"), required=False)
    s.add_argument("--host")
    s.add_argument("--port", type=int)
    s.add_argument("--engine", action="store_true", help="start the trading engine too")
    s.add_argument("--demo", action="store_true", help="simulated OpenD and synthetic market")
    s.add_argument("--speed", type=float, default=1.0, help="demo clock speed")
    s.add_argument("--workdir", help="demo workspace (default: a temp dir)")
    s.set_defaults(func=cmd_web)

    for name, helptext in (("account", "account summary"), ("positions", "positions"), ("orders", "today's orders"),
                           ("cancel-all", "cancel all open orders")):
        with_config(sub.add_parser(name, help=helptext)).set_defaults(func=cmd_account)
    s = with_config(sub.add_parser("flatten", help="sell positions at an aggressive limit"))
    s.add_argument("--symbol")
    s.add_argument("-y", "--yes", action="store_true")
    s.set_defaults(func=cmd_account)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except FutuAlgoError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
