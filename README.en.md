<a href="https://github.com/billpwchan/billpwchan"><img src="https://raw.githubusercontent.com/billpwchan/billpwchan/output/banner-futu_algo.svg" alt="futu_algo" width="100%"></a>

# futu_algo

**Before you put real money on a Hong Kong stock strategy, see what it keeps after stamp duty,
fees and slippage, and whether that beats just holding.**

[Strategy board](https://billpwchan.github.io/futu_algo/) · [Trading bill](https://billpwchan.github.io/futu_algo/bill/) · [Changelog](CHANGELOG.md) · [中文](README.md)

[![The strategy board: Hang Seng Index members as they were, 2016–2025; one of sixteen strategies beats just holding after costs](docs/images/site-board.png)](https://billpwchan.github.io/futu_algo/)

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

Built-in strategies (`macd`, `kdj`, `rsi`, `ma_cross`, `ema_ribbon`, `boll`, `donchian`) can stand
in for a formula. `--universe hsi` replaces the stock codes with the Hang Seng Index as it was;
`--start`, `--end`, `--ticket`, `--plan`, `--hold`, `--card`, `--detail` and `--json` are listed by
`futu-algo verify --help`.

## The Hang Seng Index as it was

```bash
uvx futu-algo verify macd --universe hsi
```

Backtesting today's index members over ten years assumes you knew which ones would stay.
`--universe hsi` trades each stock only while it was in the index and sells it on its last day
there, delisted names included (Hang Seng Bank, Li & Fung, Belle, ...). The membership file,
[`hsi.csv`](src/futu_algo/verify/universes/hsi.csv), lists 113 stocks since 2015 and is checked
against every quarterly review. Each window runs on its own and the results are pooled by time
into annual rates; members without data are named with their share.

## The strategy board

[billpwchan.github.io/futu_algo](https://billpwchan.github.io/futu_algo/) ranks strategies by what
they keep a year on the index as it was (2016–2025, HK$100,000 a stock, Futu's fixed plan, one
tick of slippage each side), beside just holding. It holds the seven built-ins, six classic
formulas and three formulas Claude wrote when asked for "a TDX formula that makes money in Hong
Kong", entered unedited. Add yours as a YAML file in [`board/strategies`](board/strategies) and
open a pull request: CI verifies it on the same data and posts the statement in the checks.

As of December 2026, one of the sixteen (KDJ oversold cross, +1.2% a year) beats just holding
(+0.9%) after costs; the Tracker Fund made +4.3% a year. Thirteen make money before costs; for ten
of them, the costs turn it into a loss.

## Your own trading bill

[billpwchan.github.io/futu_algo/bill](https://billpwchan.github.io/futu_algo/bill/) reads a fills
export from Futu NiuNiu and shows what a year of trading paid in stamp duty, exchange fees and
broker fees, and what the round trips you closed kept after them. The file is read in the browser
and never uploaded.

## For AI agents

The `hk-strategy-verify` Skill makes Claude Code, Codex and Cursor run verify before claiming a
Hong Kong strategy makes money, and report the statement as it is.

```bash
/plugin marketplace add billpwchan/futu_algo        # Claude Code
/plugin install hk-strategy-verify@futu-algo
npx skills add billpwchan/futu_algo                 # Codex, Cursor and other Agent Skills tools
```

## Console and Futu paper trading

`uvx futu-algo web --demo` opens the console on a simulated OpenD. **Verify** lays out the same
statement for a formula or strategy on any HK stocks with no account; **Run** keeps it for the
strategy on your Futu paper account, from the engine's own fills, with holdings, fills and the
engine controls.

![The console's Verify view: a moving-average cross on Tencent, where costs took 68% of what it made before costs and it trails just holding](docs/images/console-verify.png)

With [Futu OpenD](https://www.futunn.com/download/OpenAPI) running:

```bash
pip install futu-algo
futu-algo init config.yaml
futu-algo check -c config.yaml
futu-algo web -c config.yaml
```

Paper trading (`SIMULATE`) is the supported environment. `REAL` is implemented but needs both
`trading.allow_real: true` and `FUTU_ALGO_ALLOW_REAL=1`. The full command list, configuration and
the Python strategy API are in the [Chinese README](README.md) and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Development

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

Built by [Bill Chan](https://github.com/billpwchan). Apache 2.0. Figures are set in
[D-DIN](https://www.datto.com/fonts/d-din) (SIL Open Font License).

For education and research. Trading stocks involves substantial risk of loss; backtests and paper
trading do not predict live results. Nothing here is investment advice.
