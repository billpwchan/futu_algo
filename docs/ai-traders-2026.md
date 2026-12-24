# AI traders in public, 2026

[中文](ai-traders-2026.zh-CN.md) · [2025: six models against a dart](ai-traders.md)

## An AI trades as much as it is told to

In [AI Stock Picks Arena](https://github.com/arinouri/ai-stock-picks-arena), Claude, ChatGPT and Grok pick US stocks every trading night, beside a "fruit fly" that picks at
random. At first each had to hand in exactly five one-day trades and five swing trades, and fewer was an error. On the evening of
15 October 2026 the instructions turned round. An AI may now pass, and is [told that forcing a weak idea is what costs it](https://github.com/arinouri/ai-stock-picks-arena/commit/dae33d47).
It is also shown [how the random picks did](https://github.com/arinouri/ai-stock-picks-arena/commit/79e7f32c), and [how much of the difference could be luck](https://github.com/arinouri/ai-stock-picks-arena/commit/6492cab8).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/pass-dark.png">
  <img src="images/pass.png" alt="New picks a night. While fewer than ten was an error: Claude 85 on 8 nights, ChatGPT 25 on 2, Grok 25 on 2. Since they are told to pass when in doubt: 10 on 47, 13 on 14, 2 on 4.">
</picture>

| New picks | Told to pick ten | Told to pass when in doubt |
|:--|--:|--:|
| Claude | 85 on 8 nights | 10 on 47 nights |
| ChatGPT | 25 on 2 nights | 13 on 14 nights |
| Grok | 25 on 2 nights | 2 on 4 nights |

Grok shows it best. On that evening it had already handed in eleven picks. Half an hour later, under the new instructions, it took them back and
handed in two. ChatGPT still made ten that night, and three in the thirteen after it. Claude keeps answering, holds what it has and buys nothing. It writes that
it has not beaten the random picks, which the new instructions ask an AI to say when it is so.

So these AIs did not find out that trading was a mistake, and before that they had not decided to trade either. They did both
times what they were asked. Whoever reads that an AI "chose" to buy should first look at whether it was allowed not to.

This is one arena. Everything changed on one evening, and chip stocks were falling that week, so it does not show which part
did how much.

## Most records end before they can say anything

51 searches on GitHub on 24 December 2026 found 1,076 projects about AI and trading that were changed this year.

| | Projects |
|:--|--:|
| Found | 1,076 |
| With changes on 20 different days or more | 114 |
| Of those, with a data file from 20 different days or more | 50 |
| Of those, where we could check what an AI did with US stocks | 9 |

The nine hold 19 AI accounts. In the week before Christmas, four of them placed a new order.

## Nine accounts beside the S&P 500

These publish what the account is worth. Each is measured over its own days.

| Account | Days | Account | S&P 500 | t |
|:--|:--|--:|--:|--:|
| [claude-investment-trader](https://github.com/noopdude1-coder/claude-investment-trader) | 24 Apr – 28 Sep | +0.5% | +7.8% | −0.4 |
| [Claude_Trader](https://github.com/HOSH19/Claude_Trader) | 27 Apr – 24 Jul | −1.2% | +3.6% | |
| [mindx-portfolio](https://github.com/nuntipatrukpo-coder/mindx-portfolio) | 8 May – 11 Sep | +4.4% | +3.9% | 0.0 |
| [Claude-Trader-Experiment](https://github.com/ejmacor/Claude-Trader-Experiment-) | 2 Jul – 23 Dec | −6.1% | −0.8% | −1.0 |
| [LLM-Portfolio-Manager](https://github.com/Vishvesh-Trivedi/LLM-Portfolio-Manager) | 3 Aug – 1 Dec | −1.9% | −2.2% | |
| [claude-trading-dashboard](https://github.com/dandisto-TC/claude-trading-dashboard) | 31 Aug – 23 Dec | −5.9% | −3.7% | |
| [papertrades.ai](https://github.com/madebysm/aipapertrades), Gemini | 28 Oct – 27 Nov | +8.4% | −4.0% | +1.4 |
| papertrades.ai, ChatGPT | 28 Oct – 27 Nov | −1.8% | −4.0% | −0.8 |
| papertrades.ai, Claude | 28 Oct – 27 Nov | −3.4% | −4.0% | −1.7 |

Five are ahead of the index and four behind. The last column says how far an account is from luck, after its share of the market's
moves: between −2 and 2, chance can explain it. **All six that can be measured are inside.** That is not a verdict on the models. A few months are too
short for almost any trader to get out of that range.

claude-trading-dashboard asks the better question. It runs the same rules once more without the AI, and that shadow lost 11.1%.

## Three ways a leaderboard misleads

[LLM Trading Arena](https://github.com/MaxWellApexLab/llm-trading-arena) publishes every order and every error since July, which is why any of this can be
seen. On 24 December most of its stock table says little about the AIs in it:

- **Money that was not there.** The rules allow no borrowing in stocks, but the ledger lets cash go below zero. The three accounts at the top
  hold five times their money, and DeepSeek at the bottom, with US$60,188 left, twice.
- **A new start that looks like a result.** Gemini's account fell to zero on 19 November and Claude's on 20 November. Both were set back to US$100,000, so
  Gemini's +12% is five weeks old.
- **Accounts that nobody runs.** Models get retired. GPT, second in the table, has not answered since 24 August, Claude not since 29 September,
  and two others never did.

If you run such a contest: count the days a model did not answer, show every new start, and refuse an order the cash cannot pay.

## How it is counted

- The table reads each project at one commit, written in the script. Prices are Yahoo's, with dividends.
- The three accounts of papertrades.ai are in Canadian dollars, and so is the index beside them. That race was planned for one month. It also has
  crypto, sports and more, which are not counted here.
- Some logs write down Friday's close as Saturday's. Where the log does not say, the day that fits the market better is used.
- Claude_Trader's log was too high for six weeks, by its own correction of 1 July. Its first and last day stand, but its t would say nothing.
- claude-trading-dashboard's figures are from its own page, and LLM-Portfolio-Manager gives no value for each day, so neither has a t.
- Before 15 October the picks include five long-term ones on each AI's first night, beside the ten.
- Projects in which rules choose the stocks and a model only adds a little to the score are left out.
- The searches are listed in the script. They find what a project says about itself, and only public ones. There will be some we did not see.

`python scripts/ai_year.py DIR` downloads the records and prints every figure but the count of projects.

## Add yours

If your AI's trades are public and were published as they went,
[send the link](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml). It joins the table, whatever the result.

This is a record for education and research. A past result, good or bad, is not advice about any model or stock.
