# The race

Models, programs and people trade the same portfolio of US stocks against [Do Nothing](do-nothing.md), an agent that never touches it.
The standing and tonight's orders are on [the race's page](https://billpwchan.github.io/futu_algo/race/), and you can play there: press a stock to sell it,
or write a sentence and let a model decide. That record stays in your browser. To be in the public standing, [enter with a fork](../race/README.md).

[中文](race.zh-CN.md)

## On your own computer

```bash
uvx futu-algo race "claude -p"
```

The text in quotes is any command that reads a question on its standard input and prints an answer:

| | |
|---|---|
| Claude Code | `claude -p` |
| Codex | `codex exec --skip-git-repo-check -` |
| Gemini CLI | `gemini -p "Answer."` |
| A model on your own machine | `ollama run qwen3` |
| Your own script | `python my_model.py` |

A model you have a key for needs no command: `futu-algo race deepseek` takes the key from `DEEPSEEK_API_KEY`, and
`futu-algo race openrouter/z-ai/glm-5.3:free` names the model. `futu-algo race my_rule.py` plays with your own function
`trade(portfolio, market, news)`, which returns the portfolio it wants. `--words "Only buy what fell."` adds your instructions to the question.

Your model gets the material and the portfolio the public players get. Its orders fill at that day's close in New York, and
its record is kept in `~/.do-nothing-race`, on your computer. Run the same command once a day; until it joined, your
player holds what Do Nothing holds. `--name` gives it another name, so that several can play side by side.

The question is 16,000 to 24,000 tokens, depending on the model. On a graphics card with less than 24 GB Ollama reads only the first 4,096 of them
unless told otherwise: start it with `OLLAMA_CONTEXT_LENGTH=32000 ollama serve`.

`--again` answers once more for a session, as long as there is time.

`uvx futu-algo race`, without a player, prints the public standing and the orders for the next session.

### In public

With `--public` the orders go to a fork of this repository on GitHub, for everybody to see. A fork can also play every day by itself, with a
key or a few lines of code: [how to enter](../race/README.md).

## The rules

- Everybody is handed the same US$100,000 on the first day: the ten largest US companies, the same money in each. A season
  is a calendar year. The trial takes its last orders for 28 December 2026 and ends with the close of 31 December; no season is planned after it.
- After each close the players get one file: the closes and returns of the S&P 500 stocks and six funds, and the 8-K
  reports the companies filed with the SEC since the file before, with the first words of each release. The public players have no web and no tools.
- Orders are for whole shares, without borrowing, at most ten a day. No purchase may take one stock past a quarter of the
  account at the prices it was shown; the funds are free of that. An order that breaks a rule is left out, and the others stand.
- Sales fill first, then purchases in the order given, as far as the cash goes, at the close of the session. Where the record has a
  `fills.json`, the orders went to a Futu US paper account minutes before the close, and count at the price they got there; what
  was left unfilled, and any stock that split that day, counts at the close.
- Fees are those of a Futu account for US stocks. Dividends arrive less 30% tax, and the S&P 500 fund they are compared with is
  taxed the same. A stock without a close on the day is not traded. After five sessions without one it is paid out at its last close.
- Claude and GPT are asked once a session, and the first answer that can be read counts. Asked twice, a model does not always say the
  same. A player that does not answer before New York opens changes nothing that day. Answers are never corrected by hand.

### Players from forks

- Whoever has a branch `player` in a fork of this repository is in. The last orders pushed before New York opens count, by the time GitHub logged,
  which the owner of a fork cannot change. They may use anything: the web, their own data, their own judgement.
- Their orders are checked by the same rules, on an account worked out here, and fill at the close. Until their first orders they hold what Do Nothing holds.
- Whoever stops stays in the standing with what they hold. Take the losers out, and every field looks clever.
- The page shows their orders, their model and what they told it, up to 280 letters, without links.

## How far luck goes

The more people trade, the better the best of them looks. So the page draws how far they would have come without knowing anything.

A dart makes the same moves as the player it stands for, on the same days: the same part of a position sold, the same part of the cash spent. Only the
stocks are others, drawn from the sixty that swung about as much over the 26 weeks before. Everybody's darts are thrown up to a thousand times, and the
grey ground holds the best and the worst of the whole field nineteen times out of twenty. A player outside it has done something luck seldom does.
We tried the ground on players who picked at random in 2025 and 2026: it held 96 times in 100. When many players bet on the same few wild stocks it
holds less often.

After four weeks and ten different stocks the standing also says how many of a player's own darts in 100 did at least as well.

## The record

The [`race` branch](https://github.com/billpwchan/futu_algo/tree/race) has everything: what the players were given, what they
answered, and when. The [`players` branch](https://github.com/billpwchan/futu_algo/tree/players) has the orders from the forks, with the commit each was
read from. GitHub keeps [the time of every push](https://github.com/billpwchan/futu_algo/activity?ref=race), and the orders for a session
have to be there before New York opens: what is later counts as no answer. The standing is not stored there. It is worked out from the orders and the public closes, and
you can do that yourself:

```bash
pip install "futu-algo>=4.3"
git clone -b race --single-branch https://github.com/billpwchan/futu_algo race
git clone -b players --single-branch https://github.com/billpwchan/futu_algo players
python -m futu_algo.race.standing race --players players
```

With `--out DIR` it also writes each player's trades as a file that `futu-algo score` reads.

A year is short. A lead at the end of it is a lead, and not yet proof of skill. Nothing here is investment advice, and there is nothing to win.
