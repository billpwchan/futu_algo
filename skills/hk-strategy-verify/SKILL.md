---
name: hk-strategy-verify
description: Check what a trading strategy keeps on Hong Kong stocks after stamp duty, exchange fees, broker fees and slippage, beside simply holding the same stocks. Use when someone asks whether a strategy, indicator or 通达信/富途/同花顺 formula works on 港股 (HK stocks such as 00700 腾讯, 09988 阿里, 03690 美团), wants a 港股回测 with real costs (印花税、佣金、平台费、滑点), wants to check a strategy an AI wrote before trading it, or asks how much HK trading costs eat. Runs the futu-algo CLI on public data; no broker account needed.
license: Apache-2.0
compatibility: Needs Python 3.11+ with uv (uvx) or pip, and internet access to East Money, Tencent or Yahoo Finance for daily bars.
---

# Verify a strategy on Hong Kong stocks, after costs

Hong Kong charges 0.1% stamp duty on both the buy and the sell, plus exchange fees, broker fees and the spread. A strategy that trades often can look good before costs and lose after them, or keep less than holding the stock did. `futu-algo verify` shows that as an itemised statement: before costs, each cost taken in turn, after costs, and just holding, on public daily data with board lots and next-open fills.

## Run it

```bash
uvx futu-algo verify "<formula or built-in name>" 00700 09988
```

If `uvx` is missing: `pip install futu-algo`, then `futu-algo verify ...`.

- Stocks: `700`, `00700`, `0700.HK` and `HK.00700` all work. Hong Kong only.
- Strategy: formula text in quotes, a path to a formula file, `-` for stdin, or a built-in: `macd`, `kdj`, `rsi`, `ma_cross`, `ema_ribbon`, `boll`, `donchian`.
- `--universe hsi` instead of stock codes: every Hang Seng Index member while it was in the index (stocks that were later removed or delisted included), last ten full years, figures a year. Use this before claiming a strategy works in general: a few hand-picked stocks are survivorship-biased.
- `--json` prints every number; read it instead of parsing the table. `--detail` adds year by year and the fee schedule. `--card` saves a share image for one stock.
- Terms: `--ticket 100000` (HKD per stock, default), `--start/--end YYYY-MM-DD` (default ten years), `--plan futu` (Futu HK fixed plan, default) or `--plan statutory` (no broker fees), `--commission PCT --min-commission HKD --platform-fee HKD` for another broker, `--slippage-ticks 1`.
- `--lang zh-Hans|zh-Hant|en` follows the user's language.
- The first run downloads daily bars (about 8 s per new stock); later runs use the cache. `--offline` uses the cache only.

## Formulas

通达信 / 富途 syntax, one statement per line, `;` at the end:

```
N:=5; M:=20;
BUY: CROSS(MA(C,N), MA(C,M));
SELL: CROSS(MA(C,M), MA(C,N));
```

- Signals: `BUY`/`SELL` lines (also 买入/卖出, ENTERLONG/EXITLONG), or one `XG` (选股) line that means "hold while true". A formula with only `BUY` needs `--hold N` (sell N bars later).
- `N:=5` makes a parameter; override it with `-p N=8`.
- Data: `C O H L V AMOUNT` (and 收盘价 etc.), `DATE YEAR MONTH DAY WEEKDAY`.
- Functions: `MA EMA SMA WMA DMA EXPMA MEMA REF HHV LLV HHVBARS LLVBARS SUM COUNT CROSS LONGCROSS EVERY EXIST BARSLAST BARSSINCE BARSCOUNT FILTER IF IFF IFN MAX MIN ABS STD STDP VAR AVEDEV SLOPE FORCAST BETWEEN RANGE UPNDAY DOWNNDAY NDAY NOT ROUND SQRT LN LOG EXP POW SIGN MOD`.
- Refused on purpose: functions that read later bars (`ZIG PEAK TROUGH BACKSET REFX XMA FILTERX ...`) because a backtest using them is fiction, and fundamentals or tick data a daily K-line does not carry (`FINANCE CAPITAL WINNER COST HSL ...`). Rewrite without them; do not fake them.
- Drawing calls (`DRAWTEXT STICKLINE ...`) are ignored.

The tool also cuts off later bars and checks that no earlier signal changes; if it does, the statement says the formula uses future data and the result is void.

## Report it honestly

1. Lead with the statement's own judgment line and the three numbers that matter: after costs, just holding, and what costs took. Quote after-costs figures, never before-costs ones, as the result.
2. Give the reason in one line: the per-round-trip line (gain before costs vs cost per trip) explains most outcomes. In Hong Kong one round trip costs about 0.3% to 0.6% of the ticket on the Futu plan, more on small tickets, before slippage.
3. Repeat every caution the statement prints, in particular:
   - parameter sets already tried on these stocks: the best of many is partly luck;
   - the ticket being a large share of daily turnover: slippage is understated;
   - a result that depends on its best few trades.
4. Do not tune parameters on the same stocks and present the best set. If the user wants tuning, pick on one period and show the result on a later period (`--start/--end`) or on `--universe hsi`.
5. A strategy that does not beat holding after costs is the common, honest outcome. Say so plainly; do not hunt for a variant that does.
6. Never place orders. Running a verified strategy on a Futu paper account is a separate, user-driven step (`futu-algo web`, the Run view, which needs Futu OpenD).

## Example

User: 帮我写一个港股的 MACD 金叉策略，看看在腾讯上能不能赚钱

```bash
uvx futu-algo verify "DIF:=EMA(C,12)-EMA(C,26); DEA:=EMA(DIF,9); BUY: CROSS(DIF,DEA); SELL: CROSS(DEA,DIF);" 00700 --lang zh-Hans --json
```

Then answer from the JSON: after costs vs just holding, the costs split (stamp duty is usually the largest), round trips per year, and the cautions; offer `--universe hsi` to see whether it holds beyond Tencent.

More: https://github.com/billpwchan/futu_algo
