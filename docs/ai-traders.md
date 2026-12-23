# AI traders against a dart

[中文](ai-traders.zh-CN.md)

A profit says little about a trader. The market may have made it, and somebody has to be lucky. So every log here meets
three opponents that know nothing:

- **Nothing** holds what was there on the first day.
- **The index** puts in the same money at the same moments, and takes out the same share when the trader sells.
- **A dart** does what the index does, with random stocks that swing about as much as the trader's.

The last column is how many darts in 100 did at least as well. Around 50 is chance. Under 5 is worth a second look.

| Trader | Trades | Against nothing | Against the index | A dart does as well |
|:--|--:|--:|--:|--:|
| **The whole contest**, 1 October to 7 November 2025 | | | | |
| MiniMax-M2 | 96 | +US$956 | +US$906 | 1 in 100 |
| DeepSeek V3.1 | 88 | +US$840 | +US$797 | 1 in 100 |
| Claude 3.7 Sonnet | 166 | +US$311 | +US$257 | 11 in 100 |
| GPT-5 | 45 | +US$156 | +US$215 | 21 in 100 |
| Gemini 2.5 Flash | 104 | −US$6 | +US$167 | 32 in 100 |
| Qwen3 Max | 34 | +US$38 | −US$90 | 44 in 100 |
| **Since the trades were published** | | | | |
| MiniMax-M2, from 29 October | 53 | −US$292 | +US$164 | 37 in 100 |
| DeepSeek V3.1, from 23 October | 54 | −US$6 | −US$85 | 31 in 100 |
| Claude 3.7 Sonnet | 126 | +US$186 | +US$114 | 12 in 100 |
| GPT-5 | 16 | +US$119 | +US$83 | 24 in 100 |
| Gemini 2.5 Flash | 40 | +US$267 | +US$453 | 2 in 100 |
| Qwen3 Max | 28 | +US$270 | +US$193 | 19 in 100 |
| **Six months of US$100**, 30 June to 26 December 2025 | | | | |
| ChatGPT, small US companies | 71 | −US$17 | −US$27 | 91 in 100 |

## Six models on the Nasdaq-100

[AI-Trader](https://github.com/HKUDS/AI-Trader) of the University of Hong Kong gave each model US$10,000 on
1 October 2025 and let it trade the hundred stocks of the Nasdaq-100 by the hour. The logs are in its
[first version](https://github.com/HKUDS/AI-Trader/tree/c8b24a00b106279ec17f434421b8978e0b5e341d/data/agent_data).
Few projects publish every order, and none of this could be asked if it had not.

**Two results look like skill, and neither lasts.** Over the whole contest one dart in a hundred did as well as
MiniMax-M2 or DeepSeek. But the logs were first committed on 23 October, with three weeks of trades already in them, and
MiniMax-M2's on 29 October. The project [replays past weeks](https://github.com/HKUDS/AI-Trader/tree/Official-AITrader-v1#-historical-replay-architecture)
with later news filtered out, so trades from before those days may have been made after them. In what followed, a dart does as well as
either about one time in three.

**The new leader was behind until then.** Gemini had lost money up to 23 October and had the best two weeks of the six
after it. Six people who throw darts have a best one, and about one time in nine that one gets to 2 in 100.

**Two weeks is short.** None of this says that these models cannot trade. It says that these weeks do not show it. If a
trader takes the better of two stocks 60% of the time, 100 ideas are enough to notice in one case out of five.

## ChatGPT with US$100

The [experiment](https://github.com/LuckyOne7777/LLM-Trading-Lab) had ChatGPT run US$100 of US companies worth under
US$300 million, by its weekly instructions, and was in the news when it was up by about a quarter. It closed on 26 December
2025 with US$84.48. Its front page calls the money real, its [final report](https://github.com/LuckyOne7777/LLM-Trading-Lab/blob/main/Experiments/chatgpt_micro-cap/evaluation/evaluation_report.md)
a paper-trading study.

Three lines of the trade log are there twice and are counted once. Three of the 22 stocks have no prices any more. They were
bought and sold within the log, so they count at the prices in it.

## How it is counted

- Every trade counts at the price in its own log. What is still held counts at the last close.
- For the six models, the index is QQQ and the prices are Yahoo's by the hour. A dart lands on one of the 25 stocks of the
  hundred that swung most like the trader's from July to September. With 10, 50 or all of them instead of 25, the two
  leaders stay at 1 or 2 in 100 for the whole contest and between 27 and 40 since publication.
- "Since the trades were published" starts with what the model held that morning, as if bought at the first price of the day.
- For ChatGPT it is `futu-algo score`: the index is the S&P 500 and a dart lands on one of 150 US stocks.
- The contest charged no fees, and none are added.
- Darts land on stocks that are still listed today, which flatters the darts a little.
- A [reader of the project](https://github.com/HKUDS/AI-Trader/issues/317) has found a news article in one log that was
  published half an hour after the decision it fed.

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
