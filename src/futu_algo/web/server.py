"""Web console: a FastAPI JSON API plus a static single-page app.

Security model:

* Binds to 127.0.0.1 by default. Binding elsewhere requires a token (``web.token_env``),
  enforced by the CLI.
* When a token is configured, every ``/api`` request must carry it (``Authorization:
  Bearer``, the ``futu_algo_token`` cookie, or ``?token=`` for the event stream).
* Every state-changing request must carry the ``X-Futu-Algo: 1`` header. Browsers cannot
  add custom headers to cross-site requests without a CORS preflight, which this server
  never approves, so another website cannot drive the engine through a visitor's browser.
* Requests must name an allowed host in ``Host`` (127.0.0.1, localhost, ::1, ``web.host`` and
  ``web.allowed_hosts``), so a DNS-rebinding page cannot reach the console, and a
  state-changing ``/api`` request whose ``Origin`` is another host is refused.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import queue
import uuid
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote, urlsplit

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from futu_algo import __version__
from futu_algo.app import App
from futu_algo.backtest.runner import _num, build_cost_model
from futu_algo.config import secret
from futu_algo.data.public import PublicSource
from futu_algo.errors import ConfigError, FormulaError, FutuAlgoError
from futu_algo.events import Event
from futu_algo.i18n import t, using
from futu_algo.live.statement import build_statement
from futu_algo.market.calendar import minutes_to_close
from futu_algo.market.costs import HKBrokerFees
from futu_algo.strategy.registry import available
from futu_algo.verify import VerifyEngine, VerifyRequest
from futu_algo.verify.card import chart_labels, judge, present
from futu_algo.verify.engine import Verdict, user_symbol
from futu_algo.verify.share import THEMES, card_name, png

log = logging.getLogger(__name__)
STATIC = Path(__file__).with_name("static")
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


# --------------------------------------------------------------------------- request models


class HaltBody(BaseModel):
    reason: str = "manual (console)"


class FlattenBody(BaseModel):
    symbol: str | None = None


class VerifyBody(BaseModel):
    strategy: str
    symbols: list[str] = Field(min_length=1, max_length=40)
    ticket: float = Field(100_000, gt=0)
    start: date | None = None
    end: date | None = None
    plan: Literal["futu", "statutory", "custom"] = "futu"
    commission: float | None = Field(None, ge=0, description="percent of value")
    min_commission: float | None = Field(None, ge=0)
    platform_fee: float | None = Field(None, ge=0)
    slippage_ticks: float = Field(1.0, ge=0, le=20)
    params: dict[str, Any] = Field(default_factory=dict)
    hold: int | None = Field(None, ge=1)
    name: str | None = Field(None, max_length=60)
    lang: str | None = None


# --------------------------------------------------------------------------- helpers


def _clean(obj: Any) -> Any:
    """JSON-safe: NaN/inf -> null, numpy scalars -> Python, timestamps -> ISO."""
    return _num(obj)


def _json(obj: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(_clean(obj), status_code=status)


def _loads(text: Any) -> Any:
    if not isinstance(text, str):
        return text
    try:
        return json.loads(text)
    except ValueError:
        return text


def _url_host(url: str) -> str | None:
    """Lower-case host name of a URL, without port or IPv6 brackets; None if malformed."""
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


# --------------------------------------------------------------------------- app factory


def create_app(app: App, *, token: str | None = None, allowed_hosts: Iterable[str] = (),
               source: PublicSource | None = None) -> FastAPI:
    """``allowed_hosts`` adds host names to the local ones, ``web.host`` and ``web.allowed_hosts``."""
    cfg = app.cfg
    api = FastAPI(title="futu_algo console", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json")
    token = token if token is not None else secret(cfg.web.token_env)
    hosts = {h.strip().strip("[]").lower() for h in (*LOCAL_HOSTS, cfg.web.host, *cfg.web.allowed_hosts, *allowed_hosts)}
    api.state.app = app

    @api.middleware("http")
    async def guard(request: Request, call_next: Any) -> Any:
        path = request.url.path
        if _url_host("//" + request.headers.get("host", "")) not in hosts:
            return JSONResponse({"detail": "Host not allowed: add it to web.allowed_hosts"}, status_code=400)
        if path.startswith("/api") and path not in ("/api/health",):
            if token:
                supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
                supplied = supplied or request.cookies.get("futu_algo_token", "") or request.query_params.get("token", "")
                if not hmac.compare_digest(supplied.encode(), token.encode()):
                    return JSONResponse({"detail": "Unauthorized: missing or wrong console token"}, status_code=401)
            if request.method in MUTATING and request.headers.get("x-futu-algo") != "1":
                return JSONResponse({"detail": "Missing X-Futu-Algo header"}, status_code=403)
            origin = request.headers.get("origin")
            if request.method in MUTATING and origin is not None and _url_host(origin) not in hosts:
                return JSONResponse({"detail": "Cross-origin request refused"}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if not path.startswith("/api"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; connect-src 'self'; frame-ancestors 'none'",
            )
        return response

    @api.exception_handler(FutuAlgoError)
    async def _domain_error(_: Request, exc: FutuAlgoError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    # ------------------------------------------------------------------ status

    @api.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "token_required": bool(token)}

    @api.get("/api/status")
    def status() -> JSONResponse:
        engine = app.engine
        now = engine.clock() if engine else datetime.now(UTC)
        try:
            phase = str(app.calendar.phase(now))
        except Exception:
            phase = "unknown"
        return _json({
            "version": __version__,
            "config_path": str(cfg.source_path) if cfg.source_path else None,
            "now": now.isoformat(),
            "market": app.market.code,
            "market_tz": app.market.tz,
            "phase": phase,
            "minutes_to_close": minutes_to_close(now, app.market),
            "trading": {
                "env": cfg.trading.env, "mode": cfg.trading.mode, "timeframe": cfg.trading.timeframe,
                "symbols": cfg.trading.symbols, "sizing": cfg.trading.sizing.model_dump(),
            },
            "engine": engine.status() if engine else None,
            "notifications": [c.name for c in app.notifier.channels],
            "offline": cfg.data.offline,
            "token_required": bool(token),
        })

    # ------------------------------------------------------------------ engine

    def _engine() -> Any:
        if app.engine is None or app.engine.state != "running":
            raise HTTPException(409, "Engine is not running")
        return app.engine

    @api.post("/api/engine/start")
    def engine_start() -> JSONResponse:
        engine = app.start_engine()
        return _json(engine.status())

    @api.post("/api/engine/stop")
    def engine_stop() -> JSONResponse:
        app.stop_engine()
        return _json({"state": app.engine.state if app.engine else "stopped"})

    @api.post("/api/engine/halt")
    def engine_halt(body: HaltBody) -> JSONResponse:
        _engine().halt(body.reason)
        return _json({"halted": True})

    @api.post("/api/engine/resume")
    def engine_resume() -> JSONResponse:
        _engine().resume("console")
        return _json({"halted": False})

    @api.post("/api/engine/flatten")
    def engine_flatten(body: FlattenBody) -> JSONResponse:
        n = _engine().flatten(body.symbol, reason="flatten from console")
        return _json({"positions": n})

    @api.post("/api/engine/cancel-all")
    def engine_cancel_all() -> JSONResponse:
        return _json({"cancelled": _engine().cancel_all()})

    @api.post("/api/engine/summary")
    def engine_summary() -> JSONResponse:
        return _json(_engine().daily_summary())

    # ----------------------------------------------------------------- account

    @api.get("/api/account")
    def account() -> JSONResponse:
        engine = app.engine
        if engine is None or engine.account is None:
            return _json({"account": None, "positions": [], "source": "none"})
        positions = [p.to_dict() for p in engine.positions.values()]
        return _json({
            "account": engine.account.to_dict(),
            "positions": positions,
            "day_start_equity": engine.day_start_equity,
            "env": engine.env,
            "source": "engine",
        })

    @api.get("/api/orders")
    def orders(limit: int = 200, open_only: bool = False) -> JSONResponse:
        return _json(app.state.orders(limit=limit, open_only=open_only))

    @api.get("/api/fills")
    def fills(limit: int = 200, today: bool = False) -> JSONResponse:
        since = None
        if today:
            since = pd.Timestamp.now(tz=app.market.tz).normalize().tz_convert("UTC").isoformat()
        return _json(app.state.fills(limit=limit, since_iso=since))

    @api.get("/api/signals")
    def signals(limit: int = 200, symbol: str | None = None, actions_only: bool = False) -> JSONResponse:
        rows = app.state.signals(limit=limit * (5 if actions_only else 1), symbol=symbol)
        if actions_only:
            rows = [r for r in rows if r["action"] not in ("hold", "warmup")][:limit]
        return _json([{**r, "detail": _loads(r.get("detail"))} for r in rows])

    @api.get("/api/intents")
    def intents(limit: int = 200) -> JSONResponse:
        return _json(app.state.intents(limit=limit))

    @api.get("/api/equity")
    def equity(days: int = 1) -> JSONResponse:
        now = app.engine.clock() if app.engine else datetime.now(UTC)
        since = (pd.Timestamp(now).tz_convert("UTC") - timedelta(days=days)).isoformat(timespec="seconds")
        rows = app.state.equity_curve(since_iso=since)
        return _json(rows)

    @api.get("/api/events")
    def events(limit: int = 200, kinds: str | None = None) -> JSONResponse:
        rows = app.state.events(limit=limit, kinds=kinds.split(",") if kinds else None)
        return _json([{**r, "data": _loads(r.get("data"))} for r in rows])

    @api.get("/api/stream")
    async def stream(request: Request) -> StreamingResponse:
        q = app.bus.open_queue(maxsize=2000)
        backlog = [e for e in app.bus.recent(1000) if e.kind not in ("bar", "log")][-150:]

        async def gen() -> Any:
            try:
                yield "retry: 3000\n\n"
                for ev in backlog:
                    yield _sse(ev)
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        ev = await asyncio.to_thread(q.get, True, 15.0)
                    except queue.Empty:
                        yield ": keep-alive\n\n"
                        continue
                    yield _sse(ev)
            finally:
                app.bus.close_queue(q)

        return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------------ verify

    verdicts: OrderedDict[str, Verdict] = OrderedDict()
    source = source or PublicSource(offline=cfg.data.offline)

    @api.get("/api/verify/strategies")
    def verify_strategies(lang: str | None = None) -> JSONResponse:
        with using(lang):
            out = []
            for name, cls in available().items():
                if name == "formula":
                    continue
                inst = cls()
                schema = cls.param_schema().get("properties", {})
                out.append({
                    "name": name,
                    "title": t(f"strategy.{name}"),
                    "params": [
                        {"name": k, "value": val, "label": t(f"param.{name}.{k}")}
                        for k, val in inst.params.model_dump().items()
                        if isinstance(val, (int, float)) and not isinstance(val, bool) and k in schema
                    ],
                })
        return _json(out)

    @api.get("/api/verify/stocks")
    def verify_stocks(codes: str, lang: str | None = None) -> JSONResponse:
        rows: list[dict[str, Any]] = []
        for part in codes.replace(",", " ").replace("，", " ").split():
            try:
                sym = user_symbol(part)
            except ConfigError:
                rows.append({"text": part, "symbol": None, "name": None, "lot": None, "reason": "unknown"})
                continue
            if not sym.startswith("HK."):
                rows.append({"text": part, "symbol": None, "name": None, "lot": None, "reason": "hk_only"})
                continue
            rows.append({"text": sym, "symbol": sym, "name": None, "lot": None, "reason": None})
        symbols = [r["symbol"] for r in rows if r["symbol"]]
        with using(lang) as chosen:
            try:
                info = source.info(symbols) if symbols else {}
                listed = source.has_listing()
            except FutuAlgoError:
                info, listed = {}, False
            for r in rows:
                si = info.get(r["symbol"]) if r["symbol"] else None
                if si:
                    r["name"], r["lot"] = si.name(chosen), si.lot_size
                elif r["symbol"] and listed:
                    r["reason"] = "unlisted"
        return _json(rows)

    @api.post("/api/verify")
    def verify(body: VerifyBody) -> JSONResponse:
        broker = None
        if body.plan == "custom":
            base = HKBrokerFees()
            broker = HKBrokerFees(
                commission_rate=base.commission_rate if body.commission is None else body.commission / 100,
                commission_min=base.commission_min if body.min_commission is None else body.min_commission,
                platform_fee=base.platform_fee if body.platform_fee is None else body.platform_fee,
            )
        with using(body.lang):
            try:
                req = VerifyRequest(
                    strategy=body.strategy,
                    symbols=tuple(user_symbol(s) for s in body.symbols),
                    ticket=body.ticket,
                    start=body.start,
                    end=body.end,
                    plan="futu" if body.plan == "custom" else body.plan,
                    broker=broker,
                    slippage_ticks=body.slippage_ticks,
                    params=body.params,
                    hold=body.hold,
                    name=body.name or None,
                )
                verdict = VerifyEngine(source).run(req)
            except FormulaError as exc:
                return _json({"detail": str(exc), "field": "formula", "line": getattr(exc, "line", None)}, 422)
            except FutuAlgoError as exc:
                return _json({"detail": str(exc)}, 422)
            key = uuid.uuid4().hex[:12]
            verdicts[key] = verdict
            while len(verdicts) > 24:
                verdicts.popitem(last=False)
            return _json({"id": key, "verdict": verdict.to_dict(), "view": present(verdict)})

    @api.get("/api/verify/{key}/card.png")
    def verify_card(key: str, symbol: str | None = None, theme: str = "paper", lang: str | None = None) -> Response:
        verdict = verdicts.get(key)
        if verdict is None:
            raise HTTPException(404, "This result has expired; verify again.")
        rows = [r for r in verdict.symbols if symbol in (None, r.symbol)]
        if not rows or theme not in THEMES:
            raise HTTPException(404, "No such stock or theme in this result")
        one = replace(verdict, symbols=rows[:1])
        with using(lang):
            image = png(one, theme)
            name = card_name(one)
        return Response(image, media_type="image/png", headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        })

    # --------------------------------------------------------------------- run

    @api.get("/api/run")
    def run_view(lang: str | None = None) -> JSONResponse:
        engine = app.engine
        env = engine.env if engine else cfg.trading.env
        fills = app.state.fills_with_reference(env)
        prices: dict[str, float] = {}
        for row in reversed(app.state.signals(limit=2000)):
            if row.get("close"):
                prices[row["symbol"]] = float(row["close"])
        if engine:
            prices.update({s: p.last_price for s, p in engine.positions.items() if p.last_price})
        symbols = sorted({f["symbol"] for f in fills} | set(cfg.trading.symbols))
        instruments = app.instruments(symbols) if symbols else {}
        statement = build_statement(fills, build_cost_model(cfg.costs), lambda s: instruments[s], prices)
        names: dict[str, str] = {}
        with using(lang) as chosen:
            try:
                info = source.info(symbols) if symbols else {}
                names = {s: i.name(chosen) for s, i in info.items()}
            except FutuAlgoError:
                pass
            strategy = cfg.trading.strategy
            title = t(f"strategy.{strategy.name}")
            formula = None
            if strategy.name == "formula":
                title = str(strategy.params.get("title") or title)
                formula = str(strategy.params.get("source", "")).strip() or None
            labels = chart_labels()
            if not statement.trades:
                judgment = None
            elif not statement.round_trips:
                judgment = t("run.open_only")
            else:
                judgment = judge(statement.gross, statement.net, statement.hold)
            halt = None
            if engine and engine.halted:
                reason = engine.halt_reason or ""
                halt = (t("run.halt.loss") if reason.startswith("daily loss")
                        else t("run.halt.console") if reason == "paused from the console" else reason)
        working = [o for o in app.state.orders(limit=50, open_only=True) if o.get("env") in (None, env)]
        return _json({
            "labels": labels,
            "judgment": judgment,
            "configured": cfg.source_path is not None or bool(cfg.trading.symbols),
            "env": env,
            "demo": app.demo,
            "mode": cfg.trading.mode,
            "timeframe": cfg.trading.timeframe,
            "strategy": {"name": strategy.name, "title": title, "formula": formula},
            "symbols": cfg.trading.symbols,
            "names": names,
            "engine": engine.status() if engine else None,
            "halt": halt,
            "working": working,
            "statement": statement.to_dict(),
        })

    # ------------------------------------------------------------------- static

    api.mount("/static", StaticFiles(directory=STATIC), name="static")

    @api.get("/", include_in_schema=False)
    def index(request: Request) -> Response:
        response = FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})
        supplied = request.query_params.get("token")
        if token and supplied and hmac.compare_digest(supplied.encode(), token.encode()):
            response.set_cookie("futu_algo_token", supplied, httponly=True, samesite="strict")
        return response

    return api


def _sse(ev: Event) -> str:
    return f"id: {ev.id}\nevent: {ev.kind}\ndata: {json.dumps(_clean(ev.to_dict()), default=str)}\n\n"
