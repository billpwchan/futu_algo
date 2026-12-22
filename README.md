# futu_algo

**Did your trading beat doing nothing?** Drop in a year of trades from Futu, moomoo, IBKR or any
broker, and see what each one added or cost.

### [Open it in the browser](https://billpwchan.github.io/futu_algo/)

[中文](README.zh-CN.md) · [How it is worked out](docs/review.md) · [Strategy board](https://billpwchan.github.io/futu_algo/board/) · [Changelog](CHANGELOG.md)

<a href="https://billpwchan.github.io/futu_algo/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/review-dark.png">
    <img src="docs/images/review.png" alt="An example account: 56 trades in 2025 left it HK$338,866 behind doing nothing. It returned 23.2%; untouched it would have returned 55.4%.">
  </picture>
</a>

The account in the picture is invented; the prices are real. It made 23.2% in 2025 and would look
like a good year in any broker's app. Left alone on 1 January, it would have made 55.4%.

Every trade is priced again at the end of the year. A purchase added what the shares went on to
gain; a sale cost it. Dividends, splits and fees are counted, and the scores add up exactly to your
account minus the same account with none of the trades in it.

- **Each trade on one line.** Which few decided the year, and what is left without the worst ones.
- **Each stock's year**, with your purchases and sales on its price.
- **What you sold too early**, and what you got out of in time.
- **You, doing nothing, the S&P 500 and the Hang Seng**, on the same money.
- **Fees**, with Hong Kong stamp duty on its own.
- **A share image** without amounts, unless you turn them on.

The file is read in the page and never uploaded. Prices come as one file a year, the same
for everyone, with 10,000 to 16,000 US and Hong Kong stocks, so even the request says nothing about
what you hold.

## Which file

| Broker | File |
|:--|:--|
| Futu | A finished year: the yearly statement (年度账单, `.xlsx`), in the phone app under Accounts → All → My tax forms. It has your holdings, so the review can show returns |
| Futu, moomoo | This year so far: the filled orders under Accounts → History, exported from the desktop app |
| Interactive Brokers | Activity statement, Annual or Year to Date, English, CSV |
| Any other | A CSV with date, side, symbol, quantity and price ([template](site/samples/template.csv)), or the rows pasted from a spreadsheet |

A file that does not open is worth an [issue](https://github.com/billpwchan/futu_algo/issues/new/choose):
the header row is enough, never the trades.

## In a terminal

```bash
uvx futu-algo review statement.xlsx
```

```text
Futu annual statement · 2025-01-01 → 2025-12-31 · 56 trades

Your trades in 2025 cost you HK$338,866 against doing nothing.
24 of 56 trades beat leaving things as they were.

Round trips that made money   +58,131                                  █████
Round trips that lost money  −288,885              ▐████████████████████████
Bought and still held         −10,118             ▐▏
Sold what you already had     −94,545     ▐███████▎
Fees                           −3,450     ▏
Total                        −338,866     █████████████████████████████

The account over the year
Your account         +23.2%  ███████████████████▊
Doing nothing        +55.4%  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
S&P 500 (VOO)        +18.9%  ━━━━━━━━━━━━━━━━
Tracker Fund 2800    +32.4%  ━━━━━━━━━━━━━━━━━━━━━━━━━━━╸

Sold too early
17 of 28 sales came too early: by 2025-12-31 those shares had made
HK$421,939 more. The other 11 avoided a fall of HK$161,957.
                      quantity   price   since  made more
04-08     sell  NVDA       100   96.60  +93.1%    +69,964
02-19     sell  PLTR       100  111.48  +59.4%    +51,562
01-08     sell  PLTR        50   68.28   +160%    +42,587
```

`--json` gives every number, `--detail` every trade. `--opend` reads the year's fills from a running
[Futu OpenD](https://openapi.futunn.com/futu-api-doc/en/), read-only. Without
[uv](https://docs.astral.sh/uv/): `pip install futu-algo`.

## For AI agents

Two [Agent Skills](https://agentskills.io) work in Claude Code, Codex, Cursor and others.
`trade-review` turns whatever file or screenshot you have into a review and reports it as it is.
`hk-strategy-verify` checks a strategy after costs before the agent says it makes money.

```bash
npx skills add billpwchan/futu_algo                 # Codex, Cursor and others

/plugin marketplace add billpwchan/futu_algo        # Claude Code
/plugin install trade-review@futu-algo
/plugin install hk-strategy-verify@futu-algo
```

## The same test, before you trade

`verify` asks the question of a rule instead of a year: what does a strategy keep on Hong Kong stocks
after stamp duty, fees and slippage, and does that beat holding them?

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700 --lang en
```

[![The strategy board: Hang Seng Index members as they were, 2016–2025; one of sixteen strategies beats just holding after costs](docs/images/site-board.png)](https://billpwchan.github.io/futu_algo/board/)

The [strategy board](https://billpwchan.github.io/futu_algo/board/) runs sixteen strategies on the
Hang Seng Index as it was, delisted members included, over 2016–2025. One of them beats just holding.
Add yours with a YAML file and a pull request.

- [Verifying a strategy](docs/verify.md): formulas, options, the index universe, the board
- [Console and Futu paper trading](docs/paper-trading.md): the web console, OpenD, every command, strategies in Python
- [Architecture](docs/ARCHITECTURE.md)

## Development

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

The review exists twice, in [JavaScript](site/static/review) for the page and in
[Python](src/futu_algo/review) for the terminal, written separately from one specification. The tests
hold both to the same numbers, and to invented accounts simulated day by day beside a twin that makes
no trades. A reader for another broker is the most useful thing to add: see
[CONTRIBUTING](CONTRIBUTING.md).

Built by [Bill Chan](https://github.com/billpwchan). Apache 2.0. Figures are set in
[D-DIN](https://www.datto.com/fonts/d-din) (SIL Open Font License). Not affiliated with Futu, moomoo
or Interactive Brokers.

For education and research. A review is hindsight on one year; backtests and paper trading do not
predict live results. Nothing here is investment advice.
