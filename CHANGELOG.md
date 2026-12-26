# Changelog

## Unreleased

- The front page says what this year's trades did against doing nothing from memory: up to three trades, at the prices you remember,
  and at once one number, the move that cost most, and a picture to send. Nothing is looked up, stored or uploaded. A statement still gives the exact sum.
- In December and January the page opens on it, otherwise on the question about the next trade. `#year` and `#ask` lead to either.

## 4.3.1 (2026-12)

- [AI traders in public, 2026](docs/ai-traders-2026.md): of 1,076 projects, nine let us check what an AI did with US stocks. In one of them three
  AIs picked ten stocks a night while they had to, and next to none once they were told to pass when in doubt. `scripts/ai_year.py` works out the figures from the records.
- In the race a player's own sentence now comes last, after the market data. Filings and company names can no longer look like one: each is always a single line.
- The README is less than half as long. What it said in detail is in the documents, which also say how to keep the paper account running on a server.
- The board tries again when a connection drops. Code and texts that nothing used are gone.

## 4.3.0 (2026-12)

The race is open: anybody can play, by hand, with a sentence, or from a fork that plays every day.

- On [the race's page](https://billpwchan.github.io/futu_algo/race/) a visitor sells a stock by pressing it, buys another, and is on the chart after the next
  close. Or they write how to trade, and a model of their choice decides on their own OpenRouter account. The record stays in the browser.
- [Fork the repository](race/README.md) and GitHub plays your turn every day, with your key for one of twelve providers, or with your own
  `trade(portfolio, market, news)`. The orders are public on the branch `player` of the fork, and count by the time GitHub logged.
- The standing shows how far luck alone gets as many players as there are, and how many of a player's own darts did as well.
- `futu-algo race "claude -p" --public` enters from your own computer. `futu-algo race deepseek` takes a key, `futu-algo race my_rule.py` a function,
  `--words` adds your instructions, and `--again` answers once more.
- The workflows that need this repository's data no longer run in forks.

## 4.2.0 (2026-12)

The race: AI models trade the same US stocks against an agent that never touches them.

- [The race's page](https://billpwchan.github.io/futu_algo/race/) has the standing, tonight's orders and the reason for each. They are
  public on the [`race` branch](https://github.com/billpwchan/futu_algo/tree/race) before New York opens. They fill at the close, or on a Futu US paper account minutes before it.
- `futu-algo race "claude -p"` enters a model of your own: any command that reads a question and prints an answer. Its record stays
  on your computer.
- `python -m futu_algo.race.standing` works out the standing again from the public record. [The rules](docs/race.md).
- The price tables have the last close within hours again. Yahoo leaves it out of the daily series for many stocks at first, and the
  day before an ex-date came out too low when it had to be put back.

## 4.1.0 (2026-12)

Doing nothing was too easy an opponent: in a rising market almost any purchase beats it. Now there are three.

- `futu-algo score` compares the ideas with doing nothing, with the same money in the index, and with **a dart**: random stocks that swing about as
  much, bought and sold on the same days with the same money. It says how many darts in 100 did at least as well, and *too early*
  when there is not enough to tell.
- `futu-algo score trades.csv` does the same for a broker's export or a bot's log. Nothing has to be hooked into the bot.
- [AI traders against a dart](docs/ai-traders.md): seven public AI trading logs, scored.
- The average idea against the index after 1, 4, 13 and 26 weeks, and purchases apart from sales.
- An idea counts from the first close after it was asked about. In 4.0 it counted at the last close before, so an agent that asked during
  the day, after the news, was given yesterday's price; and a limit price counted as if it had been filled.
- The book has the time of every idea, and `score` names lines that were changed or follow one that was removed. Books from 4.0 are read as
  they are and get the new columns with the next idea.
- A stock that has left the market since counts if a file of trades bought and sold it in full. A stock that moved over fivefold in a week is named.
- `ask` refuses a stock that has stopped trading, and says so when a sale would be short.

## 4.0.0 (2026-12)

The project is now **Do Nothing**, a trading agent that does nothing. Its strategy is `return portfolio`,
and the rest keeps score of everyone else.

- `futu-algo ask sell 100 NVDA` answers an idea before it becomes a trade: do nothing, what stocks did in
  the 13 weeks after a move like this one, and what the trade costs. The idea is written down in
  `~/.do-nothing.csv` under the name of whoever had it.
- `futu-algo score` says what the ideas would have made against leaving them alone, by name, with
  dividends, splits and fees. It is the arithmetic of the review.
- [The site](https://billpwchan.github.io/futu_algo/) opens on the same question. The review of last
  year's trades is right below it and works as before.
- A `do-nothing` Agent Skill has an AI agent ask before it trades and pass the answer on.
- [Method and record](docs/do-nothing.md): Do Nothing against ten common rules, 2023 to 2026, losses included.
- `verify`, `review`, `board` and the console keep their commands and options.

### Fixed

- Dividends of stocks and funds that pay every month or every week (O, TLT, JEPI, SGOV and others) are complete again. The tables for 2024, 2025 and most of 2026 had none of them and 2023 lacked a few, so a sale of one looked too good and a purchase too bad. The builder now refuses to write a year in which known monthly payers fall short, and leaves out a session that is still open.
- A price table built while New York trades has the closes of the day before, which Yahoo leaves empty at that hour, and one built late keeps no Hong Kong closes of another day. Without the last session's closes nothing is written.
- Hong Kong stocks that have been halted for weeks or years looked as if they had just traded, because Yahoo repeats their last price on the newest day. The review says again that it uses an old price.
- The review tells mainland Chinese stocks apart: 000001 is no longer taken for the Hong Kong stock 00001 on the page, a file with nothing but A-shares says that there are prices for US and Hong Kong stocks only, and the 买卖标志 column of mainland brokers is read.
- On the page, a file whose trades all came from last year's options says so instead of "cannot be read".

## 3.1.0 (2026-12)

Did your trading beat doing nothing? 3.1 asks of your own trades what `verify` asks of a strategy.

### Review a year of your trades

- [The site](https://billpwchan.github.io/futu_algo/) opens on the review. Drop in a Futu
  yearly statement, an IBKR activity statement, or the fills exported from Futu, moomoo or any other
  broker, or paste the rows from a spreadsheet. Every trade is priced again at the end of the year,
  with dividends, splits and fees; the scores add up exactly to the account minus the same account
  with none of the trades.
- It shows the difference week by week, each trade on one line, each stock's year with the purchases
  and sales on it, what was sold too early and what was sold in time, returns beside doing nothing,
  the S&P 500 and the Hang Seng, how long positions were held, and the fees with Hong Kong stamp duty
  on its own. The share image leaves amounts out unless you turn them on.
- What changes the total stands right under it: a price that cannot be right and is left out, a stock
  without a market price, an option the file does not show ending, rows that could not be read or
  repeat another, dates that could be read two ways.
- Options held since the year before belong to doing nothing: when one is exercised or assigned, the
  shares are in both accounts and are not scored. A contract follows its stock through a split.
- The review is written twice, in JavaScript and in Python. The tests hold both to each other, to
  cases worked out by hand, and to invented accounts lived through day by day beside a twin that
  makes no trades.
- The file is read in the page and never uploaded. Prices are one file a year with 10,000 to 16,000 US and
  Hong Kong stocks, rebuilt after every US close, so the request says nothing about the holdings.
- `futu-algo review FILE` prints the same statement in a terminal, with `--json` and `--detail`;
  `--opend` reads the year's fills from a running Futu OpenD, read-only.
- The `trade-review` Agent Skill turns whatever file someone has into a review and reports it as it is.

### Moved

- The strategy board is now at [/board/](https://billpwchan.github.io/futu_algo/board/). The trading
  bill at `/bill/` leads to the review, which reads the same exports and more.
- The README is in English, with [Chinese](README.zh-CN.md) beside it; the details of `verify`, the
  console and paper trading are in [docs](docs).

## 3.0.1 (2026-12)

- The PyPI page shows the README's images, and its links lead to the files in the repository
  instead of to missing pages on pypi.org.

## 3.0.0 (2026-12)

futu_algo now starts from one question: what does a strategy keep on Hong Kong stocks after
stamp duty, fees and slippage, and does that beat just holding? The backtester, the live engine
and the Futu integration are unchanged underneath; everything a user sees is new.

### Verify, with no account

- `futu-algo verify "<formula>" 00700` (or a built-in strategy) prints the statement: before
  costs, stamp duty, exchange fees, broker, slippage, after costs, and just holding on the same
  scale, then the round trips, the result without the best trades, the years that beat holding
  and the drawdown. `--card` saves it as an image; `--detail` adds each year; `--json` gives all
  of it.
- TDX/Futu formulas run as written. Functions that read the future and data a daily bar does not
  have are refused with the line that uses them.
- Daily bars come from East Money (Tencent, then Yahoo, as fallbacks; Tencent keeps delisted
  stocks and the traded prices Yahoo restates), with dividends, splits and in-specie
  distributions recovered from the adjusted series: orders trade raw prices, holders receive the
  dividends. Board lots and names come from the HKEX securities list.
- Every fee is dated: the 0.13% stamp duty of 2021-08 to 2023-11, the 2023 trading fee change,
  the AFRC levy from 2022 and the 2025 settlement fee all apply on the days they applied.

### The Hang Seng Index as it was

- `futu-algo verify <strategy> --universe hsi` runs on every stock in the index over the last ten
  full years, each only while it was a member and sold on its last day in it, delisted names
  included. The membership file (`verify/universes/hsi.csv`, 113 stocks since 2015) is checked
  against every quarterly review. Results are pooled by time into annual rates, with the members
  that have no data named.
- The bars for all members are published as one archive on the `data` release and rebuilt monthly
  by the `Data` workflow, so a study is one download.

### The strategy board

- `board/` holds the shared terms and one YAML file per strategy. A pull request that adds one
  gets its full statement in the check summary; on master the `Pages` workflow reruns every entry
  on the published data and deploys the ranking. It starts with the seven built-ins, six classic formulas and three
  formulas written by Claude and entered unedited.
- `futu-algo board` runs it locally.

### The site

- [billpwchan.github.io/futu_algo](https://billpwchan.github.io/futu_algo/): the board, ranked by
  what each strategy keeps a year after costs beside holding, with each entry's statement.
- A Hong Kong trading bill: drop in a fills export from Futu (Chinese or English interface) and
  see what a year of trading paid in stamp duty, exchange fees and broker fees, and what the
  round trips closed kept after them. The file is read in the browser and never uploaded.

### For AI agents

- A Skill, `hk-strategy-verify`, makes Claude Code, Codex and Cursor run verify before they claim a
  strategy makes money, and report the statement as it is. Install it with
  `/plugin marketplace add billpwchan/futu_algo` or `npx skills add billpwchan/futu_algo`.

### The console

- The nine-page console is replaced by two views in the statement's language: **Verify** (no
  account; formula or strategy, stocks, ticket, period and fee plan, with the share image and the
  matching command) and **Run** (the same statement for the strategy on the Futu paper account,
  from the engine's own fills, with holdings, fills and engine controls). Paper and ink themes,
  simplified and traditional Chinese and English, down to phone width.
- The endpoints of the removed pages are gone. Geist and the chart library are no longer bundled;
  figures are set in D-DIN.

### Fixed

- Half-cent regulatory fees round up, as HKEX charges them.
- A formula's working variable named like a signal (`HOLD:=...`) is no longer read as one when the
  formula has `BUY`/`SELL` output lines.
- Small percentages in charts show their value (−0.04%) instead of 0%.
- A stock whose prices start after its first day in a study window (Hong Kong reuses codes) is
  counted as missing instead of being dropped without a word.

## 2.1.0 (2026-10)

A redesign of the web console. The API is unchanged.

- New visual system: dark-first with a matching light theme, self-hosted Geist and Geist Mono
  fonts with tabular figures in tables, one accent colour for controls and a chart palette checked
  for colour-vision deficiency in both themes. Red-up/green-down still applies everywhere.
- New shell: grouped navigation, an engine status card, an HK session timeline with the time to
  the close, a command palette (Ctrl/⌘+K) for pages, symbols and engine actions, and keyboard
  shortcuts (G then a letter, T for the theme, ? for help).
- Dashboard: equity as the headline figure with today's P/L, the intraday curve shaded against
  the day's starting equity, an allocation breakdown, position weights and an activity timeline.
- Watchlist: quote board with session change, intraday sparklines, warm-up progress and summary
  figures (breadth, decisions today).
- Chart: a full-height workspace with timeframe switcher, quote panel, strategy parameters and the
  engine's decisions.
- Backtest: strategy cards and a stepped form with a sticky run bar; saved runs as a list; the
  report is now a tear sheet with headline metrics, equity against starting capital, a trade
  return histogram and a trades CSV export.
- Orders, Screener, Data, Settings and Logs restyled, with order statistics, filter tokens, a quota
  meter, theme previews and level-coded logs.
- Fixed: toasts for events already in the stream backlog were shown again on page load when the
  engine clock differed from the browser clock (demo mode).

## 2.0.0 (2026-10)

A full rewrite as the installable package `futu_algo` (`pip install -e .`, command
`futu-algo`). The 1.x code (`main.py`, `main_backend.py`, `engines/`, `strategies/`,
`filters/`, the PySide6 GUI, `config.ini`, the committed `data/` folder) is removed; it remains
in the git history at `a0ba0fd`. Nothing is backwards compatible: configuration moved from
`config.ini` + `stock_strategy_map.yml` to one YAML file (`futu-algo init` writes a commented
one).

### Why 1.x was replaced

Each item below was reproduced against futu-api 10.11 and pandas 3.0 before the rewrite.

**It no longer ran.** futu-api 10.3 (2026-04) removed `OpenHKTradeContext`; every entry point
imports `engines/__init__.py`, which imports it, so the CLI, the GUI and the tests all failed with
`ImportError`. `requirements.txt` did not pin futu-api, so any fresh install hit this.

**Live trading could open positions but not close them.** `OrderEngine.place_sell_order`
compared the whole positions DataFrame with `0` and raised `TypeError` whenever a position was
held. The trading loop called it synchronously, so the first sell signal crashed the process and
left the position open. `is_valid_quantity` called a non-existent `logger.err` on its error path.

**Other live-loop defects.** The loop busy-polled `get_cur_kline` without sleeping and unlocked
the trade account on every iteration; it checked trading hours once at start-up and never
handled the lunch break or the close; it subscribed only the first 150 symbols but iterated all
of them; it always bought exactly one board lot (`LotSizeMultiplier` and `MaxPercPerAsset` were
read only by the backtester); there was no persistent state, no reconciliation with the broker,
no risk limit and no notification of fills.

**Strategies.** `EMA_Ribbon` compared a bar with itself (`A > B and A <= B`) and could never
trade. MACD, KDJ and RSI were correct: replaying 2022-04-13 one-minute bars, their signals
match the 2.0 implementations (MACD 11/11 buys and sells, KDJ 4/4 and 5/5, RSI 19/19 and 13/14).

**Backtester.** It used `DataFrame.append` (removed in pandas 2.0), passed date strings to
`.strftime`, wrote a hard-coded `HK.01997` debug CSV and used fixed 2019-2021 dates, so it could
not run.

**Screener.** With `--market HK CHINA` it tested the whole `args.market` list instead of the
current market, so the HK result was overwritten by the A-share result, the second iteration
screened US stocks, and the email went out twice; without `--market` it crashed. The "top 30
HSI constituents" came from scraping a Yahoo page that no longer has the table (the HSI has 93
constituents since May 2026 anyway).

**Configuration and engineering.** The config was read at import time and silently fell back to
the template's placeholder account; passwords sat in plain text in `config.ini`; the TuShare
client was created at class definition, so every user needed a TuShare token. The GUI was an
unfinished PyDracula template (about 40,000 generated lines plus 300 icons) whose dependencies
were not declared. The repository shipped a Windows/Python 3.8 TA-Lib wheel that nothing used,
a Windows-only conda environment pinned to Python 3.8 (end of life), and CI that installed
unpinned dependencies on 3.8.

### New in 2.0

- **Package and tooling.** `src/` layout, Python 3.11+, pandas 2.2 or 3, futu-api 10.4+;
  ruff, mypy, pytest (hand-computed fees, accounting invariants, property tests, parity tests)
  and GitHub Actions CI including browser tests.
- **Data.** Parquet cache with coverage tracking; Futu history paging, per-API rate limits and
  a quota guard; adjusted-price consistency re-downloads; session-aware resampling to any
  minute multiple; no caching of bars still in progress.
- **Strategies.** TDX-exact indicator library (`MA`, `EMA`, recursive `SMA`, `KDJ`, `RSI`,
  `MACD`, `DMI`, `BOLL`, `ATR`, `ZIG`, ...), a strategy API with pydantic parameters, a
  look-ahead detector, and `macd`, `kdj`, `rsi`, `ma_cross`, `ema_ribbon` (fixed), `boll`,
  `donchian`. User strategies load from files.
- **Backtesting.** Next-open fills in whole board lots, dated HK statutory costs plus Futu
  broker fees, HKEX tick-table slippage, stop/trailing/take-profit/max-hold exits, portfolio
  and scan modes, benchmark metrics and JSON/CSV reports.
- **Live paper trading.** Event-driven engine on Futu K-line pushes (bars finalised on the next
  push or by the clock at lunch and the close), the same strategy code and entry rules as the
  backtester, target intents turned into tick-rounded limit orders with timeout/re-price,
  reconciliation by polling (paper accounts get no deal pushes), pre-trade risk checks and a
  kill switch, SQLite state that survives restarts, and a local `dry_run` broker.
  `OpenSecTradeContext` with an explicit `security_firm`. REAL trading is gated behind two
  explicit switches.
- **Screener.** Futu server-side filters (price, liquidity, valuation, financials, MA/MACD/KDJ/
  RSI/BOLL patterns, custom indicator comparisons) with no K-line quota, plus optional
  confirmation by a strategy on daily bars.
- **Notifications.** Email (SMTP, STARTTLS/SSL) and Telegram for fills, rejections, errors,
  risk events, daily summaries and screener results.
- **Web console.** Dashboard, watchlist, live charts, backtest runner and report viewer,
  screener, orders, data cache, config editor and event log; token auth and CSRF protection.
- **Demo mode.** `futu-algo web --demo` runs everything against a simulated OpenD and a
  synthetic market, so the console can be explored without a Futu account.

### Dropped

A-share screening via TuShare and Yahoo Finance data (screening now uses Futu's own screener),
the PySide6 desktop GUI (replaced by the web console), the SQLite `DatabaseInterface`
(deprecated in 1.x), and the cx_Freeze Windows build.
