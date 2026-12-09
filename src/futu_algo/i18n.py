"""User-facing strings in English, simplified and traditional Chinese.

The language follows ``FUTU_ALGO_LANG``, then the system locale; ``--lang`` on the command line
overrides both. Each message keeps its three versions together so they stay in step.
"""

from __future__ import annotations

import os
from typing import Literal

Lang = Literal["en", "zh-Hans", "zh-Hant"]
LANGS: tuple[Lang, ...] = ("en", "zh-Hans", "zh-Hant")

_current: Lang | None = None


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
    if _current is None:
        _current = detect()
    return _current


def set_lang(lang: Lang | str | None) -> Lang:
    global _current
    _current = parse_lang(lang) if isinstance(lang, str) else lang
    if _current is None:
        _current = detect()
    return _current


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
    # ------------------------------------------------------------------ verify
    "verify.lot_unknown": (
        "{symbol}: board lot unknown (quote source unreachable); sized in single shares.",
        "{symbol}：没拿到每手股数（行情源连不上），按 1 股一手计算。",
        "{symbol}：沒拿到每手股數（行情源連不上），按 1 股一手計算。",
    ),
    "verify.ticket": ("ticket {ticket}", "本金 {ticket}", "本金 {ticket}"),
    "verify.plan.futu": (
        "Futu HK fixed plan: 0.03% (min HK$3) + HK$15 platform per order",
        "富途港股固定套餐：佣金 0.03%（最低 3 元）+ 平台费每笔 15 元",
        "富途港股固定套餐：佣金 0.03%（最低 3 元）+ 平台費每筆 15 元",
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
    "verify.hold_bars": ("sells after {n} bars", "持有 {n} 根 K 线后卖出", "持有 {n} 根 K 線後賣出"),
    "verify.gross": ("Before costs", "不扣成本", "不扣成本"),
    "verify.net": ("After costs", "扣完成本", "扣完成本"),
    "verify.hold": ("Buy and hold", "买入持有", "買入持有"),
    "verify.market": ("Tracker Fund 2800, same days", "同期盈富基金 2800", "同期盈富基金 2800"),
    "verify.v.gross_loss": (
        "It loses {gross} before any cost: the problem is the strategy, not the fees.",
        "不扣成本就已经亏 {gross}：问题出在策略本身，不在成本。",
        "不扣成本就已經虧 {gross}：問題出在策略本身，不在成本。",
    ),
    "verify.v.cost_loss": (
        "It makes {gross} before costs and loses {net} after them: the costs took all of it.",
        "不扣成本赚 {gross}，扣完反而亏 {net}：利润全交给了成本。",
        "不扣成本賺 {gross}，扣完反而虧 {net}：利潤全交給了成本。",
    ),
    "verify.v.under_hold": (
        "After costs it {net}; just holding the stock {hold}.",
        "扣完成本{net}，同期拿着不动{hold}。",
        "扣完成本{net}，同期拿着不動{hold}。",
    ),
    "verify.v.beat_hold": (
        "After costs it {net}, more than holding the stock, which {hold}.",
        "扣完成本{net}，跑赢了拿着不动（{hold}）。",
        "扣完成本{net}，跑贏了拿着不動（{hold}）。",
    ),
    "verify.w.gain": ("made {x}", "赚 {x}", "賺 {x}"),
    "verify.w.loss": ("lost {x}", "亏 {x}", "虧 {x}"),
    "verify.v.cost_share": (
        "Costs took {share} of what it made before costs.",
        "成本吃掉了毛利的 {share}。",
        "成本吃掉了毛利的 {share}。",
    ),
    "verify.v.fragile": (
        "Without its best {k} trades it would have {without}.",
        "去掉最赚的 {k} 笔，结果是 {without}。",
        "去掉最賺的 {k} 筆，結果是 {without}。",
    ),
    "verify.v.multi": (
        "Of {n} stocks, {beat} beat holding after costs and {pos} made money. Median {net}; holding {hold}.",
        "{n} 只股票里，扣完成本跑赢拿着不动的有 {beat} 只，赚钱的有 {pos} 只。中位数 {net}，拿着不动 {hold}。",
        "{n} 隻股票裡，扣完成本跑贏拿着不動的有 {beat} 隻，賺錢的有 {pos} 隻。中位數 {net}，拿着不動 {hold}。",
    ),
    "verify.v.no_trades": (
        "It never traded: no signal could buy a board lot with this ticket.",
        "一笔都没成交：这个本金下，没有一个信号买得起一手。",
        "一筆都沒成交：這個本金下，沒有一個信號買得起一手。",
    ),
    "verify.s.costs": ("Where the money went", "成本去哪了", "成本去哪了"),
    "verify.c.of_ticket": ("of ticket", "占本金", "佔本金"),
    "verify.c.stamp": (
        "Stamp duty (government, 0.1% each side)",
        "印花税（政府收，买卖各 0.1%）",
        "印花稅（政府收，買賣各 0.1%）",
    ),
    "verify.c.other": (
        "Exchange, SFC, AFRC and settlement fees",
        "交易所、证监会、会财局、结算费",
        "交易所、證監會、會財局、結算費",
    ),
    "verify.c.broker": ("Commission and platform fee", "佣金和平台费", "佣金和平台費"),
    "verify.c.slippage": (
        "Slippage ({ticks} tick each side)",
        "滑点（买卖各 {ticks} 个价位）",
        "滑點（買賣各 {ticks} 個價位）",
    ),
    "verify.c.total": ("Total", "合计", "合計"),
    "verify.c.per_year": ("about {pct} a year", "每年约 {pct}", "每年約 {pct}"),
    "verify.s.trades": ("Per trade", "每笔交易", "每筆交易"),
    "verify.t.count": (
        "{n} round trips, {per_year} a year · holding {exposure} of the time",
        "{n} 个来回，每年 {per_year} 个 · {exposure} 的时间有持仓",
        "{n} 個來回，每年 {per_year} 個 · {exposure} 的時間有持倉",
    ),
    "verify.t.per100": (
        "For every {unit} bought and sold",
        "每买卖 {unit} 股票",
        "每買賣 {unit} 股票",
    ),
    "verify.t.edge": ("caught", "毛赚", "毛賺"),
    "verify.t.cost": ("costs", "成本", "成本"),
    "verify.t.kept": ("kept", "净剩", "淨剩"),
    "verify.lot": ("1 lot = {n} shares ≈ {value}", "一手 {n} 股 ≈ {value}", "一手 {n} 股 ≈ {value}"),
    "verify.y.beat": ("beat", "跑赢", "跑贏"),
    "verify.s.tickets": ("Same strategy, other tickets", "换个本金", "換個本金"),
    "verify.tk.short": (
        "* some signals could not afford one board lot",
        "* 有信号买不起一手",
        "* 有信號買不起一手",
    ),
    "verify.tk.none": ("can't buy", "买不起", "買不起"),
    "verify.s.years": ("Year by year", "逐年", "逐年"),
    "verify.y.strategy": ("Strategy", "策略", "策略"),
    "verify.y.partial": ("part year", "不满一年", "不滿一年"),
    "verify.s.robust": ("How far to trust it", "可信度", "可信度"),
    "verify.r.without_top": ("Without the best {k} trades", "去掉最赚的 {k} 笔", "去掉最賺的 {k} 筆"),
    "verify.r.years_beat": ("Years it beat holding", "跑赢持有的年份", "跑贏持有的年份"),
    "verify.r.drawdown": ("Deepest fall", "最大回撤", "最大回撤"),
    "verify.r.drawdown_v": ("{s} (holding {h})", "{s}（持有 {h}）", "{s}（持有 {h}）"),
    "verify.r.lookahead": ("Future-data check", "未来函数检查", "未來函數檢查"),
    "verify.r.lookahead_ok": (
        "passed: cutting off later bars changes no past signal",
        "通过：截掉后面的 K 线，之前的信号不变",
        "通過：截掉後面的 K 線，之前的信號不變",
    ),
    "verify.r.lookahead_bad": ("FAILED: {detail}", "没通过：{detail}", "沒通過：{detail}"),
    "verify.r.variants": ("Parameter sets tried here", "这些股票上试过的参数", "這些股票上試過的參數"),
    "verify.r.variants_v": ("{n}", "{n} 组", "{n} 組"),
    "verify.r.variants_warn": (
        "the best of many tries is partly luck",
        "试得越多，最好那组越可能是运气",
        "試得越多，最好那組越可能是運氣",
    ),
    "verify.r.capacity": ("Ticket vs daily turnover", "本金占日成交额", "本金佔日成交額"),
    "verify.r.capacity_warn": (
        "large enough to move the price; slippage is understated",
        "大到会推动价格，滑点被低估了",
        "大到會推動價格，滑點被低估了",
    ),
    "verify.s.stocks": ("Stock by stock", "逐只", "逐隻"),
    "verify.k.stock": ("Stock", "股票", "股票"),
    "verify.k.per_year": ("Trades/yr", "每年笔数", "每年筆數"),
    "verify.k.costs": ("Costs", "成本", "成本"),
    "verify.foot": (
        "Signals at the close fill at the next open; everything is sold on the last day; dividends are paid in cash. Data: {source}.",
        "收盘出信号，下一根开盘成交；最后一天全部卖出；分红按现金入账。数据：{source}。",
        "收盤出信號，下一根開盤成交；最後一天全部賣出；分紅按現金入賬。數據：{source}。",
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
    "verify.error": ("error: ", "出错：", "出錯："),
    "verify.hk_only": (
        "verify covers Hong Kong stocks for now; not {symbols}.",
        "verify 目前只支持港股，{symbols} 不行。",
        "verify 目前只支援港股，{symbols} 不行。",
    ),
    "verify.more": ("All numbers: --json", "完整数据：加 --json", "完整數據：加 --json"),
}
