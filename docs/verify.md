# Verifying a strategy

[中文](verify.zh-CN.md)

Buying and selling HK$100,000 of Tencent on Futu costs HK$315 in stamp duty, exchange fees and
broker fees: 0.32% a round trip before slippage. A strategy that trades twenty or thirty times a
year pays 6–10% a year in costs alone. Most backtests leave these out or fold them into one
commission rate. futu_algo charges each one on the schedule in force that day and compares the
result with holding the same stock over the same days.

## One command

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700 --lang en
```

No broker account and no OpenD. Daily bars come from East Money (Tencent, then Yahoo, where it has none), with
dividends, splits and in-specie distributions: orders trade the prices of the day and holders
receive the dividends. Formulas are written as in TDX or Futu; a function that reads the future
(`ZIG`, `BACKSET`, ...) or data a daily bar does not have is refused with its line number.

| Option | What it does |
|:--|:--|
| `macd`, `kdj`, `rsi`, `ma_cross`, `ema_ribbon`, `boll`, `donchian` | A built-in strategy in place of a formula; `-p fast_period=10` changes a parameter |
| `--universe hsi` | In place of stock codes: the Hang Seng Index as it was (below) |
| `--start 2019-01-01 --end 2024-12-31` | The period; the last ten years by default |
| `--ticket 50000` | Money in, HK$100,000 by default |
| `--plan statutory` | Statutory charges only, no broker; `--commission 0.03 --min-commission 3 --platform-fee 15` for another broker |
| `--hold 20` | Sell N days after buying, for a formula with only BUY |
| `--card` | Save a share image |
| `--detail` | Year by year, other amounts of money, and the fee schedule |
| `--json` | Every number |

Without [uv](https://docs.astral.sh/uv/): `pip install futu-algo`, then `futu-algo verify ...`.

## The Hang Seng Index as it was

```bash
uvx futu-algo verify macd --universe hsi
```

Backtesting today's index members over ten years assumes you knew which ones would stay.
`--universe hsi` trades each stock only while it was in the index and sells it on its last day
there, delisted names included (Hang Seng Bank, Li & Fung, Belle, ...). The membership file,
[`hsi.csv`](../src/futu_algo/verify/universes/hsi.csv), lists 113 stocks since 2015 and is checked
against every quarterly review. Each window runs on its own and the results are pooled by time
into annual rates; members without data are named with their share.

## The strategy board

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/site-board-dark.png">
    <img src="images/site-board.png" alt="The strategy board: Hang Seng Index members as they were, 2016–2025; one of sixteen strategies beats just holding after costs">
  </picture>

[billpwchan.github.io/futu_algo](https://billpwchan.github.io/futu_algo/board/) ranks strategies by what
they keep a year on the index as it was (2016–2025, HK$100,000 a stock, Futu's fixed plan, one
tick of slippage each side), beside just holding. It holds the seven built-ins, six classic
formulas and three formulas Claude wrote when asked for "a TDX formula that makes money in Hong
Kong", entered unedited. Add yours as a YAML file in [`board/strategies`](../board/strategies) and
open a pull request: CI verifies it on the same data and posts the statement in the checks.

As of December 2026, one of the sixteen (KDJ oversold cross, +1.2% a year) beats just holding
(+0.9%) after costs; the Tracker Fund made +4.3% a year. Thirteen make money before costs; for ten
of them, the costs turn it into a loss.
