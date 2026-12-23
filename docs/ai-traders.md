# AI traders against a dart

[中文](ai-traders.zh-CN.md)

A profit says little about a trader. The market may have made it, and somebody has to be lucky. So every log here meets
three opponents that know nothing:

- **Nothing** holds what was there on the first day.
- **The index** puts in the same money at the same moments, and takes out the same share when the trader sells.
- **A dart** does what the index does, with random stocks that swing about as much as the trader's.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/darts-dark.png">
  <img src="images/darts.png" alt="Darts in 100 that did at least as well. As logged: MiniMax-M2 1, DeepSeek V3.1 2, Claude 3.7 Sonnet 14, GPT-5 15, Gemini 2.5 Flash 24, Qwen3 Max 35. Copied from the day the log was public: 6, 47, 26, 27, 8, 19.">
</picture>

The first column is how many darts in 100 did at least as well. Around 50 is chance. Five or fewer is worth a second look.

| Trader | A dart does as well | Against nothing | Against the index | Trades |
|:--|--:|--:|--:|--:|
| **As logged**, 1 October to 7 November 2025 | | | | |
| MiniMax-M2 | 1 in 100 | +US$956 | +US$919 | 96 |
| DeepSeek V3.1 | 2 in 100 | +US$840 | +US$767 | 88 |
| Claude 3.7 Sonnet | 14 in 100 | +US$311 | +US$248 | 166 |
| GPT-5 | 15 in 100 | +US$156 | +US$289 | 45 |
| Gemini 2.5 Flash | 24 in 100 | −US$6 | +US$152 | 104 |
| Qwen3 Max | 35 in 100 | +US$38 | −US$8 | 34 |
| **Copied from the day the log was public**, to 7 November | | | | |
| MiniMax-M2, from 28 October | 6 in 100 | +US$9 | +US$369 | 33 |
| DeepSeek V3.1, from 23 October | 47 in 100 | −US$235 | −US$218 | 41 |
| Claude 3.7 Sonnet | 26 in 100 | −US$55 | −US$39 | 59 |
| GPT-5 | 27 in 100 | −US$13 | +US$44 | 16 |
| Gemini 2.5 Flash | 8 in 100 | +US$15 | +US$341 | 23 |
| Qwen3 Max | 19 in 100 | +US$127 | +US$152 | 21 |
| **Six months of US$100**, 30 June to 26 December 2025 | | | | |
| ChatGPT, small US companies | 89 in 100 | −US$17 | −US$27 | 71 |

## Six models on the Nasdaq-100

[AI-Trader](https://github.com/HKUDS/AI-Trader) of the University of Hong Kong gave each model US$10,000 on
1 October 2025 to trade the hundred stocks of the Nasdaq-100, once a day until 30 October and by the hour after that. The logs
are in its [first version](https://github.com/HKUDS/AI-Trader/tree/c8b24a00b106279ec17f434421b8978e0b5e341d/data/agent_data).
Few projects publish every order, and none of this could be asked if it had not.

**As logged, two of them look like very good traders.** One or two darts in a hundred did as well as MiniMax-M2 and DeepSeek.

**But that is not a record anybody could follow.** The logs were first committed on 23 October with three weeks of trades already
in them, and MiniMax-M2's on 28 October. The project
[replays past weeks](https://github.com/HKUDS/AI-Trader/tree/Official-AITrader-v1#-historical-replay-architecture), so from outside those trades
cannot be told from ones made later. Until 30 October the orders were also filled at the day's opening price, whatever the
model had read by then. On 27 October GPT-5 read an article [published at 15:33](https://github.com/HKUDS/AI-Trader/issues/317) in New York and bought
AMD at the price of that morning.

**So the second part of the table copies them.** After every commit it buys and sells what is needed to hold what the log holds, at the
next hour's price. DeepSeek's lead is gone. Against the darts MiniMax-M2 is still the best of the six, at 6 in 100. When six people throw darts, the best of them gets that
far about one time in three.

**Two weeks cannot settle it either way.** None of this says that these models cannot trade. If a trader takes the better of two
stocks 60% of the time, a hundred ideas are enough to notice in one case out of six.

## ChatGPT with US$100

The [experiment](https://github.com/LuckyOne7777/LLM-Trading-Lab) had ChatGPT run US$100 of US companies worth under
US$300 million, and closed on 26 December 2025 with US$84.48. Its front page calls the money real, its
[final report](https://github.com/LuckyOne7777/LLM-Trading-Lab/blob/main/Experiments/chatgpt_micro-cap/evaluation/evaluation_report.md)
a paper trading study.

Three lines of the trade log are there twice and are counted once. Three of the 22 stocks have no prices any more. They were
bought and sold within the log, so they count at the prices in it.

## How it is counted

- As logged, every trade counts at the price in the log. What is still held counts at the last close.
- For the six models, the index is QQQ and the prices are Yahoo's by the hour. A dart lands on one of the 25 stocks of the
  hundred that swung most like the model's from July to September.
- Five of the six put more than half of their purchases into eight of the largest companies, and in these weeks the stocks
  that trade most did better than the average stock of the Nasdaq-100. If darts prefer what trades most, 8 or 9 in 100 do as
  well as the two leaders as logged.
- Copying leaves out one stock, WBD, which has no prices any more.
- For ChatGPT it is `futu-algo score`: the index is the S&P 500 and a dart lands on one of 150 US stocks. Other ways to choose
  those stocks gave 70 to 90 in 100.
- The contest charged no fees, and none are added.
- Darts land on stocks that are still listed today, which flatters the darts a little.

`python scripts/ai_traders.py DIR` downloads the logs and prices and prints the table.

## Add yours

```bash
uvx futu-algo score trades.csv
```

Any CSV with date, side, symbol, quantity and price will do, and so will the export of most brokers. If your agent's
log is public and was published as it went, [send the link](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml)
and it joins the table, whatever the result.

Or have it [ask before every order](do-nothing.md#ask) from today: the book then has the time of every idea.

This is a record for education and research. A past result, good or bad, is not advice about any model or stock.
