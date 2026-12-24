# futu_algo

Trading strategies and AI agents for Futu and moomoo users: test a strategy on Hong Kong stocks after costs, run it on your
paper account through OpenAPI, and see whether it beats an agent that does nothing.

```bash
uvx futu-algo web --demo                                   # the trading console, on a simulated account
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700 --lang en
uvx futu-algo ask sell 100 NVDA                            # a second opinion, always the same one
```

[中文](README.zh-CN.md) · [Futu paper trading](docs/paper-trading.md) · [The AI race](docs/race.md) · [Test a strategy](docs/verify.md) · [Six AI traders against a dart](docs/ai-traders.md) · [Your own year](#your-turn) · [Changelog](CHANGELOG.md)

## Do Nothing

**A trading agent that does nothing.** Its whole strategy:

```python
def trade(portfolio, market=None, news=None):
    return portfolio
```

Everything else here is scored against it. Anyone who trades, person or program, should have to beat three opponents
that know nothing: one does nothing, one buys the index, one throws darts.

### [Ask it in the browser](https://billpwchan.github.io/futu_algo/)

<a href="https://billpwchan.github.io/futu_algo/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/ask-dark.png">
    <img src="docs/images/ask.png" alt="I am about to sell NVDA. Do nothing. Of the US stocks that fell more than 30% in 13 weeks, 43% beat cash over the next 13 and 38% beat the S&amp;P 500.">
  </picture>
</a>

## The race

Everybody starts from the same ten US stocks as Do Nothing and may trade them every day. Orders are public before New York opens and fill
at the close. The grey ground is as far as luck alone gets that many players.

<a href="https://billpwchan.github.io/futu_algo/race/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://billpwchan.github.io/futu_algo/race/data/standing-en-dark.svg">
    <img src="https://billpwchan.github.io/futu_algo/race/data/standing-en.svg" alt="How far each player is ahead of doing nothing, at the last close.">
  </picture>
</a>

- **By hand:** press a stock on [the page](https://billpwchan.github.io/futu_algo/race/) to sell it, and buy another. No account needed; your line joins the chart at the next close.
- **With a sentence:** write how you would trade, choose a model there, and it decides at once.
- **Every day by itself:** [fork this repository](race/README.md). GitHub plays your turn with your model's key, which can be a free one, or with your
  `trade.py`, which needs none. Your name is in the public standing, and the two forks that lead are in the picture above.

This is the rehearsal. The season of 2027 starts from the close of 31 December 2026. [The rules](docs/race.md)

## AI traders against a dart

[AI-Trader](https://github.com/HKUDS/AI-Trader) gave six models US$10,000 each for the Nasdaq-100 and published every
order. The same days and the same money on random stocks make a dart.

<a href="docs/ai-traders.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/darts-dark.png">
    <img src="docs/images/darts.png" alt="Darts in 100 that did at least as well. As logged: MiniMax-M2 1, DeepSeek V3.1 2, Claude 3.7 Sonnet 14, GPT-5 15, Gemini 2.5 Flash 24, Qwen3 Max 35. Copied from the day the log was public: 6, 47, 26, 27, 8, 19.">
  </picture>
</a>

As logged, two of them look like very good traders: one or two darts in a hundred did as well. But three weeks of orders
were already in the first commit, and from outside nobody can tell those from a replay. Copy each log from the day it was public, and
no model gets down to 5 in 100. Those two weeks are too short to call anyone good or bad.

In another [experiment](https://github.com/LuckyOne7777/LLM-Trading-Lab), ChatGPT ran US$100 of small companies for six
months, and every trade is public. This is what `score` makes of the log, with three repeated lines taken out:

```text
$ uvx futu-algo score chatgpt.csv

Do Nothing is ahead by US$17.
The same money in the index is ahead of them by US$27.
71 trades since 30 Jun 2025. At the prices of 21 Dec 2026, 31 are ahead of
doing nothing and 33 of the index.

            trades   against nothing   against the index   a dart does as well
  chatgpt       71            −US$17              −US$27             89 in 100
    buys        35           −US$183             −US$280             71 in 100
    sells       36           +US$166             +US$253             36 in 100

  the average trade against the index, after      1w      4w      13w      26w
  chatgpt                                      +1.6%   +1.2%    +0.7%    −0.9%
    buys                                       +2.4%   −0.4%    −9.3%   −12.3%
    sells                                      +0.8%   +2.9%   +10.4%   +10.2%

The index is the same money in the S&P 500 or the Hang Seng from the same
day. A dart is the same days and the same money on random stocks that swung
about as much. If it does as well more than 5 times in 100, luck is enough
to explain the result. That takes ten stocks and four weeks to say.
```

Any broker's export will do, or a CSV with date, side, symbol, quantity and price.
[The numbers, the caveats, and how to add your agent](docs/ai-traders.md).

## Ask before you trade

```bash
uvx futu-algo ask sell 100 NVDA
```

```text
Do Nothing says: do nothing.

  You          sell 100 NVDA at 141.44, US$14,144
  Do Nothing   keep the 100 NVDA

NVDA is down 36% in 13 weeks. Of the US stocks that fell more than 30% in 13
weeks, 43% beat cash over the next 13 and 38% beat the S&P 500 (2,307 cases
since 2023).
The first of the two ran from 8% in the worst quarter to 64% in the best.
The trade costs US$2.58 in fees.

Written down as idea 1 in ~/.do-nothing.csv. It counts from the next close.
To see who was right, later: futu-algo score
```

US and Hong Kong stocks and ETFs, by code. The advice does not depend on the numbers.

Somebody asks you whether to sell? Send them the answer:
[billpwchan.github.io/futu_algo/?sell=NVDA](https://billpwchan.github.io/futu_algo/?sell=NVDA)

Every idea counts from the first close after it was written down, whatever price it was had at. A few weeks on,
`uvx futu-algo score` says who was right: against doing nothing, against the index and against a dart, by whoever had
the idea.

The book is a CSV file on your machine. Nothing is sent anywhere: prices come as one file for the
whole market.

## Put it beside your agent

An AI that trades, or tells you what to trade, will show you a profit whenever the market rose. Do Nothing is
the control group. With this [Agent Skill](https://agentskills.io) an agent asks it before every
order, passes the answer on, and every idea is scored under the name of whoever had it. It never
blocks an order and never places one.

```bash
npx skills add billpwchan/futu_algo                                  # Codex, Cursor and others
/plugin install do-nothing --marketplace billpwchan/futu_algo        # Claude Code
```

In a script or a bot, before the order goes out:

```python
import subprocess
subprocess.run(["uvx", "futu-algo", "ask", "buy", "10", "NVDA", "--by", "my-bot", "--json"])
```

If your agent cannot beat a function that returns its argument, that is worth knowing early.

## Its record

Ten common rules, such as taking profit at +10%, stopping out at −8% or following the 40-week
average, on US and Hong Kong stocks above US$5 or HK$1, each year from 2023. A rule that has
sold holds Treasury bills. The rules pay no fees.

<a href="docs/do-nothing.md#its-record">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/record-dark.png">
    <img src="docs/images/record.png" alt="37 of 74. US stocks: 6 of 7 rules in 2023, 6 of 10 in 2024, 10 of 10 in 2025, 2 of 10 in 2026. Hong Kong stocks: 0 of 7, 4 of 10, 9 of 10, 0 of 10.">
  </picture>
</a>

Exactly half, up to 21 December 2026. By the average gain instead of the share of stocks it is 46 of 74. It loses when
stocks do: the average Hong Kong stock fell 13% in 2023 and 16% in 2026, and the average US stock made 4% in 2026,
about what Treasury bills paid. Costs move the line. On Hang Seng Index members over 2016–2025, after stamp duty,
fees and slippage, it beat 15 of the 16 strategies on the [board](https://billpwchan.github.io/futu_algo/board/).

[Every rule, year by year](docs/do-nothing.md#its-record), and why the numbers still flatter it.

## Your turn

What did your own trades do last year, against doing nothing? Drop a statement from Futu, moomoo, IBKR or any
broker into [the page](https://billpwchan.github.io/futu_algo/#view). The file is read there and never uploaded.

<a href="https://billpwchan.github.io/futu_algo/#view">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/review-dark.png">
    <img src="docs/images/review.png" alt="An example account: 56 trades in 2025 left it HK$338,866 behind doing nothing. It returned 23.2%; untouched it would have returned 55.4%.">
  </picture>
</a>

The account in the picture is invented; the prices are real. It made 23.2% in 2025 and would look
like a good year in any broker's app. Left alone on 1 January, it would have made 55.4%.

Every trade is priced again at the end of the year, with dividends, splits and fees. The scores add up exactly to your
account minus the same account with none of the trades in it. You see which few trades decided the
year, what you sold too early, what you got out of in time, and yourself beside doing nothing, the S&P 500 and
the Hang Seng on the same money.

| Broker | File |
|:--|:--|
| Futu | A finished year: the yearly statement (年度账单, `.xlsx`), in the phone app under Accounts → All → My tax forms. It has your holdings, so the review can show returns |
| Futu, moomoo | This year so far: the filled orders under Accounts → History, exported from the desktop app |
| Interactive Brokers | Activity statement, Annual or Year to Date, English, CSV |
| Any other | A CSV with date, side, symbol, quantity and price ([template](site/samples/template.csv)), or the rows pasted from a spreadsheet |

A file that does not open is worth an [issue](https://github.com/billpwchan/futu_algo/issues/new/choose):
the header row is enough, never the trades.

In a terminal: `uvx futu-algo review statement.xlsx`. `--json` gives every number, `--detail` every
trade. `--opend` reads the year's fills from a running
[Futu OpenD](https://openapi.futunn.com/futu-api-doc/en/), read-only. Without
[uv](https://docs.astral.sh/uv/): `pip install futu-algo`.

The `trade-review` skill lets an agent do the same with whatever file or screenshot you have.
[How a review is worked out](docs/review.md).

## A strategy, before you trade it

`verify` asks the question of a rule: what does it keep on Hong Kong stocks after stamp duty, fees and
slippage, and does that beat holding them?

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700 --lang en
```

<a href="https://billpwchan.github.io/futu_algo/board/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/site-board-dark.png">
    <img src="docs/images/site-board.png" alt="The strategy board: Hang Seng Index members as they were, 2016–2025; one of sixteen strategies beats just holding after costs">
  </picture>
</a>

Sixteen strategies on the Hang Seng Index as it was, delisted members included. One of them beats
just holding. Add yours with a YAML file and a pull request.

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

For education and research. Base rates, reviews and backtests describe the past. Nothing here is
investment advice, including the advice to do nothing.
