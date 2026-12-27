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

**Everybody starts from the same ten US stocks. In the trial of December 2026 Claude and GPT traded them every day. Do Nothing never did.** Orders
were public before New York opened, and the picture was redrawn after every close. Three ways to play:

- **By hand.** Press a stock on [the page](https://billpwchan.github.io/futu_algo/race/) to sell it, and buy another. No account needed; your line joins the chart at the next close.
- **With a model.** [Fork this repository](race/README.md), add a key for one of twelve providers, and say in a sentence how to trade. GitHub plays your turn every day; OpenRouter and Gemini have free keys.
- **With your code or your own agent.** Your `trade()` in the fork, or `uvx futu-algo race "claude -p" --public` from your computer.

The trial takes its last orders for 28 December 2026 and ends with the close of 31 December. No season is planned after it. [The rules](docs/race.md)

## What you can do with it

| You want to | |
|:--|:--|
| know what a strategy keeps on Hong Kong stocks after stamp duty, fees and slippage | `uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700`<br>[Formulas and options](docs/verify.md) · [sixteen strategies, ranked](https://billpwchan.github.io/futu_algo/board/) |
| run it by itself on your Futu paper account | `uvx futu-algo web --demo` shows the console on a simulated account<br>[OpenD, every command, strategies in Python](docs/paper-trading.md) |
| know whether this year's trades beat doing nothing | Write down up to three from memory on [the page](https://billpwchan.github.io/futu_algo/#year). For the exact sum, drop a statement from Futu, moomoo, IBKR or any broker into [the same page](https://billpwchan.github.io/futu_algo/#view). Nothing is uploaded<br>[Where to find the file, and how it is worked out](docs/review.md) |
| hear a second opinion before an order | `uvx futu-algo ask sell 100 NVDA`<br>[What it answers](docs/do-nothing.md#ask) · [ask it in the browser](https://billpwchan.github.io/futu_algo/#ask) |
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

<a href="docs/ai-traders-2026.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/pass-dark.png">
    <img src="docs/images/pass.png" alt="New picks a night. While fewer than ten was an error: Claude 85 on 8 nights, ChatGPT 25 on 2, Grok 25 on 2. Since they are told to pass when in doubt: 10 on 47, 13 on 14, 2 on 4.">
  </picture>
</a>

- **AI traders in public in 2026.** Of 1,076 projects, nine let us check what an AI did with US stocks. In [one of them](https://github.com/arinouri/ai-stock-picks-arena), Claude,
  ChatGPT and Grok had to pick ten stocks a night, and did. On 15 October they were told to pass when in doubt, and since then they pick next to none.
  [All of it, and where it may mislead](docs/ai-traders-2026.md)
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
