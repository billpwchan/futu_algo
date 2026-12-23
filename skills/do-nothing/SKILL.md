---
name: do-nothing
description: A second opinion that always says do nothing, and keeps score. Use before placing, proposing or recommending any buy or sell of a US or Hong Kong stock or ETF (买入、卖出、加仓、减仓、止盈、止损、抄底、清仓), whether the idea came from the user, from you or from a strategy; and when someone asks whether an agent, a bot or a person trades well or was lucky, whether their trades beat the index, or whether doing nothing would have been better (跑赢指数了吗、是运气还是本事). Runs the futu-algo CLI; needs no account and places no orders.
license: Apache-2.0
compatibility: Needs Python 3.11+ with uv (uvx) or pip, and internet access for one table of prices.
---

# Ask Do Nothing first

Do Nothing is a trading agent whose whole strategy is `return portfolio`. Its use is as the control group: every idea is answered, written down, and later scored against having left things alone. The score also has two more opponents that know nothing: the index, and a dart.

## Before a trade

As soon as a buy or a sell is on the table, and before any order:

```bash
uvx futu-algo ask sell 100 NVDA --by <who> --note "<the reason, one line>" --json
```

If `uvx` is missing: `pip install futu-algo`, then `futu-algo ask ...`.

- `--by` names whose idea it is: your own agent or strategy name for your ideas, `me` for the user's. Keep a name the same from one day to the next, or the score means nothing.
- The number is a count of shares, never an amount of money.
- Add `at PRICE` for a limit price; the fee is worked out from it. The score starts at the first close after the call, whatever price is given. Hong Kong codes: `0700`, `00700` and `0700.HK` all work.
- One call per stock and direction. Do not split one idea into several, and do not leave out the ones you are unsure of.

Then show the user, in this order and in their language:

1. What the idea is, in a line.
2. Do Nothing's answer: do nothing, and what that keeps.
3. `next_13_weeks`: of the stocks that had moved this much, the share that beat cash (`cash`) and the index (`index`) over the next 13 weeks, how many cases, and the range from the worst to the best quarter. It is a base rate for a move of this size. It says nothing about this company, so never call it a forecast.
4. The fee.

The user decides. Do not block or delay an order they have already decided on, do not argue, and do not change your own view because Do Nothing disagreed: it always disagrees. Never place an order because of this skill.

## Later

```bash
uvx futu-algo score --json             # everyone
uvx futu-algo score --by <who>         # one of them
uvx futu-algo score trades.csv         # a file of trades instead: a broker's export or a bot's log
```

Run it when the user asks how the ideas have done, and once a month if you propose trades regularly. For each name under `by`:

- `total`: what following the ideas would have added against doing nothing, with dividends, splits and fees. In a rising market almost everybody is ahead here.
- `pick`: the same against the index, with the same money on the same days.
- `dart`: the share of random stocks, traded the same way, that did at least as well. `null` means too early to say: fewer than ten different stocks, or a median age under four weeks.
- `later`: how far the average idea was ahead of the index after 1, 4, 13 and 26 weeks.

Report it like this:

- All three opponents, in that order, then the best and the worst idea. Say it as plainly when the ideas are yours.
- `dart` above 0.05: luck is enough to explain the result. Say so, whichever way the total points. Never call a trader skilled on `total` alone.
- Several names or strategies side by side: the best of twenty reaches 0.05 by luck more often than not. Say how many were tried.
- `edited_lines`: those lines are not as they were written. Tell the user.
- Never edit or delete rows in the book (`~/.do-nothing.csv`, or `$DO_NOTHING_BOOK`) to improve a score. Ideas that were not followed stay in: that is the point.

## What it does not know

Prices cover US and Hong Kong stocks and ETFs from 2023 on, at the last close. No options, no A-shares, no intraday prices. The base rates come from stocks that are still listed, so real odds of holding are a little worse than shown. `docs/do-nothing.md` in the repository has the method and Do Nothing's own record, losses included.

This is a record of ideas for education and research, not investment advice.
