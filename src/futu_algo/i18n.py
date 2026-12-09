"""User-facing strings in English, simplified and traditional Chinese.

The language follows ``FUTU_ALGO_LANG``, then the system locale; ``--lang`` on the command line
overrides both. Each message keeps its three versions together so they stay in step.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

Lang = Literal["en", "zh-Hans", "zh-Hant"]
LANGS: tuple[Lang, ...] = ("en", "zh-Hans", "zh-Hant")

_current: Lang | None = None
# A web request's language, so concurrent requests in different languages don't share one global.
_scoped: ContextVar[Lang | None] = ContextVar("futu_algo_lang", default=None)


def parse_lang(value: str | None) -> Lang | None:
    if not value:
        return None
    v = value.strip().lower().replace("_", "-")
    if v in ("en", "english") or v.startswith("en-"):
        return "en"
    if v in ("zh-hant", "zh-tw", "zh-hk", "zh-mo", "hant", "tc") or v.startswith(("zh-hant", "zh-tw", "zh-hk")):
        return "zh-Hant"
    if v in ("zh", "zh-hans", "zh-cn", "zh-sg", "hans", "sc", "cn") or v.startswith("zh"):
        return "zh-Hans"
    return None


def detect() -> Lang:
    for var in ("FUTU_ALGO_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        lang = parse_lang(os.environ.get(var, "").split(".")[0])
        if lang:
            return lang
    return "en"


def current() -> Lang:
    global _current
    scoped = _scoped.get()
    if scoped is not None:
        return scoped
    if _current is None:
        _current = detect()
    return _current


def set_lang(lang: Lang | str | None) -> Lang:
    global _current
    _current = parse_lang(lang) if isinstance(lang, str) else lang
    if _current is None:
        _current = detect()
    return _current


@contextmanager
def using(lang: str | None) -> Iterator[Lang]:
    chosen = parse_lang(lang) or current()
    token = _scoped.set(chosen)
    try:
        yield chosen
    finally:
        _scoped.reset(token)


def is_zh(lang: Lang | None = None) -> bool:
    return (lang or current()) != "en"


def t(key: str, lang: Lang | None = None, **kw: object) -> str:
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry[LANGS.index(lang or current())]
    return text.format(**kw) if kw else text


# key: (en, zh-Hans, zh-Hant)
MESSAGES: dict[str, tuple[str, str, str]] = {
    # ------------------------------------------------------------------ formula
    "formula.empty": ("The formula is empty.", "公式是空的。", "公式是空的。"),
    "formula.bad_char": (
        "Line {line}: unexpected character {char!r}.",
        "第 {line} 行有无法识别的字符 {char!r}。",
        "第 {line} 行有無法識別的字元 {char!r}。",
    ),
    "formula.expected": (
        "Line {line}: expected {want!r} but found {got!r}.",
        "第 {line} 行应为 {want!r}，实际是 {got!r}。",
        "第 {line} 行應為 {want!r}，實際是 {got!r}。",
    ),
    "formula.missing_value": (
        "Line {line}: a value or function is missing at {got!r}.",
        "第 {line} 行在 {got!r} 处缺少数值或函数。",
        "第 {line} 行在 {got!r} 處缺少數值或函數。",
    ),
    "formula.end": ("the end of the formula", "公式结尾", "公式結尾"),
    "formula.unknown_name": (
        "Line {line}: {name} is not defined. Add a line such as {name}:=20; or pass --param {name}=20.",
        "第 {line} 行的 {name} 没有定义。在公式里加一行 {name}:=20; 或者用 --param {name}=20。",
        "第 {line} 行的 {name} 沒有定義。在公式裡加一行 {name}:=20; 或者用 --param {name}=20。",
    ),
    "formula.unknown_function": (
        "Line {line}: function {name} is not supported. Supported: {supported}.",
        "第 {line} 行的函数 {name} 不支持。支持的函数：{supported}。",
        "第 {line} 行的函數 {name} 不支援。支援的函數：{supported}。",
    ),
    "formula.future_function": (
        "Line {line}: {name} looks at future bars, so a backtest with it is not real. Remove it.",
        "第 {line} 行的 {name} 会用到未来的 K 线，带着它的回测不真实，请删掉。",
        "第 {line} 行的 {name} 會用到未來的 K 線，帶著它的回測不真實，請刪掉。",
    ),
    "formula.unavailable_data": (
        "Line {line}: {name} needs data this source does not have (only open, high, low, close, volume and amount).",
        "第 {line} 行的 {name} 需要的数据这里没有（只有开高低收、成交量和成交额）。",
        "第 {line} 行的 {name} 需要的數據這裡沒有（只有開高低收、成交量和成交額）。",
    ),
    "formula.arity": (
        "Line {line}: {name} takes {want} arguments, got {got}.",
        "第 {line} 行的 {name} 需要 {want} 个参数，给了 {got} 个。",
        "第 {line} 行的 {name} 需要 {want} 個參數，給了 {got} 個。",
    ),
    "formula.no_signal": (
        "The formula has no trading lines. Add BUY: and SELL: lines (or ENTERLONG/EXITLONG), "
        "or one XG: line that is true while the stock should be held.",
        "公式里没有交易条件。加上 BUY: 和 SELL: 两行（或 ENTERLONG/EXITLONG），"
        "或者一行 XG:，为真时持有。",
        "公式裡沒有交易條件。加上 BUY: 和 SELL: 兩行（或 ENTERLONG/EXITLONG），"
        "或者一行 XG:，為真時持有。",
    ),
    "formula.no_exit": (
        "The formula has a BUY line but no SELL line. Add SELL: ... or pass --hold N to sell after N bars.",
        "公式有买入条件但没有卖出条件。加一行 SELL: ...，或者用 --hold N 在 N 根 K 线后卖出。",
        "公式有買入條件但沒有賣出條件。加一行 SELL: ...，或者用 --hold N 在 N 根 K 線後賣出。",
    ),
    "formula.mixed_signals": (
        "Use either BUY/SELL lines or one XG line, not both.",
        "BUY/SELL 和 XG 只能二选一。",
        "BUY/SELL 和 XG 只能二選一。",
    ),
    "formula.window": (
        "Line {line}: the period of {name} must be a whole number of bars, got {value}.",
        "第 {line} 行 {name} 的周期必须是整数根 K 线，实际是 {value}。",
        "第 {line} 行 {name} 的週期必須是整數根 K 線，實際是 {value}。",
    ),
    "formula.text_value": (
        "Line {line}: text can only be used inside drawing functions.",
        "第 {line} 行：文字只能用在画图函数里。",
        "第 {line} 行：文字只能用在畫圖函數裡。",
    ),
    # ------------------------------------------------------------------ strategies
    "strategy.macd": ("MACD cross", "MACD 金叉死叉", "MACD 金叉死叉"),
    "strategy.ma_cross": ("Moving-average cross", "均线交叉", "均線交叉"),
    "strategy.kdj": ("KDJ oversold/overbought", "KDJ 超买超卖", "KDJ 超買超賣"),
    "strategy.rsi": ("RSI threshold", "RSI 阈值", "RSI 閾值"),
    "strategy.ema_ribbon": ("EMA ribbon", "EMA 均线带", "EMA 均線帶"),
    "strategy.boll": ("Bollinger bands", "布林带", "布林帶"),
    "strategy.donchian": ("Donchian breakout", "唐奇安通道突破", "唐奇安通道突破"),
    "strategy.formula": ("Formula", "自定义公式", "自定義公式"),
    "param.boll.period": ("Period", "周期", "週期"),
    "param.boll.width": ("Band width (σ)", "带宽（标准差倍数）", "帶寬（標準差倍數）"),
    "param.donchian.entry": ("Breakout lookback", "突破回看", "突破回看"),
    "param.donchian.exit": ("Exit lookback", "离场回看", "離場回看"),
    "param.ema_ribbon.fast": ("Fast EMA", "快线", "快線"),
    "param.ema_ribbon.slow": ("Slow EMA", "慢线", "慢線"),
    "param.ema_ribbon.support": ("Support EMA", "支撑线", "支撐線"),
    "param.kdj.n": ("RSV period", "RSV 周期", "RSV 週期"),
    "param.kdj.m1": ("K smoothing", "K 平滑", "K 平滑"),
    "param.kdj.m2": ("D smoothing", "D 平滑", "D 平滑"),
    "param.kdj.over_buy": ("Overbought", "超买线", "超買線"),
    "param.kdj.over_sell": ("Oversold", "超卖线", "超賣線"),
    "param.ma_cross.short_window": ("Short MA", "短均线", "短均線"),
    "param.ma_cross.long_window": ("Long MA", "长均线", "長均線"),
    "param.macd.fast_period": ("Fast", "快线周期", "快線週期"),
    "param.macd.slow_period": ("Slow", "慢线周期", "慢線週期"),
    "param.macd.signal_period": ("Signal", "信号线周期", "信號線週期"),
    "param.rsi.period": ("Period", "周期", "週期"),
    "param.rsi.lower": ("Lower line", "下限", "下限"),
    "param.rsi.upper": ("Upper line", "上限", "上限"),
    # ------------------------------------------------------------------ verify
    "verify.no_data": (
        "No daily prices for {symbols} in this period. Check the code and the dates, or try again later.",
        "{symbols} 在这段期间没有日线。检查代码和期间，或稍后再试。",
        "{symbols} 在這段期間沒有日線。檢查代碼和期間，或稍後再試。",
    ),
    "verify.lot_unknown": (
        "{symbol}: board lot unknown (quote source unreachable); sized in single shares.",
        "{symbol}：没拿到每手股数（行情源连不上），按 1 股一手计算。",
        "{symbol}：沒拿到每手股數（行情源連不上），按 1 股一手計算。",
    ),
    "verify.ticket": ("ticket {ticket}", "本金 {ticket}", "本金 {ticket}"),
    "verify.ticket_money": ("HK${amount} ticket", "本金 {amount}港元", "本金 {amount}港元"),
    "verify.n_stocks": ("{n} stocks", "{n} 只股票", "{n} 隻股票"),
    "verify.plan.short.futu": ("Futu fixed plan", "富途固定套餐", "富途固定套餐"),
    "verify.plan.short.statutory": ("statutory costs only", "只算法定费用", "只算法定費用"),
    "verify.plan.short.custom": ("custom broker fees", "自定券商收费", "自訂券商收費"),
    "verify.plan.futu": (
        "Futu HK fixed plan: 0.03% (min HK$3) + HK$15 platform fee per order",
        "富途港股固定套餐：佣金 0.03%（最低 3 港元）+ 平台费每笔 15 港元",
        "富途港股固定套餐：佣金 0.03%（最低 3 港元）+ 平台費每筆 15 港元",
    ),
    "verify.plan.statutory": (
        "statutory costs only, no broker fees",
        "只算法定费用，不含券商收费",
        "只算法定費用，不含券商收費",
    ),
    "verify.plan.custom": (
        "broker: {rate} (min {min}) + {platform} per order",
        "券商：佣金 {rate}（最低 {min}）+ 每笔 {platform}",
        "券商：佣金 {rate}（最低 {min}）+ 每筆 {platform}",
    ),
    "verify.slip": ("slippage {ticks} tick each side", "滑点每边 {ticks} 个价位", "滑點每邊 {ticks} 個價位"),
    "verify.hold_bars": ("sells after {n} bars", "持有 {n} 根 K 线后卖出", "持有 {n} 根 K 線後賣出"),
    "verify.gross": ("Before costs", "不扣成本", "不扣成本"),
    "verify.net": ("After costs", "扣完成本", "扣完成本"),
    "verify.hold": ("Just holding", "拿着不动", "拿著不動"),
    "verify.c.stamp": ("Stamp duty", "印花税", "印花稅"),
    "verify.c.other": ("Exchange fees", "交易所收费", "交易所收費"),
    "verify.c.broker": ("Broker fees", "券商收费", "券商收費"),
    "verify.c.slippage": ("Slippage", "滑点", "滑點"),
    "verify.j.gross_loss": (
        "It loses money even before costs.",
        "不扣成本也是亏的。",
        "不扣成本也是虧的。",
    ),
    "verify.j.gross_loss_less": (
        "It loses money even before costs, but less than just holding.",
        "不扣成本也是亏的，但比拿着不动亏得少。",
        "不扣成本也是虧的，但比拿著不動虧得少。",
    ),
    "verify.j.cost_loss_less": (
        "Costs turned a winner into a loser, though it still lost less than holding.",
        "成本把赚钱的策略变成了亏钱，但仍比拿着不动亏得少。",
        "成本把賺錢的策略變成了虧錢，但仍比拿著不動虧得少。",
    ),
    "verify.j.cost_loss": (
        "Costs turned a winner into a loser.",
        "成本把赚钱的策略变成了亏钱。",
        "成本把賺錢的策略變成了虧錢。",
    ),
    "verify.j.under_hold": (
        "Costs took {share} of the gain, and just holding did better.",
        "成本吃掉了毛利的 {share}，扣完不如拿着不动。",
        "成本吃掉了毛利的 {share}，扣完不如拿著不動。",
    ),
    "verify.j.under_hold_small": (
        "It still makes money after costs, but just holding did better.",
        "扣完成本还在赚，但不如拿着不动。",
        "扣完成本還在賺，但不如拿著不動。",
    ),
    "verify.j.beat_hold": (
        "It beats just holding, even after costs.",
        "扣完成本，仍然跑赢拿着不动。",
        "扣完成本，仍然跑贏拿著不動。",
    ),
    "verify.j.fragile": (
        "It beats holding after costs, but only on its best {k} trades.",
        "扣完成本跑赢拿着不动，但全靠最赚的 {k} 个来回。",
        "扣完成本跑贏拿著不動，但全靠最賺的 {k} 個來回。",
    ),
    "verify.j.no_trades": (
        "It never traded: no signal could buy a board lot with this ticket.",
        "一笔都没成交：这个本金下，没有一个信号买得起一手。",
        "一筆都沒成交：這個本金下，沒有一個信號買得起一手。",
    ),
    "verify.j.multi": (
        "{pos} of {n} make money after costs; {beat} beat just holding.",
        "{n} 只里扣完还赚钱的 {pos} 只，跑赢拿着不动的 {beat} 只。",
        "{n} 隻裡扣完還賺錢的 {pos} 隻，跑贏拿著不動的 {beat} 隻。",
    ),
    "verify.e.trips": ("{n} round trips", "{n} 个来回", "{n} 個來回"),
    "verify.e.trips_v": (
        "caught {edge} each on average; breaking even takes {cost}",
        "平均每个毛赚 {edge}，回本要 {cost}",
        "平均每個毛賺 {edge}，回本要 {cost}",
    ),
    "verify.e.without": ("Without the best {k}", "去掉最赚的 {k} 个", "去掉最賺的 {k} 個"),
    "run.open_only": (
        "Nothing sold yet: this is the cost of buying plus how the holdings have moved.",
        "还没有卖出过：这里是买入的成本，加上持仓的涨跌。",
        "還沒有賣出過：這裡是買入的成本，加上持倉的漲跌。",
    ),
    "run.halt.loss": (
        "the day's loss reached its limit; entries resume next session",
        "当日亏损到了上限，下个交易日自动恢复",
        "當日虧損到了上限，下個交易日自動恢復",
    ),
    "run.halt.console": ("paused from the console", "在控制台暂停", "在控制台暫停"),
    "verify.basis": (
        "Per round trip, on average: {gross} before costs, {cost} in costs.",
        "平均每个来回：不扣成本 {gross}，成本 {cost}。",
        "平均每個來回：不扣成本 {gross}，成本 {cost}。",
    ),
    "verify.t.curves": ("Deepest fall {s}; just holding {h}", "最大回撤 {s}，拿着不动 {h}", "最大回撤 {s}，拿著不動 {h}"),
    "verify.t.years": (
        "Ahead of just holding in {a} of {b} years",
        "{b} 年里有 {a} 年跑赢拿着不动",
        "{b} 年裡有 {a} 年跑贏拿著不動",
    ),
    "verify.e.years": ("Ahead of holding", "跑赢拿着不动", "跑贏拿著不動"),
    "verify.e.years_v": ("{a} of {b} years", "{b} 年里有 {a} 年", "{b} 年裡有 {a} 年"),
    "verify.e.drawdown": ("Deepest fall", "最大回撤", "最大回撤"),
    "verify.e.drawdown_v": ("{s}; holding {h}", "{s}，拿着不动 {h}", "{s}，拿著不動 {h}"),
    "verify.e.lookahead_bad": ("It uses future data: {detail}", "用到了未来数据：{detail}", "用到了未來數據：{detail}"),
    "verify.e.variants": (
        "{n} parameter sets have been tried on these stocks; the best of many is partly luck.",
        "这些股票上已经试过 {n} 组参数，挑出来最好的那组会偏乐观。",
        "這些股票上已經試過 {n} 組參數，挑出來最好的那組會偏樂觀。",
    ),
    "verify.e.capacity": (
        "The ticket is {share} of a day's turnover, enough to move the price; slippage is understated.",
        "本金占日成交额 {share}，大到会推动价格，滑点被低估了。",
        "本金佔日成交額 {share}，大到會推動價格，滑點被低估了。",
    ),
    "verify.k.median": ("Median", "中位数", "中位數"),
    "verify.d.years": ("Year by year", "逐年", "逐年"),
    "verify.y.strategy": ("Strategy", "策略", "策略"),
    "verify.y.partial": ("part year", "不满一年", "不滿一年"),
    "verify.d.tickets": ("Other tickets", "换个本金", "換個本金"),
    "verify.tk.short": (
        "* some signals could not afford one board lot",
        "* 有信号买不起一手",
        "* 有信號買不起一手",
    ),
    "verify.tk.none": ("can't buy", "买不起", "買不起"),
    "verify.d.plan": ("Broker", "券商收费", "券商收費"),
    "verify.d.stamp": ("Stamp duty", "印花税", "印花稅"),
    "verify.d.stamp_v": (
        "0.1% each side, rounded up to the dollar; ETFs exempt",
        "买卖各 0.1%，不足 1 港元按 1 港元，ETF 免收",
        "買賣各 0.1%，不足 1 港元按 1 港元，ETF 免收",
    ),
    "verify.d.lot": ("Board lot", "每手", "每手"),
    "verify.d.lot_v": ("{n} shares, about {value} now", "{n} 股，现价约 {value}", "{n} 股，現價約 {value}"),
    "verify.d.exposure": ("Time in the market", "持仓时间", "持倉時間"),
    "verify.d.capacity": ("Ticket vs daily turnover", "本金占日成交额", "本金佔日成交額"),
    "verify.d.market": ("Tracker Fund 2800, same days", "同期盈富基金 2800", "同期盈富基金 2800"),
    "verify.d.lookahead": ("Future data", "未来数据", "未來數據"),
    "verify.d.lookahead_ok": (
        "none: cutting off later bars changes no earlier signal",
        "没有用到：截掉后面的 K 线，前面的信号不变",
        "沒有用到：截掉後面的 K 線，前面的信號不變",
    ),
    "verify.d.variants": ("Parameter sets tried here", "这些股票上试过的参数", "這些股票上試過的參數"),
    "verify.d.variants_v": ("{n}", "{n} 组", "{n} 組"),
    "verify.foot": ("Data: {source}.", "数据：{source}。", "數據：{source}。"),
    "verify.fills": (
        "Signals at the close fill at the next open; all sold on the last day.",
        "收盘出信号，次日开盘成交，最后一天全部卖出。",
        "收盤出信號，翌日開盤成交，最後一天全部賣出。",
    ),
    "verify.src.eastmoney": (
        "East Money, with dividends, splits and in-specie distributions",
        "东方财富，含分红、拆股和实物分派",
        "東方財富，含分紅、拆股和實物分派",
    ),
    "verify.src.yahoo": (
        "Yahoo Finance, with dividends and splits",
        "Yahoo Finance，含分红和拆股",
        "Yahoo Finance，含分紅和拆股",
    ),
    "share.saved": ("Share image: {path}", "分享图：{path}", "分享圖：{path}"),
    "share.one_stock": (
        "a share image shows one stock; run --card with a single symbol",
        "分享图只放一只股票，--card 请只给一个代码",
        "分享圖只放一隻股票，--card 請只給一個代碼",
    ),
    "share.h.eaten": (
        "of the gain went to costs; just holding did better.",
        "的毛利被成本吃掉，扣完不如拿着不动。",
        "的毛利被成本吃掉，扣完不如拿著不動。",
    ),
    "share.h.under_hold": (
        "after costs, still a gain, but just holding did better.",
        "扣完成本还在赚，但不如拿着不动。",
        "扣完成本還在賺，但不如拿著不動。",
    ),
    "share.h.cost_loss": (
        "after costs. Before them it made {gross}.",
        "扣完成本由赚变亏，不扣成本本来赚 {gross}。",
        "扣完成本由賺變虧，不扣成本本來賺 {gross}。",
    ),
    "share.h.cost_loss_less": (
        "after costs, from {gross} before them; still less than holding lost.",
        "扣完成本由赚变亏，但仍比拿着不动亏得少。",
        "扣完成本由賺變虧，但仍比拿著不動虧得少。",
    ),
    "share.h.gross_loss": (
        "after costs. It was losing before costs too.",
        "扣完成本。不扣成本时就已经在亏。",
        "扣完成本。不扣成本時就已經在虧。",
    ),
    "share.h.gross_loss_less": (
        "after costs. A loss, but a smaller one than just holding.",
        "扣完成本。亏了，但比拿着不动亏得少。",
        "扣完成本。虧了，但比拿著不動虧得少。",
    ),
    "share.h.beat_hold": (
        "after costs, ahead of just holding.",
        "扣完成本，仍然跑赢拿着不动。",
        "扣完成本，仍然跑贏拿著不動。",
    ),
    "share.h.fragile": (
        "after costs, ahead of holding, but only on its best {k} trades.",
        "扣完成本跑赢拿着不动，但全靠最赚的 {k} 个来回。",
        "扣完成本跑贏拿著不動，但全靠最賺的 {k} 個來回。",
    ),
    "share.h.no_trades": (
        "trades: no signal could buy a board lot with this ticket.",
        "笔成交：这个本金下没有信号买得起一手。",
        "筆成交：這個本金下沒有信號買得起一手。",
    ),
    "share.kind": ("Strategy statement", "策略账单", "策略結單"),
    "share.trips": ("{n} round trips", "{n} 个来回", "{n} 個來回"),
    "share.plan.futu": ("Futu fees", "富途收费", "富途收費"),
    "share.plan.statutory": ("statutory costs only", "只算法定费用", "只算法定費用"),
    "share.plan.custom": ("custom broker fees", "自定券商收费", "自訂券商收費"),
    "share.gross": ("Before costs", "不扣成本", "不扣成本"),
    "share.c.stamp": ("Stamp duty", "印花税", "印花稅"),
    "share.c.exchange": ("Exchange", "交易所", "交易所"),
    "share.c.broker": ("Broker", "券商", "券商"),
    "share.c.slippage": ("Slippage", "滑点", "滑點"),
    "share.net": ("After costs", "扣完成本", "扣完成本"),
    "share.hold": ("Just holding", "拿着不动", "拿著不動"),
    "share.basis": (
        "Fills at the next open · slippage {ticks} tick each side",
        "次日开盘成交 · 滑点每边 {ticks} 个价位",
        "翌日開盤成交 · 滑點每邊 {ticks} 個價位",
    ),
    "universe.hsi": (
        "Hang Seng Index members, as they were at the time",
        "恒生指数成分股，按当时的名单",
        "恒生指數成份股，按當時的名單",
    ),
    "universe.hsi.short": ("HSI members at the time", "当时的恒指成分股", "當時的恒指成份股"),
    "universe.per_year": ("a year", "年化", "年化"),
    "universe.range": (
        "index membership is known from {start} to {end}; pick a period inside it.",
        "指数名单只知道 {start} 到 {end}，请在这段期间里选。",
        "指數名單只知道 {start} 到 {end}，請在這段期間裡選。",
    ),
    "universe.missing": (
        "{n} members have no daily bars from the public sources ({share} of the stock-years); they are left out.",
        "{n} 只成分股在公开数据里没有日线（占股票年 {share}），没有算进去。",
        "{n} 隻成份股在公開數據裡沒有日線（佔股票年 {share}），沒有算進去。",
    ),
    "universe.scope": (
        "{stocks} stocks, {years} stock-years; {trips} round trips a year each.",
        "{stocks} 只股票、{years} 个股票年，每只平均每年 {trips} 个来回。",
        "{stocks} 隻股票、{years} 個股票年，每隻平均每年 {trips} 個來回。",
    ),
    "universe.beat": (
        "Ahead of just holding after costs: {beat} of {n} stocks.",
        "扣完成本跑赢拿着不动的：{n} 只里有 {beat} 只。",
        "扣完成本跑贏拿著不動的：{n} 隻裡有 {beat} 隻。",
    ),
    "universe.rule": (
        "Each stock can be bought from the day it joined the index and is sold the day before it left.",
        "每只股票从进入指数那天起才能买，被剔除前一天全部卖出。",
        "每隻股票從進入指數那天起才能買，被剔除前一天全部賣出。",
    ),
    "universe.no_symbols": (
        "give stock codes or --universe hsi",
        "请给股票代码，或者用 --universe hsi",
        "請給股票代碼，或者用 --universe hsi",
    ),
    "universe.with_symbols": (
        "give stock codes or --universe, not both",
        "股票代码和 --universe 只能用一个",
        "股票代碼和 --universe 只能用一個",
    ),
    "verify.d.market_year": ("Tracker Fund 2800, a year", "同期盈富基金 2800，年化", "同期盈富基金 2800，年化"),
    "verify.error": ("error: ", "出错：", "出錯："),
    "verify.hk_only": (
        "verify covers Hong Kong stocks for now; not {symbols}.",
        "verify 目前只支持港股，{symbols} 不行。",
        "verify 目前只支援港股，{symbols} 不行。",
    ),
    "verify.hints": (
        "--card share image · --detail year by year · --json every number",
        "--card 分享图　--detail 逐年明细　--json 全部数据",
        "--card 分享圖　--detail 逐年明細　--json 全部數據",
    ),
}
