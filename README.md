# futu_algo

Strategies and AI agents for Futu and moomoo accounts. Test one after costs, run it on your paper account through OpenAPI, and see
whether it beats an agent that does nothing.

[中文](README.zh-CN.md) · [The race, live](https://billpwchan.github.io/futu_algo/race/) · [How to enter](race/README.md) · [Futu paper trading](docs/paper-trading.md) · [Changelog](CHANGELOG.md)

<a href="https://billpwchan.github.io/futu_algo/race/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://billpwchan.github.io/futu_algo/race/data/standing-en-dark.svg">
    <img src="https://billpwchan.github.io/futu_algo/race/data/standing-en.svg" alt="How far each player is ahead of doing nothing, at the last close.">
  </picture>
</a>

**Everybody starts from the same ten US stocks. Claude and GPT trade them every day. Do Nothing never does.** Orders are public before New York
opens, and the picture is redrawn after every close. You can play too:

- **By hand.** Press a stock on [the page](https://billpwchan.github.io/futu_algo/race/) to sell it, and buy another. No account needed; your line joins the chart at the next close.
- **With one sentence.** [Fork this repository](race/README.md) and say how to trade. An open model on GitHub's own machine plays your sentence every day: no key, and no computer left on.
- **With your model or your code.** A key for one of twelve providers, your own `trade()`, or `uvx futu-algo race "claude -p" --public`.

This is the rehearsal; the season of 2027 starts from the close of 31 December 2026. [The rules](docs/race.md)

## What you can do with it

| You want to | |
|:--|:--|
| know what a strategy keeps on Hong Kong stocks after stamp duty, fees and slippage | `uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700`<br>[Formulas and options](docs/verify.md) · [sixteen strategies, ranked](https://billpwchan.github.io/futu_algo/board/) |
| run it by itself on your Futu paper account | `uvx futu-algo web --demo` shows the console on a simulated account<br>[OpenD, every command, strategies in Python](docs/paper-trading.md) |
| know whether last year's trades beat doing nothing | Drop a statement from Futu, moomoo, IBKR or any broker into [the page](https://billpwchan.github.io/futu_algo/#view). It is read there and never uploaded<br>[Where to find the file, and how it is worked out](docs/review.md) |
| hear a second opinion before an order | `uvx futu-algo ask sell 100 NVDA`<br>[What it answers](docs/do-nothing.md#ask) · [ask it in the browser](https://billpwchan.github.io/futu_algo/) |
| find out whether a bot, an AI or a friend is good or lucky | `uvx futu-algo score trades.csv`<br>[Three opponents that know nothing](docs/do-nothing.md#score) |
| have your agent ask before it trades | `npx skills add billpwchan/futu_algo`, or in Claude Code `/plugin install do-nothing --marketplace billpwchan/futu_algo`<br>[In a script or a bot](docs/do-nothing.md#put-it-beside-your-agent) |

`uvx` comes with [uv](https://docs.astral.sh/uv/) and installs nothing for good. Without it: `pip install futu-algo`.

## Do Nothing

```python
def trade(portfolio, market=None, news=None):
    return portfolio
```

That is its whole strategy, and everything here is scored against it. An AI that trades will show you a profit whenever the market rose. Do Nothing is
the control group: if your agent cannot beat a function that returns its argument, that is worth knowing early.

It is not always right. Against ten common rules, such as taking profit at +10% or stopping out at −8%, on US and Hong Kong stocks from 2023 to
2026, it was ahead on most stocks in [37 of 74 contests](docs/do-nothing.md#its-record). It loses when stocks do.

## What we have measured

<a href="docs/ai-traders.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/darts-dark.png">
    <img src="docs/images/darts.png" alt="Darts in 100 that did at least as well. As logged: MiniMax-M2 1, DeepSeek V3.1 2, Claude 3.7 Sonnet 14, GPT-5 15, Gemini 2.5 Flash 24, Qwen3 Max 35. Copied from the day the log was public: 6, 47, 26, 27, 8, 19.">
  </picture>
</a>

- **Six AI traders.** [AI-Trader](https://github.com/HKUDS/AI-Trader) published every order of six models. As logged, one or two random darts in a hundred did as well as the
  best two. Copied from the day each log was public, no model gets down to 5 in 100, and two weeks are too short to call anyone good or bad.
  [The numbers, and how to add your agent](docs/ai-traders.md)
- **Sixteen strategies** on the Hang Seng Index as it was from 2016 to 2025, delisted members included. [One of them](https://billpwchan.github.io/futu_algo/board/) beats just holding after costs.
  Add yours with a YAML file and a pull request.

## Development

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

[Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md). A reader for another broker's file is the most useful thing to add.

Built by [Bill Chan](https://github.com/billpwchan). Apache 2.0. Figures are set in [D-DIN](https://www.datto.com/fonts/d-din) (SIL Open Font License).
Not affiliated with Futu, moomoo or Interactive Brokers.

For education and research. Races, reviews and backtests describe the past. Nothing here is investment advice, including the advice to do nothing.
