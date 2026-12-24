"""Asking a model with its owner's key, at any provider that speaks OpenAI's ``POST /chat/completions``."""

from __future__ import annotations

import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from futu_algo.i18n import t
from futu_algo.race.player import RaceError, _object, clean

TIMEOUT = 900.0
# Seconds to wait before the second and the third try, unless the provider names a time.
WAITS = (10.0, 30.0)
LONGEST_WAIT = 120.0
MOST_BYTES = 8_000_000


@dataclass(frozen=True)
class Provider:
    name: str
    # The environment variable with the key.
    env: str
    # Of one company: a key of its Chinese site is unknown to the other one, and the other way round.
    bases: tuple[str, ...]
    model: str
    # Asked instead of ``model`` when the owner names none: the first of them that is free to answer.
    models: tuple[str, ...] = ()
    headers: Mapping[str, str] = field(default_factory=dict)


# A folder is played by the first of these that has a key.
PROVIDERS = {p.name: p for p in (
    Provider("openrouter", "OPENROUTER_API_KEY", ("https://openrouter.ai/api/v1",), "",
             ("z-ai/glm-5.3:free", "google/gemma-4-31b-it:free", "openrouter/free"),
             {"HTTP-Referer": "https://billpwchan.github.io/futu_algo/race/", "X-Title": "Do Nothing race"}),
    Provider("deepseek", "DEEPSEEK_API_KEY", ("https://api.deepseek.com",), "deepseek-v4-pro"),
    Provider("gemini", "GEMINI_API_KEY", ("https://generativelanguage.googleapis.com/v1beta/openai",), "gemini-helium"),
    Provider("openai", "OPENAI_API_KEY", ("https://api.openai.com/v1",), "gpt-6.2-sol"),
    Provider("anthropic", "ANTHROPIC_API_KEY", ("https://api.anthropic.com/v1",), "claude-sonnet-5-6"),
    Provider("qwen", "DASHSCOPE_API_KEY", ("https://dashscope.aliyuncs.com/compatible-mode/v1",
                                           "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"), "qwen4-max"),
    Provider("zhipu", "ZHIPU_API_KEY", ("https://open.bigmodel.cn/api/paas/v4",), "glm-5.4"),
    Provider("zai", "ZAI_API_KEY", ("https://api.z.ai/api/paas/v4",), "glm-5.4"),
    Provider("kimi", "MOONSHOT_API_KEY", ("https://api.moonshot.cn/v1", "https://api.moonshot.ai/v1"), "kimi-k3.1-pro"),
    Provider("grok", "XAI_API_KEY", ("https://api.x.ai/v1",), "grok-4.7"),
    Provider("minimax", "MINIMAX_API_KEY", ("https://api.minimax.cn/v1", "https://api.minimax.io/v1"), "MiniMax-M4"),
    Provider("siliconflow", "SILICONFLOW_API_KEY", ("https://api.siliconflow.cn/v1", "https://api.siliconflow.com/v1"), "zai-org/GLM-5.3"),
    # Any other one: its address is in BASE_URL and its model in MODEL.
    Provider("custom", "API_KEY", (), ""),
)}


def ask_model(p: Provider, model: str, question: str, env: Mapping[str, str], *, sleep: Callable[[float], None] = time.sleep) -> tuple[str, str]:
    """The answer, and the model that gave it as the provider names it."""
    key = env.get(p.env, "").strip()
    if not key:
        raise RaceError(t("race.no_key", env=p.env, name=p.name))
    if not re.fullmatch(r"[!-~]+", key):
        raise RaceError(t("race.odd_key", env=p.env))
    if p.name == "custom":
        p = replace(p, bases=(_base(env.get("BASE_URL", "").strip()),), model=env.get("MODEL", "").strip())
        if not (model or p.model):
            raise RaceError(t("race.no_model"))
    which = {"model": model or p.model} if model or not p.models else {"models": list(p.models)}
    body = json.dumps({**which, "messages": [{"role": "user", "content": question}]}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "futu-algo", **p.headers, "Authorization": f"Bearer {key}"}
    for base in p.bases:
        got = _ask(p.name, f"{base}/chat/completions", headers, body, key, sleep)
        if got:
            return got[0], got[1] or str(which.get("model", p.name))
    raise RaceError(t("race.bad_key", env=p.env, name=p.name))


def _base(url: str) -> str:
    found = re.fullmatch(r"(https?)://([\w.-]+|\[::1\])(:\d+)?(/[!-~]*)?", url, re.ASCII)
    if not found or (found[1] == "http" and found[2] not in ("localhost", "127.0.0.1", "[::1]")):
        raise RaceError(t("race.no_base"))
    return url.rstrip("/").removesuffix("/chat/completions")


def _ask(name: str, url: str, headers: Mapping[str, str], body: bytes, key: str, sleep: Callable[[float], None]) -> tuple[str, str] | None:
    """Up to three tries. None when the key is not known there."""
    for wait in (*WAITS, None):
        after = ""
        try:
            status, after, blob = _post(url, headers, body)
        except TimeoutError:
            raise RaceError(t("race.slow", name=name, n=round(TIMEOUT / 60))) from None
        except (OSError, http.client.HTTPException) as exc:
            status, blob = 0, str(exc).encode()
        d = _json(blob)
        status = _meant(status, d)
        if status == 401:
            return None
        if status == 200 and _text(d):
            try:
                _object(_text(d))
                return _text(d), clean(d.get("model") or "", 80)
            except RaceError:
                said = t("race.no_orders")
        else:
            # The key goes before the text is cut short: half of one would no longer be found.
            said = clean(f"{status or ''} {_complaint(d, blob)}".replace(key, "***"), 300)
        if wait is None or (status not in (0, 200, 429) and status < 500):
            break
        sleep(min(float(after), LONGEST_WAIT) if re.fullmatch(r"\d+(\.\d+)?", after) else wait)
    raise RaceError(f"{name}: {said}")


def _meant(status: int, d: Mapping[str, Any]) -> int:
    """Some say 200 and put the failure in the body: OpenRouter as an error with a code, MiniMax with numbers of its own."""
    error, own = d.get("error"), d.get("base_resp")
    if status == 200 and isinstance(error, dict) and isinstance(error.get("code"), int) and error["code"] >= 400:
        return int(error["code"])
    if status == 200 and isinstance(own, dict) and own.get("status_code") in (1004, 2049):
        return 401
    return status


def _json(blob: bytes) -> dict[str, Any]:
    try:
        d = json.loads(blob)
    except ValueError:
        return {}
    # Gemini wraps an error in a list.
    d = d[0] if isinstance(d, list) and d else d
    return d if isinstance(d, dict) else {}


def _text(d: Mapping[str, Any]) -> str:
    try:
        said = d["choices"][0]["message"]["content"]
    except (LookupError, TypeError):
        return ""
    if isinstance(said, list):
        return "".join(str(x.get("text") or "") for x in said if isinstance(x, dict))
    return str(said or "")


def _complaint(d: Mapping[str, Any], blob: bytes) -> str:
    e, own = d.get("error"), d.get("base_resp")
    if isinstance(own, dict) and own.get("status_code"):
        return str(own.get("status_msg"))
    if d.get("choices"):
        return t("race.no_orders")
    if not isinstance(e, dict):
        return str(e or d.get("message") or blob[:2000].decode("utf-8", "replace"))
    # OpenRouter only says that a provider returned an error, and has its words beside that.
    more = e["metadata"].get("raw") if isinstance(e.get("metadata"), dict) else None
    return " ".join(str(x) for x in (e.get("message"), more) if x)


# --------------------------------------------------------------------------- the connection


class _Alive(http.client.HTTPSConnection):
    """A model may think for minutes without sending a byte, and networks (GitHub's runners' among them) forget a connection
    that is silent for four."""

    def connect(self) -> None:
        super().connect()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for option in ("TCP_KEEPIDLE", "TCP_KEEPALIVE", "TCP_KEEPINTVL"):
            if hasattr(socket, option):
                self.sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), 60)


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Alive, req)


class _Stay(urllib.request.HTTPRedirectHandler):
    """A key goes to the address it was meant for and to no other."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _post(url: str, headers: Mapping[str, str], body: bytes) -> tuple[int, str, bytes]:
    """The status, the time to wait if one is named, and the body."""
    req = urllib.request.Request(url, data=body, headers=dict(headers))
    try:
        with urllib.request.build_opener(_Https, _Stay).open(req, timeout=TIMEOUT) as r:
            return r.status, "", r.read(MOST_BYTES)
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.headers.get("Retry-After") or "", exc.read(MOST_BYTES)
