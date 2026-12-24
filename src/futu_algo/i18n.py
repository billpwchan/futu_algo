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
    # ------------------------------------------------------------------ review
    "review.src.futu-annual": ("Futu annual statement", "富途年度账单", "富途年度賬單"),
    "review.src.ibkr": ("IBKR activity statement", "盈透活动报表", "盈透活動報表"),
    "review.src.fills": ("List of fills", "成交记录", "成交紀錄"),
    "review.src.opend": ("Fills from Futu OpenD", "富途 OpenD 的成交", "富途 OpenD 的成交"),
    "review.n_trades": ("{n} trades", "{n} 笔成交", "{n} 筆成交"),
    "review.head.less": (
        "Your trades in {year} cost you {x} against doing nothing.",
        "{year} 年的交易，让你比什么都不动少了 {x}。",
        "{year} 年的交易，讓你比什麼都不動少了 {x}。",
    ),
    "review.head.more": (
        "Your trades in {year} left you {x} ahead of doing nothing.",
        "{year} 年的交易，让你比什么都不动多了 {x}。",
        "{year} 年的交易，讓你比什麼都不動多了 {x}。",
    ),
    "review.head.same": (
        "Your trades in {year} came out the same as doing nothing.",
        "{year} 年的交易，结果和什么都不动一样。",
        "{year} 年的交易，結果和什麼都不動一樣。",
    ),
    "review.head.so_far": ("Counted up to {end}.", "算到 {end} 为止。", "算到 {end} 為止。"),
    "review.right": (
        "{a} of {n} trades beat leaving things as they were.",
        "{n} 笔里有 {a} 笔比不动更好。",
        "{n} 筆裡有 {a} 筆比不動更好。",
    ),
    "review.p.trips_won": ("Round trips that made money", "一买一卖，赚的", "一買一賣，賺的"),
    "review.p.trips_lost": ("Round trips that lost money", "一买一卖，亏的", "一買一賣，虧的"),
    "review.p.kept": ("Bought and still held", "买入后还拿着的", "買入後還拿著的"),
    "review.p.sold": ("Sold what you already had", "卖掉原来就有的", "賣掉原來就有的"),
    "review.p.fees": ("Fees", "费用", "費用"),
    "review.p.total": ("Total", "合计", "合計"),
    "review.a.title": ("The account over the year", "账户这一年", "賬戶這一年"),
    "review.a.you": ("Your account", "你的账户", "你的賬戶"),
    "review.a.nothing": ("Doing nothing", "什么都不动", "什麼都不動"),
    "review.a.VOO": ("S&P 500 (VOO)", "标普 500（VOO）", "標普 500（VOO）"),
    "review.a.02800.HK": ("Tracker Fund 2800", "盈富基金 2800", "盈富基金 2800"),
    "review.a.no_pct": (
        "The account held almost nothing for most of the year, so percentages would mean little.",
        "这一年账户里大部分时间几乎没有钱，百分比没有意义。",
        "這一年賬戶裡大部分時間幾乎沒有錢，百分比沒有意義。",
    ),
    "review.s.title": ("Sold too early", "卖飞", "賣飛"),
    "review.s.up": (
        "{up} of {n} sales came too early: by {end} those shares had made {x} more.",
        "{n} 笔卖出，卖飞了 {up} 笔：卖掉的股票到 {end} 又多赚了 {x}。",
        "{n} 筆賣出，賣飛了 {up} 筆：賣掉的股票到 {end} 又多賺了 {x}。",
    ),
    "review.s.none": (
        "None of the {n} sales was too early: no stock was worth more by {end}.",
        "{n} 笔卖出，一笔都没有卖飞：到 {end} 没有一只比卖出时更值钱。",
        "{n} 筆賣出，一筆都沒有賣飛：到 {end} 沒有一隻比賣出時更值錢。",
    ),
    "review.s.down": (
        "The other {n} avoided a fall of {x}.",
        "另外 {n} 笔躲过了 {x} 的下跌。",
        "另外 {n} 筆躲過了 {x} 的下跌。",
    ),
    "review.s.all_down": (
        "Selling avoided a fall of {x}.",
        "卖出躲过了 {x} 的下跌。",
        "賣出躲過了 {x} 的下跌。",
    ),
    "review.h.title": ("Round trips by holding time", "一买一卖，按持有时间", "一買一賣，按持有時間"),
    "review.h.d0": ("Same day", "当天", "當天"),
    "review.h.w1": ("1–7 days", "1–7 天", "1–7 天"),
    "review.h.m1": ("8–30 days", "8–30 天", "8–30 天"),
    "review.h.m3": ("31–90 days", "31–90 天", "31–90 天"),
    "review.h.long": ("Over 90 days", "90 天以上", "90 天以上"),
    "review.h.won": ("made money", "赚钱的", "賺錢的"),
    "review.h.won_v": ("{won} of {n}", "{won} / {n}", "{won} / {n}"),
    "review.h.pnl": ("after fees", "扣费后", "扣費後"),
    "review.t.best": ("Trades that added most", "最好的几笔", "最好的幾筆"),
    "review.t.worst": ("Trades that cost most", "最差的几笔", "最差的幾筆"),
    "review.t.without": (
        "Without the {k} worst trades the rest add up to {x}.",
        "去掉最差的 {k} 笔，剩下的合计 {x}。",
        "去掉最差的 {k} 筆，剩下的合計 {x}。",
    ),
    "review.buy": ("buy", "买", "買"),
    "review.sell": ("sell", "卖", "賣"),
    "review.d.stocks": ("Every stock", "每只股票", "每隻股票"),
    "review.d.trades": ("Every trade", "每笔成交", "每筆成交"),
    "review.d.score": ("vs doing nothing", "比不动", "比不動"),
    "review.d.n": ("trades", "笔数", "筆數"),
    "review.d.qty": ("quantity", "数量", "數量"),
    "review.d.price": ("price", "价格", "價格"),
    "review.d.later": ("made more", "又多赚", "又多賺"),
    "review.d.mark": ("year end", "年末价", "年末價"),
    "review.d.after": ("since", "之后涨跌", "之後漲跌"),
    "review.d.fees": ("Fees", "费用", "費用"),
    "review.d.fees_v": ("{x}, {rate} of turnover", "{x}，占成交额 {rate}", "{x}，佔成交額 {rate}"),
    "review.d.hk": ("Hong Kong fees", "港股费用", "港股費用"),
    "review.d.hk_v": (
        "stamp duty {stamp}, exchange {exchange}, broker {broker}",
        "印花税 {stamp}，交易所 {exchange}，券商 {broker}",
        "印花稅 {stamp}，交易所 {exchange}，券商 {broker}",
    ),
    "review.d.index": ("Same orders in {index}", "同样的买卖换成{index}", "同樣的買賣換成{index}"),
    "review.d.open": ("Account at the start", "年初净值", "年初淨值"),
    "review.d.close": ("Account at the end", "年末净值", "年末淨值"),
    "review.d.external": ("Paid in, less taken out", "净转入", "淨轉入"),
    "review.d.profit": ("Made over the year", "全年盈亏", "全年盈虧"),
    "review.d.nothing": ("Doing nothing would make", "什么都不动会赚", "什麼都不動會賺"),
    "review.d.trading": ("Trades", "交易带来的", "交易帶來的"),
    "review.d.other": ("Interest, funds and the rest", "利息、基金和其他", "利息、基金和其他"),
    "review.foot.nothing": (
        "Doing nothing: hold what you had when the year began, and make none of these trades.",
        "什么都不动：年初有什么就一直拿着，这些交易一笔都不做。",
        "什麼都不動：年初有什麼就一直拿著，這些交易一筆都不做。",
    ),
    "review.foot.prices": (
        "Every trade is priced again at the close of {end}, dividends and splits included. Prices: Yahoo Finance, Tencent.",
        "每笔交易都按 {end} 收盘价重新计价，含分红和拆股。价格来自 Yahoo Finance 和腾讯。",
        "每筆交易都按 {end} 收市價重新計價，含分紅和拆股。價格來自 Yahoo Finance 和騰訊。",
    ),
    "review.foot.money": (
        "Amounts are in {ccy} at the rate of {end}; prices are as traded.",
        "金额折成 {ccy}，按 {end} 的汇率；价格是成交时的原价。",
        "金額折成 {ccy}，按 {end} 的匯率；價格是成交時的原價。",
    ),
    "review.hints": (
        "--detail every stock and trade · --json every number",
        "--detail 每只股票和每笔成交　--json 全部数据",
        "--detail 每隻股票和每筆成交　--json 全部數據",
    ),
    "review.w.after_table": (
        "Trades after {end} are not counted ({n}): the prices stop there.",
        "价格只到 {end}，之后的 {n} 笔没有算进去。",
        "價格只到 {end}，之後的 {n} 筆沒有算進去。",
    ),
    "review.w.unpriced": (
        "No price at the end of the year for {names}; the last trade's price is used.",
        "{names} 没有年末价格，用最后一笔成交价代替。",
        "{names} 沒有年末價格，用最後一筆成交價代替。",
    ),
    "review.w.mismatch": (
        "The prices on record for {names} are nowhere near yours, so the file's own last price is used.",
        "{names} 的公开价格和你的成交价差得太远，用的是文件里最后的价格。",
        "{names} 的公開價格和你的成交價差得太遠，用的是檔案裡最後的價格。",
    ),
    "review.w.stale": (
        "{names} had no new price in the ten days to {end}; the last one is used.",
        "{names} 在 {end} 之前的十天里没有新价格，用的是最后的价格。",
        "{names} 在 {end} 之前的十天裡沒有新價格，用的是最後的價格。",
    ),
    "review.w.dates": (
        "Dates such as {example} are read as {order}.",
        "{example} 这样的日期，按{order}来读。",
        "{example} 這樣的日期，按{order}來讀。",
    ),
    "review.dates.mdy": ("month first", "先月后日", "先月後日"),
    "review.dates.dmy": ("day first", "先日后月", "先日後月"),
    "review.w.price_left": (
        "{name} at {price} on {day} is left out: the market was near {near} then.",
        "{name} 在 {day} 的成交价 {price} 没有算进去：当时市价在 {near} 左右。",
        "{name} 在 {day} 的成交價 {price} 沒有算進去：當時市價在 {near} 左右。",
    ),
    "review.w.price_odd": (
        "{name} at {price} on {day} is counted, but the market was near {near} then.",
        "{name} 在 {day} 的成交价 {price} 算进去了，但当时市价在 {near} 左右。",
        "{name} 在 {day} 的成交價 {price} 算進去了，但當時市價在 {near} 左右。",
    ),
    "review.w.more": (
        "Trades with the same problem not listed here: {n}. --json has them all.",
        "同样的问题还有 {n} 笔没有列出，--json 里有全部。",
        "同樣的問題還有 {n} 筆沒有列出，--json 裡有全部。",
    ),
    "review.w.expired": (
        "The file does not show how {names} ended. Counted at what it was worth at expiry by the stock's close.",
        "文件里看不出 {names} 到期时怎么了结，按到期时正股的收盘价算它值多少。",
        "檔案裡看不出 {names} 到期時怎麼了結，按到期時正股的收市價算它值多少。",
    ),
    "review.w.expired_blind": (
        "{names} expired in {year} and there is no price to say what it was worth then. Counted as worth nothing.",
        "{names} 在 {year} 年到期，查不到到期时值多少，按 0 计算。",
        "{names} 在 {year} 年到期，查不到到期時值多少，按 0 計算。",
    ),
    "review.w.carried": (
        "Stock trades that came from options already held when the year began: {n}. They would have happened "
        "without any trading, so they are in both accounts and are not scored.",
        "有 {n} 笔股票成交来自年初就持有的期权行权或被指派。什么都不做它们也会发生，两边都有，不计分。",
        "有 {n} 筆股票成交來自年初就持有的期權行權或被指派。什麼都不做它們也會發生，兩邊都有，不計分。",
    ),
    "review.w.amount": (
        "Rows where the amount is not quantity × price: {n}. Quantity × price is used.",
        "有 {n} 行的金额和数量 × 价格对不上，用的是数量 × 价格。",
        "有 {n} 行的金額和數量 × 價格對不上，用的是數量 × 價格。",
    ),
    "review.w.spin": (
        "{names} handed out shares of another company; those count at their price that day, not at {end}.",
        "{names} 派发过另一家公司的股票，按派发当天的价格计算，不是 {end} 的价格。",
        "{names} 派發過另一家公司的股票，按派發當天的價格計算，不是 {end} 的價格。",
    ),
    "review.w.repeats": (
        "Rows that repeat another row exactly, and are counted: {n}.",
        "有 {n} 行和别的行完全一样，都算进去了。",
        "有 {n} 行和別的行完全一樣，都算進去了。",
    ),
    "review.w.fees_missing": (
        "Trades with no fee in the file ({n}): Hong Kong and US stocks are charged Futu's usual fees, options none.",
        "有 {n} 笔没写费用：港股和美股按富途的标准收费计算，期权按零计算。",
        "有 {n} 筆沒寫費用：港股和美股按富途的標準收費計算，期權按零計算。",
    ),
    "review.w.forex": ("Currency conversions are not reviewed.", "换汇没有算进去。", "換匯沒有算進去。"),
    "review.w.other_large": (
        "{x} of the account's result comes from neither these trades nor the holdings: interest, funds, IPO shares, "
        "currency exchange, or something the file leaves out.",
        "账户盈亏里有 {x} 不来自这些交易和持仓：利息、基金、新股、换汇，或文件里没写的部分。",
        "賬戶盈虧裡有 {x} 不來自這些交易和持倉：利息、基金、新股、換匯，或檔案裡沒寫的部分。",
    ),
    "review.w.no_rate": (
        "No exchange rate for {ccy}; amounts in it are left out.",
        "没有 {ccy} 的汇率，这部分没有算进去。",
        "沒有 {ccy} 的匯率，這部分沒有算進去。",
    ),
    "review.w.move_unpriced": (
        "No price for shares moved in or out ({names}); the statement's or your own last price is used.",
        "转入或转出的 {names} 没有当天价格，用账单或你最后的成交价代替。",
        "轉入或轉出的 {names} 沒有當天價格，用賬單或你最後的成交價代替。",
    ),
    "review.w.period": (
        "The statement covers {start} to {end}, not all of {year}, so the account is not compared.",
        "账单只覆盖 {start} 到 {end}，不是 {year} 全年，所以没有比较整个账户。",
        "賬單只覆蓋 {start} 到 {end}，不是 {year} 全年，所以沒有比較整個賬戶。",
    ),
    "review.w.skipped": ("Rows that could not be read ({n}): {why}.", "有 {n} 行读不了，没有算进去：{why}。", "有 {n} 行讀不了，沒有算進去：{why}。"),
    "review.why.code": ("no stock code", "没有股票代码", "沒有股票代碼"),
    "review.why.side": ("neither a purchase nor a sale", "不是买也不是卖", "不是買也不是賣"),
    "review.why.date": ("no date", "没有日期", "沒有日期"),
    "review.why.quantity": ("no quantity", "没有数量", "沒有數量"),
    "review.why.price": ("no price", "没有价格", "沒有價格"),
    "review.why.row": ("part of no order", "不属于任何订单", "不屬於任何訂單"),
    "review.why.status": ("not clear whether it was filled", "看不出是否成交", "看不出是否成交"),
    "review.why.kind": ("not a stock or an option", "不是股票或期权", "不是股票或期權"),
    "review.why.multiplier": ("an option with no contract size", "期权没有合约乘数", "期權沒有合約乘數"),
    "review.why.position": ("a holding that cannot be read", "读不出的持仓", "讀不出的持倉"),
    "review.why.cash": ("a cash entry that cannot be read", "读不出的资金记录", "讀不出的資金紀錄"),
    "review.why.move": ("a transfer that cannot be read", "读不出的转仓记录", "讀不出的轉倉紀錄"),
    "review.why.account": ("a closed account that did not answer", "已停用的账户查不到", "已停用的賬戶查不到"),
    "review.why.n": ("{why} ({n})", "{why} {n} 行", "{why} {n} 行"),
    "review.err.no_file": ("there is no file at {path}.", "找不到文件 {path}。", "找不到檔案 {path}。"),
    "review.err.open": ("cannot open {path}: {detail}.", "打不开 {path}：{detail}。", "打不開 {path}：{detail}。"),
    "review.err.empty": ("the file is empty.", "文件是空的。", "檔案是空的。"),
    "review.err.pdf": (
        "this is a PDF; download the annual statement as .xlsx from Futu, or the activity statement as CSV from IBKR.",
        "这是 PDF；请从富途下载 .xlsx 的年度账单，或从盈透下载 CSV 的活动报表。",
        "這是 PDF；請從富途下載 .xlsx 的年度賬單，或從盈透下載 CSV 的活動報表。",
    ),
    "review.err.xls": (
        "this is an old .xls workbook; open it, save it as .xlsx or .csv, and use that.",
        "这是旧的 .xls 文件；请打开后另存为 .xlsx 或 .csv 再用。",
        "這是舊的 .xls 檔案；請打開後另存為 .xlsx 或 .csv 再用。",
    ),
    "review.err.xlsx": (
        "this workbook cannot be opened; download it again, without a password.",
        "这个 xlsx 打不开；请重新下载一份，不要加密码。",
        "這個 xlsx 打不開；請重新下載一份，不要加密碼。",
    ),
    "review.err.ibkr_language": (
        "switch IBKR to English and download the activity statement again; only the English CSV can be read.",
        "目前只能读英文的盈透活动报表；请把语言切到英文再下载一次 CSV。",
        "目前只能讀英文的盈透活動報表；請把語言切到英文再下載一次 CSV。",
    ),
    "review.err.columns": (
        "no trades found: the file needs columns for side, code, quantity, price and time, and has {columns}.",
        "没有找到成交：文件需要有方向、代码、数量、价格和时间这几列，现在的列是 {columns}。",
        "沒有找到成交：檔案需要有方向、代碼、數量、價格和時間這幾欄，現在的欄是 {columns}。",
    ),
    "review.err.no_header": (
        "no row of column names found; add one that names side, code, quantity, price and time.",
        "没有找到表头；请加一行，写明方向、代码、数量、价格和时间。",
        "沒有找到表頭；請加一行，寫明方向、代碼、數量、價格和時間。",
    ),
    "review.err.no_trades": (
        "the file was read, but there is no stock or option trade in it; check the period you exported.",
        "文件读到了，但里面没有股票或期权成交；请检查导出的日期范围。",
        "檔案讀到了，但裡面沒有股票或期權成交；請檢查匯出的日期範圍。",
    ),
    "review.err.after": (
        "your trades in {year} are all after {end}, the last day with prices; try again in a day or two, or pick "
        "another year with --year.",
        "{year} 年的成交都在 {end} 之后，价格只到这一天；请过一两天再试，或者用 --year 换一年。",
        "{year} 年的成交都在 {end} 之後，價格只到這一天；請過一兩天再試，或者用 --year 換一年。",
    ),
    "review.err.no_trades_year": (
        "there are no trades in {year} to review; the trades are from {years}, pick one with --year.",
        "{year} 年没有可以算的成交；成交在 {years} 年，请用 --year 选一年。",
        "{year} 年沒有可以算的成交；成交在 {years} 年，請用 --year 選一年。",
    ),
    "review.err.market": (
        "these are stocks of other markets, such as mainland China; there are prices for US and Hong Kong stocks only.",
        "文件里都是 A 股或其他市场的股票；这里只有美股和港股的价格。",
        "檔案裡都是 A 股或其他市場的股票；這裡只有美股和港股的價格。",
    ),
    "review.err.only_carried": (
        "every trade in {year} came from options already held when the year began; doing nothing would have given the same.",
        "{year} 年的成交全部来自年初就持有的期权；什么都不做，结果也一样。",
        "{year} 年的成交全部來自年初就持有的期權；什麼都不做，結果也一樣。",
    ),
    "review.err.table_year": (
        "the price table is for {table}, not {year}; use the table of {year}.",
        "价格表是 {table} 年的，不是 {year} 年；请换成 {year} 年的。",
        "價格表是 {table} 年的，不是 {year} 年；請換成 {year} 年的。",
    ),
    "review.err.table_bad": (
        "the price table is damaged; delete it and run again.",
        "价格表坏了；请删掉后重新运行。",
        "價格表壞了；請刪掉後重新執行。",
    ),
    "review.err.table_format": (
        "the price table is in a newer format; update futu-algo and run again.",
        "价格表是新的格式；请更新 futu-algo 后重新运行。",
        "價格表是新的格式；請更新 futu-algo 後重新執行。",
    ),
    "review.err.table_folder": (
        "{folder} has no {file}; put it there, or leave out --prices to download it.",
        "{folder} 里没有 {file}；请放进去，或者不用 --prices 直接下载。",
        "{folder} 裡沒有 {file}；請放進去，或者不用 --prices 直接下載。",
    ),
    "review.err.table_offline": (
        "the prices of {year} are not on this computer yet; run once without --offline.",
        "本机还没有 {year} 年的价格；请先不带 --offline 运行一次。",
        "本機還沒有 {year} 年的價格；請先不帶 --offline 執行一次。",
    ),
    "review.err.table_fetch": (
        "could not download the prices of {year} ({detail}); check the connection and try again.",
        "{year} 年的价格下载失败（{detail}）；请检查网络后再试。",
        "{year} 年的價格下載失敗（{detail}）；請檢查網絡後再試。",
    ),
    "review.err.table_none": (
        "no prices are published for {year}; pick another year with --year.",
        "没有 {year} 年的价格；请用 --year 换一年。",
        "沒有 {year} 年的價格；請用 --year 換一年。",
    ),
    "review.err.opend_down": (
        "no Futu OpenD answers at {host}:{port}; start OpenD, log in, and check --host and --port.",
        "{host}:{port} 上没有连到富途 OpenD；请启动 OpenD 并登录，再检查 --host 和 --port。",
        "{host}:{port} 上沒有連到富途 OpenD；請啟動 OpenD 並登入，再檢查 --host 和 --port。",
    ),
    "review.err.opend_no_account": (
        "OpenD shows no real account; log in to it with the account you trade with.",
        "OpenD 里没有真实账户；请用你交易的账号登录 OpenD。",
        "OpenD 裡沒有真實賬戶；請用你交易的帳號登入 OpenD。",
    ),
    "review.err.source": (
        "give one file, or --opend to read your own fills from Futu OpenD.",
        "请给一个文件，或者用 --opend 从富途 OpenD 读取自己的成交。",
        "請給一個檔案，或者用 --opend 從富途 OpenD 讀取自己的成交。",
    ),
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
    # ------------------------------------------------------------------ do nothing
    "nothing.name": ("Do Nothing", "别动", "別動"),
    "race.title": ("The race, at the close of {day}", "公开赛，{day}收盘", "公開賽，{day}收市"),
    "race.title_short": ("The race", "公开赛", "公開賽"),
    "race.ahead": ("ahead of doing nothing", "比不动多赚", "比不動多賺"),
    "race.nothing": ("Do Nothing", "别动", "別動"),
    "race.index": ("S&P 500", "标普 500", "標普 500"),
    "race.yours": ("{name} (yours)", "{name}（你的）", "{name}（你的）"),
    "race.orders": ("{name}, orders for {day}", "{name}，{day}的决定", "{name}，{day}的決定"),
    "race.buy": ("buy {n} {symbol}", "买 {n} 股 {symbol}", "買 {n} 股 {symbol}"),
    "race.sell": ("sell {n} {symbol}", "卖 {n} 股 {symbol}", "賣 {n} 股 {symbol}"),
    "race.none": ("No orders.", "不买不卖。", "不買不賣。"),
    "race.refused": ("Left out: {order} ({rule}).", "没有算进去：{order}（{rule}）。", "沒有算進去：{order}（{rule}）。"),
    "race.rule.side": ("neither a purchase nor a sale", "不是买也不是卖", "不是買也不是賣"),
    "race.rule.symbol": ("not in the material", "材料里没有这只", "材料裡沒有這隻"),
    "race.rule.shares": ("no whole number of shares", "股数不是整数", "股數不是整數"),
    "race.rule.held": ("not held", "手里没有", "手裡沒有"),
    "race.rule.twice": ("a second order in the same stock", "同一只股票的第二笔", "同一隻股票的第二筆"),
    "race.rule.many": ("more than ten orders", "超过十笔", "超過十筆"),
    "race.rule.quarter": ("over a quarter of the account in one stock", "一只股票超过账户的四分之一", "一隻股票超過帳戶的四分之一"),
    "race.kept": ("They fill at that day's close in New York. The record is in {folder}. Run the same command once a day.",
                  "按纽约当天的收盘价成交。记录在 {folder}。每天运行一次同样的命令。",
                  "按紐約當天的收市價成交。記錄在 {folder}。每天執行一次同樣的命令。"),
    "race.asked": ("It has answered for this session. The record is in {folder}.", "这一场已经回答过了。记录在 {folder}。",
                   "這一場已經回答過了。記錄在 {folder}。"),
    "race.wait": ("New York is about to close, or has. The next material comes about three hours after the close.",
                  "纽约快收盘或者已经收盘了。下一份材料在收盘后大约三小时放出来。",
                  "紐約快收市或者已經收市了。下一份材料在收市後大約三小時放出來。"),
    "race.enter": ("Enter a player of your own: a model you have a key for, a function in a file, or any command that reads a question "
                   "and prints an answer. With --public it is in the race for everybody to see.",
                   "带你自己的选手来：有 key 的模型、文件里的一个函数，或者任何能读问题、能打印回答的命令。加上 --public 就公开参赛。",
                   "帶你自己的選手來：有 key 的模型、檔案裡的一個函數，或者任何能讀問題、能印出回答的命令。加上 --public 就公開參賽。"),
    "race.no_command": ("The command is empty.", "命令是空的。", "命令是空的。"),
    "race.no_race": ("The race could not be loaded: {detail}", "公开赛的数据没有取到：{detail}", "公開賽的數據沒有取到：{detail}"),
    "race.bad_name": ("{name} cannot be a player's name. Choose another with --name.", "{name} 不能当选手的名字，用 --name 换一个。",
                      "{name} 不能當選手的名字，用 --name 換一個。"),
    "race.pushed": ("They fill at that day's close in New York. They are public at {folder}, and everybody's standing is at {page}",
                    "按纽约当天的收盘价成交。订单已经公开在 {folder}，所有人的成绩在 {page}",
                    "按紐約當天的收市價成交。訂單已經公開在 {folder}，所有人的成績在 {page}"),
    "race.again": ("With --again it answers once more, as long as there is time.", "加上 --again，截止之前可以重新回答。",
                   "加上 --again，截止之前可以重新回答。"),
    "race.opened": ("New York has opened for {day}, and this session takes no more orders. The next material comes about three hours after the close.",
                    "{day}纽约已经开盘，这一场不再收订单。下一份材料在收盘后大约三小时放出来。",
                    "{day}紐約已經開市，這一場不再收訂單。下一份材料在收市後大約三小時放出來。"),
    "race.nobody": ("Nobody plays here yet. Do one of two things:", "这里还没有选手，两种办法选一种：", "這裡還沒有選手，兩種辦法選一種："),
    "race.by_model": ("Let a model play. Put its key into one of the variables below; in a fork that is Settings > Secrets and variables > Actions. "
                      "Keys for GEMINI_API_KEY and OPENROUTER_API_KEY can be had for free.",
                      "让模型来玩：把它的 key 放进下面任意一个变量，在 fork 里是 Settings > Secrets and variables > Actions。"
                      "GEMINI_API_KEY 和 OPENROUTER_API_KEY 的 key 可以免费拿到。",
                      "讓模型來玩：把它的 key 放進下面任意一個變數，在 fork 裡是 Settings > Secrets and variables > Actions。"
                      "GEMINI_API_KEY 和 OPENROUTER_API_KEY 的 key 可以免費拿到。"),
    "race.by_code": ("Or write a rule of your own in trade.py. That needs no key.", "或者在 trade.py 里写自己的规则，不需要 key。",
                     "或者在 trade.py 裡寫自己的規則，不需要 key。"),
    "race.no_player": ("Say who plays, for example: futu-algo race deepseek --public", "要写上谁来玩，例如：futu-algo race deepseek --public",
                       "要寫上誰來玩，例如：futu-algo race deepseek --public"),
    "race.own_only": ("--name and --folder are for a record on this computer. With --public it is in your fork, under your name on GitHub.",
                      "--name 和 --folder 只用于放在这台电脑上的记录。加了 --public，记录在你的 fork 里，用你的 GitHub 名字。",
                      "--name 和 --folder 只用於放在這部電腦上的記錄。加了 --public，記錄在你的 fork 裡，用你的 GitHub 名字。"),
    "race.no_key": ("{name} needs its key in the environment variable {env}.", "{name} 的 key 要放在环境变量 {env} 里。",
                    "{name} 的 key 要放在環境變數 {env} 裡。"),
    "race.odd_key": ("{env} has characters in it that no key has. Copy the key again.", "{env} 里有 key 不会有的字符，请重新复制一次。",
                     "{env} 裡有 key 不會有的字元，請重新複製一次。"),
    "race.bad_key": ("{name} refused the key in {env} (401).", "{name} 不认 {env} 里的 key（401）。", "{name} 不認 {env} 裡的 key（401）。"),
    "race.no_base": ("BASE_URL has to be an https address such as https://api.example.com/v1, or one on localhost.",
                     "BASE_URL 要写 https 开头的地址，例如 https://api.example.com/v1，或者 localhost 上的地址。",
                     "BASE_URL 要寫 https 開頭的地址，例如 https://api.example.com/v1，或者 localhost 上的地址。"),
    "race.no_model": ("Put the name of the model into MODEL.", "把模型的名字写进 MODEL。", "把模型的名字寫進 MODEL。"),
    "race.slow": ("{name} did not answer within {n} minutes.", "{name} 等了 {n} 分钟也没有回答。", "{name} 等了 {n} 分鐘也沒有回答。"),
    "race.no_orders": ("the answer has no JSON object with orders", "回答里没有写着 orders 的 JSON", "回答裡沒有寫着 orders 的 JSON"),
    "race.words_code": ("{file} decides by itself. --words is for a model or a command.", "{file} 自己做决定，--words 只对模型和命令有用。",
                        "{file} 自己做決定，--words 只對模型和命令有用。"),
    "race.line": ("{file}, line {n}", "{file} 第 {n} 行", "{file} 第 {n} 行"),
    "race.code": ("{where}: {detail}", "{where}：{detail}", "{where}：{detail}"),
    "race.code_none": ('{file} has no function trade(portfolio, market, news). A script that reads the question itself is a command: "python {file}"',
                       "{file} 里没有函数 trade(portfolio, market, news)。自己读问题的脚本要写成命令：\"python {file}\"",
                       "{file} 裡沒有函數 trade(portfolio, market, news)。自己讀問題的腳本要寫成命令：\"python {file}\""),
    "race.code_returned": ("trade() in {file} has to return the portfolio it wants, and returned {what}.",
                           "{file} 里的 trade() 要返回想持有的组合，现在返回的是 {what}。", "{file} 裡的 trade() 要傳回想持有的組合，現在傳回的是 {what}。"),
    "race.code_shares": ("{symbol}: {shares} is not a number of shares.", "{symbol}：{shares} 不是股数。", "{symbol}：{shares} 不是股數。"),
    "race.no_token": ("The workflow has to pass GITHUB_TOKEN on.", "workflow 要把 GITHUB_TOKEN 传进来。", "workflow 要把 GITHUB_TOKEN 傳進來。"),
    "race.main": ("{repo} is the race itself. A player needs a fork in an account of their own.", "{repo} 是比赛本身。参赛要在自己的账户里 fork 一份。",
                  "{repo} 是比賽本身。參賽要在自己的帳戶裡 fork 一份。"),
    "race.not_fork": ("{repo} is not a fork of {main}, and the race only looks at forks.", "{repo} 不是 {main} 的 fork，比赛只看 fork。",
                      "{repo} 不是 {main} 的 fork，比賽只看 fork。"),
    "race.no_gh": ("--public writes to your fork on GitHub, and signs in with GitHub's command line. Install it from https://cli.github.com, then run: gh auth login",
                   "--public 要写到你在 GitHub 上的 fork，用 GitHub 的命令行工具登录。先从 https://cli.github.com 安装，再运行：gh auth login",
                   "--public 要寫到你在 GitHub 上的 fork，用 GitHub 的命令列工具登入。先從 https://cli.github.com 安裝，再執行：gh auth login"),
    "race.forking": ("You have no fork yet. Making {repo}.", "你还没有 fork，正在建 {repo}。", "你還沒有 fork，正在建 {repo}。"),
    "race.fork_slow": ("GitHub is still making {repo}. Run the same command again in a few minutes.", "GitHub 还没有建好 {repo}，过几分钟再运行一次同样的命令。",
                       "GitHub 還沒有建好 {repo}，過幾分鐘再執行一次同樣的命令。"),
    "race.too_late": ("New York opened before the answer was there. Nothing was pushed, and this session changes nothing.",
                      "回答出来之前纽约已经开盘。没有推送任何订单，这一场持仓不变。", "回答出來之前紐約已經開市。沒有推送任何訂單，這一場持倉不變。"),
    "race.moved": ("Something else keeps writing to the branch {branch} of {repo}. Nothing was pushed.", "{repo} 的 {branch} 分支一直有别的程序在写，没有推送。",
                   "{repo} 的 {branch} 分支一直有別的程式在寫，沒有推送。"),

    "nothing.says": ("Do Nothing says: do nothing.", "「别动」的建议：别动。", "「別動」的建議：別動。"),
    "nothing.you": ("You", "你", "你"),
    "nothing.me": ("you", "你", "你"),
    "nothing.do_buy": ("buy {qty} {name} at {price}, {value}", "买 {qty} 股 {name}，每股 {price}，共 {value}",
                       "買 {qty} 股 {name}，每股 {price}，共 {value}"),
    "nothing.do_sell": ("sell {qty} {name} at {price}, {value}", "卖 {qty} 股 {name}，每股 {price}，共 {value}",
                        "賣 {qty} 股 {name}，每股 {price}，共 {value}"),
    "nothing.keep_buy": ("keep the {value}", "{value} 留着", "{value} 留著"),
    "nothing.keep_sell": ("keep the {qty} {name}", "{qty} 股 {name} 拿着", "{qty} 股 {name} 拿著"),
    "nothing.keep_short": ("leave {name} alone", "不碰 {name}", "不碰 {name}"),
    "nothing.moved_up": ("{name} is up {x} in 13 weeks.", "{name} 最近 13 周涨了 {x}。", "{name} 最近 13 周漲了 {x}。"),
    "nothing.moved_down": ("{name} is down {x} in 13 weeks.", "{name} 最近 13 周跌了 {x}。", "{name} 最近 13 周跌了 {x}。"),
    "nothing.moved_same": ("{name} is where it was 13 weeks ago.", "{name} 和 13 周前差不多。", "{name} 和 13 周前差不多。"),
    "nothing.rose": ("rose {a} to {b}", "涨了 {a}% 到 {b} ", "漲了 {a}% 到 {b} "),
    "nothing.fell": ("fell {a} to {b}", "跌了 {a}% 到 {b} ", "跌了 {a}% 到 {b} "),
    "nothing.rose_over": ("rose more than {x}", "涨了 {x} 以上", "漲了 {x} 以上"),
    "nothing.fell_over": ("fell more than {x}", "跌了 {x} 以上", "跌了 {x} 以上"),
    "nothing.flat": ("moved less than {x}", "涨跌不到 {x} ", "漲跌不到 {x} "),
    "nothing.kind.US": ("US stocks", "美股", "美股"),
    "nothing.kind.HK": ("Hong Kong stocks", "港股", "港股"),
    "nothing.kind.US-fund": ("US funds", "美股基金", "美股基金"),
    "nothing.kind.HK-fund": ("Hong Kong funds", "港股基金", "港股基金"),
    "nothing.fund.US": ("the S&P 500", "标普 500 ", "標普 500 "),
    "nothing.fund.HK": ("the Hang Seng", "恒生指数", "恒生指數"),
    "nothing.odds": (
        "Of the {kind} that {moved} in 13 weeks, {cash} beat cash over the next 13 and {index} beat {fund} "
        "({n} cases since {year}).",
        "{year} 年以来，13 周里{moved}的{kind}有 {n} 次，接下来 13 周跑赢现金的占 {cash}，跑赢{fund}的占 {index}。",
        "{year} 年以來，13 周裡{moved}的{kind}有 {n} 次，接下來 13 周跑贏現金的佔 {cash}，跑贏{fund}的佔 {index}。",
    ),
    "nothing.spread": (
        "The first of the two ran from {a} in the worst quarter to {b} in the best.",
        "跑赢现金的比例，最差的一季是 {a}，最好的一季是 {b}。",
        "跑贏現金的比例，最差的一季是 {a}，最好的一季是 {b}。",
    ),
    "nothing.fee": ("The trade costs {fee} in fees.", "这一笔的费用是 {fee}。", "這一筆的費用是 {fee}。"),
    "nothing.written": (
        "Written down as idea {n} in {book}. It counts from the next close. To see who was right, later: futu-algo score",
        "已记下，第 {n} 笔，在 {book}，从下一个收盘价算起。过些日子看谁对：futu-algo score",
        "已記下，第 {n} 筆，在 {book}，從下一個收盤價算起。過些日子看誰對：futu-algo score",
    ),
    "nothing.ahead_nothing": ("Do Nothing is ahead by {x}.", "「别动」领先 {x}。", "「別動」領先 {x}。"),
    "nothing.ahead_ideas": ("The ideas are ahead of Do Nothing by {x}.", "这些想法比「别动」多赚 {x}。",
                            "這些想法比「別動」多賺 {x}。"),
    "nothing.ahead_level": ("The ideas and Do Nothing are level.", "这些想法和「别动」打平。", "這些想法和「別動」打平。"),
    "nothing.ahead_ideas_done": ("The trades are ahead of Do Nothing by {x}.", "这些买卖比「别动」多赚 {x}。",
                                 "這些買賣比「別動」多賺 {x}。"),
    "nothing.index_ideas": ("They are ahead of the same money in the index by {x}.", "比同样的钱放进指数多赚 {x}。", "比同樣的錢放進指數多賺 {x}。"),
    "nothing.index_index": ("The same money in the index is ahead of them by {x}.", "同样的钱放进指数，比它们多赚 {x}。",
                            "同樣的錢放進指數，比它們多賺 {x}。"),
    "nothing.rest_ahead": ("Without the best one, by {x}.", "去掉最好的一笔，是 {x}。", "去掉最好的一筆，是 {x}。"),
    "nothing.rest_behind": ("Without the best one, behind it by {x}.", "去掉最好的一笔，反而落后 {x}。",
                            "去掉最好的一筆，反而落後 {x}。"),
    "nothing.counted": (
        "{n} ideas since {a}. At the prices of {end}, {right} are ahead of doing nothing and {beat} of the index.",
        "{a}以来记下 {n} 笔。按 {end}的价格，{right} 笔赢了不动，{beat} 笔赢了指数。",
        "{a}以來記下 {n} 筆。按 {end}的價格，{right} 筆贏了不動，{beat} 筆贏了指數。",
    ),
    "nothing.counted_done": (
        "{n} trades since {a}. At the prices of {end}, {right} are ahead of doing nothing and {beat} of the index.",
        "{a}以来 {n} 笔买卖。按 {end}的价格，{right} 笔赢了不动，{beat} 笔赢了指数。",
        "{a}以來 {n} 筆買賣。按 {end}的價格，{right} 筆贏了不動，{beat} 筆贏了指數。",
    ),
    "nothing.h_ideas": ("ideas", "笔数", "筆數"),
    "nothing.h_ideas_done": ("trades", "笔数", "筆數"),
    "nothing.h_total": ("against nothing", "比不动", "比不動"),
    "nothing.h_pick": ("against the index", "比指数", "比指數"),
    "nothing.h_dart": ("a dart does as well", "扔飞镖也行", "擲飛鏢也行"),
    "nothing.dart": ("{n} in 100", "100 次里 {n} 次", "100 次裡 {n} 次"),
    "nothing.early": ("too early", "还早", "還早"),
    "nothing.buys": ("buys", "买", "買"),
    "nothing.sells": ("sells", "卖", "賣"),
    "nothing.later_done": ("the average trade against the index, after", "平均一笔比指数，过了", "平均一筆比指數，過了"),
    "nothing.later": ("the average idea against the index, after", "平均一笔比指数，过了", "平均一筆比指數，過了"),
    "nothing.weeks": ("{n}w", "{n} 周", "{n} 周"),
    "nothing.parts": (
        "The index is the same money in the S&P 500 or the Hang Seng from the same day. A dart is the same days and "
        "the same money on random stocks that swung about as much. If it does as well more than 5 times in 100, luck "
        "is enough to explain the result. That takes ten stocks and four weeks to say.",
        "比指数，是同一天把同样的钱换成标普 500 或恒生指数。扔飞镖，是同样的日子、同样的金额，换成波动差不多的随机股票；"
        "100 次里超过 5 次也能做到这样，就还不能说不是运气。至少要十只股票、四个星期才看得出来。",
        "比指數，是同一天把同樣的錢換成標普 500 或恒生指數。擲飛鏢，是同樣的日子、同樣的金額，換成波動差不多的隨機股票；"
        "100 次裡超過 5 次也能做到這樣，就還不能說不是運氣。至少要十隻股票、四個星期才看得出來。",
    ),
    "nothing.worst": ("Best left alone", "幸好别动", "幸好別動"),
    "nothing.best": ("Worth doing", "值得动手", "值得動手"),
    "nothing.line_buy": ("buy {qty} {name} at {price}", "买 {qty} 股 {name}，{price}", "買 {qty} 股 {name}，{price}"),
    "nothing.line_sell": ("sell {qty} {name} at {price}", "卖 {qty} 股 {name}，{price}", "賣 {qty} 股 {name}，{price}"),
    "nothing.how": (
        "Every idea counts as done at the first close after it, with dividends, splits and fees.",
        "每一笔都当作在问完之后的第一个收盘价成交，算上股息、拆股和费用。",
        "每一筆都當作在問完之後的第一個收盤價成交，算上股息、拆股和費用。",
    ),
    "nothing.how_done": (
        "Every trade counts at its own price, with dividends, splits and fees.",
        "每一笔都按自己的成交价算，算上股息、拆股和费用。",
        "每一筆都按自己的成交價算，算上股息、拆股和費用。",
    ),
    "nothing.waiting_one": ("1 more waits for its first close.", "还有 1 笔在等第一个收盘价。", "還有 1 筆在等第一個收盤價。"),
    "nothing.waiting": ("{n} more wait for their first close.", "还有 {n} 笔在等第一个收盘价。", "還有 {n} 筆在等第一個收盤價。"),
    "nothing.edited": (
        "The book was changed after it was written, at line {lines}.",
        "账本写下之后被改过，在第 {lines} 行。",
        "帳本寫下之後被改過，在第 {lines} 行。",
    ),
    "nothing.unpriced": ("No prices for {names}, so left out.", "{names} 没有价格，没算进来。", "{names} 沒有價格，沒算進來。"),
    "nothing.jumped": (
        "{names} moved more than fivefold within a week. Look it up: if that was a split our prices missed, its score is wrong.",
        "{names} 一周里涨跌超过五倍。请查一下：如果是我们的价格漏掉的拆股或合股，它的得分就是错的。",
        "{names} 一週裡漲跌超過五倍。請查一下：如果是我們的價格漏掉的拆股或合股，它的得分就是錯的。"),
    "nothing.stale": (
        "{names} had no new price in the ten days to {end}; the last one is used.",
        "{names} 在 {end}之前的十天里没有新价格，用的是最后的价格。",
        "{names} 在 {end}之前的十天裡沒有新價格，用的是最後的價格。",
    ),
    "nothing.err.form": (
        "say it like: futu-algo ask sell 100 NVDA, or: futu-algo ask buy 200 0700.HK at 610",
        "这样写：futu-algo ask 卖 100 NVDA，或者 futu-algo ask 买 200 0700.HK 价 610",
        "這樣寫：futu-algo ask 賣 100 NVDA，或者 futu-algo ask 買 200 0700.HK 價 610",
    ),
    "nothing.err.symbol": (
        "no prices for {symbol}. US and Hong Kong stocks and funds only, by code: NVDA, BRK.B, 00700.",
        "没有 {symbol} 的价格。只有美股和港股，写代码：NVDA、BRK.B、00700。",
        "沒有 {symbol} 的價格。只有美股和港股，寫代碼：NVDA、BRK.B、00700。",
    ),
    "nothing.err.price": ("{text} is not a price.", "{text} 不是价格。", "{text} 不是價格。"),
    "nothing.err.money": (
        "say how many shares, not how much money: futu-algo ask buy 10 NVDA",
        "写股数，不写金额：futu-algo ask 买 10 NVDA",
        "寫股數，不寫金額：futu-algo ask 買 10 NVDA",
    ),
    "nothing.err.stale": (
        "there has been no new price for {symbol} since {day}. Ask again when it trades.",
        "{symbol} 从 {day} 起就没有新价格，等它恢复交易再问。",
        "{symbol} 從 {day} 起就沒有新價格，等它恢復交易再問。",
    ),
    "nothing.err.file": (
        "no trades of US or Hong Kong stocks found in {file}. It takes a broker's export, or a CSV with the columns "
        "date, side, symbol, quantity and price.",
        "{file} 里没有找到美股或港股的成交。可以用券商导出的文件，或者一个 CSV，列名是 date、side、symbol、quantity、price。",
        "{file} 裡沒有找到美股或港股的成交。可以用券商匯出的檔案，或者一個 CSV，欄名是 date、side、symbol、quantity、price。",
    ),
    "nothing.err.nobody": (
        "nothing by {by} in {book}. The names in it: {names}",
        "{book} 里没有 {by} 的记录。里面的名字有：{names}",
        "{book} 裡沒有 {by} 的記錄。裡面的名字有：{names}",
    ),
    "nothing.err.far": (
        "{symbol} closed at {close} on {day}; {price} cannot be its price.",
        "{symbol} 在 {day} 收 {close}，{price} 不可能是它的价格。",
        "{symbol} 在 {day} 收 {close}，{price} 不可能是它的價格。",
    ),
    "nothing.err.empty": (
        "nothing written down yet in {book}. Ask before your next trade: futu-algo ask sell 100 NVDA",
        "{book} 里还没有记录。下次动手前先问一句：futu-algo ask 卖 100 NVDA",
        "{book} 裡還沒有記錄。下次動手前先問一句：futu-algo ask 賣 100 NVDA",
    ),
    "nothing.err.row": ("line {line} of {book} cannot be read.", "{book} 的第 {line} 行读不懂。", "{book} 的第 {line} 行讀不懂。"),
}
