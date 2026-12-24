# AI traders in public, 2026

[中文](ai-traders-2026.zh-CN.md) · [2025: six models against a dart](ai-traders.md)

## Let an AI pass, and it stops trading

In [AI Stock Picks Arena](https://github.com/arinouri/ai-stock-picks-arena), Claude, ChatGPT and Grok pick US stocks every night,
beside a "fruit fly" that picks at random. At first each had to hand in exactly five one-day trades and five
swing trades, and fewer was an error. On 15 October two things changed. An AI [may now pass](https://github.com/arinouri/ai-stock-picks-arena/commit/dae33d47),
and it is [shown its picks beside random ones](https://github.com/arinouri/ai-stock-picks-arena/commit/6492cab8), with how much of the difference could be luck.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/pass-dark.png">
  <img src="images/pass.png" alt="New picks a night. Claude: 85 on 8 nights when told to pick, 10 on 47 nights since it may pass. ChatGPT: 35 on 3 nights, then 3 on 13. Grok: 27 on 3 nights, then none on 3.">
</picture>

| New picks | Told to pick ten | Free to pass |
|:--|--:|--:|
| Claude | 85 on 8 nights | 10 on 47 nights |
| ChatGPT | 35 on 3 nights | 3 on 13 nights |
| Grok | 27 on 3 nights | 0 on 3 nights |

Claude still hands in its answer every night. It keeps what it holds, says that it has not beaten the random picks, and buys nothing.

This is one arena, both changes came on the same evening, and chip stocks were falling that week. So it does not show which of
the three did it. That evening Claude had answered before the change, ChatGPT and Grok after it, with ten picks and two. But whoever reads that an AI "chose" to trade should first look at whether it was allowed not to.

## Most records end before they can say anything

51 searches on GitHub on 24 December 2026 found 1,076 projects about AI and trading that were changed this year.

| | Projects |
|:--|--:|
| Found | 1,076 |
| Worked on for 20 days or more | 114 |
| Of those, keep data from 20 days or more | 50 |
| Of those, an AI trades US stocks and the account or the picks can be checked | 9 |

The nine hold 19 AI accounts. In the week before Christmas, four of them bought or sold anything.

## Nine accounts beside the S&P 500

These kept to their own rules, and publish what the account is worth. Each is measured over its own days.

| Account | Days | Account | S&P 500 | t |
|:--|:--|--:|--:|--:|
| [claude-investment-trader](https://github.com/noopdude1-coder/claude-investment-trader) | 24 Apr – 28 Sep | +0.5% | +7.8% | −0.4 |
| [Claude_Trader](https://github.com/HOSH19/Claude_Trader) | 27 Apr – 24 Jul | −1.2% | +3.6% | 0.0 |
| [mindx-portfolio](https://github.com/nuntipatrukpo-coder/mindx-portfolio) | 8 May – 11 Sep | +4.4% | +3.9% | 0.0 |
| [Claude-Trader-Experiment](https://github.com/ejmacor/Claude-Trader-Experiment-) | 2 Jul – 23 Dec | −6.1% | −0.8% | −1.0 |
| [LLM-Portfolio-Manager](https://github.com/Vishvesh-Trivedi/LLM-Portfolio-Manager) | 3 Aug – 1 Dec | −1.9% | −2.2% | |
| [claude-portfolio](https://github.com/joesaiagent/claude-portfolio) | 5 Jun – 23 Dec | +0.4% | +0.4% | +0.1 |
| [papertrades.ai](https://github.com/madebysm/aipapertrades), Gemini | 28 Oct – 27 Nov | +8.4% | −4.0% | +1.4 |
| papertrades.ai, ChatGPT | 28 Oct – 27 Nov | −1.8% | −4.0% | −0.8 |
| papertrades.ai, Claude | 28 Oct – 27 Nov | −3.4% | −4.0% | −1.7 |

Five are ahead of the index, three behind and one level: claude-portfolio changed what it held 92 times on the way to the same +0.4%. The last column says how far each is from luck, after its share of the market's
moves: between −2 and 2, chance explains it. **All eight that can be measured are inside.** That is not a verdict on the models. A few months are too short
for almost any trader to get out of that range.

## Two ways a leaderboard misleads

[LLM Trading Arena](https://github.com/MaxWellApexLab/llm-trading-arena) publishes every order and every error since July, which is why this can be seen
at all. On 24 December most of its stock table says little about the AIs in it:

- **Money that was not there.** The rules allow no borrowing in stocks, but the ledger lets cash go below zero. The three best
  accounts, up 8% to 12%, hold five times their money.
- **Accounts that nobody runs.** Models get retired. One has not answered since 24 August, one since 29 September, two never did.
  An untouched or reset account stands at US$100,000, ahead of one that traded all along and has US$60,188.

If you run such a contest: count the days a model did not answer, and refuse an order the cash cannot pay.

## How it is counted

- The table reads each project at one commit, written in the script. Prices are Yahoo's, with dividends.
- The three accounts of papertrades.ai are in Canadian dollars, and so is the index beside them. That race was planned for one month. It also has
  crypto, sports and more, which are not counted here.
- Some logs write down Friday's close as Saturday's. Where the log does not say, the day that fits the market better is used.
- Claude_Trader's log has a few days with a value that is gone the next day. They are left in, and make its t less sure.
- GitHub's search finds what a project says about itself, and only public ones. There will be some we did not see.

`python scripts/ai_year.py DIR` downloads the records and prints every figure but the count of projects.

## Add yours

If your AI's trades are public and were published as they went,
[send the link](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml). It joins the table, whatever the result.

This is a record for education and research. A past result, good or bad, is not advice about any model or stock.
