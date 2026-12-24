# 2026 年，公开炒股的 AI

[English](ai-traders-2026.md) · [2025：六个模型对飞镖](ai-traders.zh-CN.md)

## 允许不出手，AI 就不出手了

在 [AI Stock Picks Arena](https://github.com/arinouri/ai-stock-picks-arena) 里，Claude、ChatGPT 和 Grok 每晚选美股，
旁边有一只随机选股的「果蝇」。一开始，每个 AI 每晚必须交正好五笔一日短线和五笔波段，少交算错。10 月 15 日改了两处：
AI [可以不出手了](https://github.com/arinouri/ai-stock-picks-arena/commit/dae33d47)；它还会[看到自己和随机选股的对比](https://github.com/arinouri/ai-stock-picks-arena/commit/6492cab8)，
以及差距里有多少可能只是运气。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/pass-dark.zh-CN.png">
  <img src="images/pass.zh-CN.png" alt="每晚的新选股。Claude：必须交十笔时 8 晚 85 笔，可以不出手以后 47 晚 10 笔。ChatGPT：3 晚 35 笔，之后 13 晚 3 笔。Grok：3 晚 27 笔，之后 3 晚一笔没有。">
</picture>

| 新选股 | 必须交十笔 | 可以不出手 |
|:--|--:|--:|
| Claude | 8 晚 85 笔 | 47 晚 10 笔 |
| ChatGPT | 3 晚 35 笔 | 13 晚 3 笔 |
| Grok | 3 晚 27 笔 | 3 晚 0 笔 |

Claude 到现在仍然每晚交卷：拿着原来的几只，说自己没跑赢随机选股，然后什么都不买。

这只是一个比赛，两处改动在同一晚，那一周芯片股又在跌，所以分不清是哪一样起的作用。改动当晚，Claude 在改之前就交了，
ChatGPT 和 Grok 是改之后交的，一个十笔，一个两笔。但以后看到「AI 决定买入」，不妨先看一眼：它有没有不买的选项。

## 大多数记录，还没来得及说明什么就断了

2026 年 12 月 24 日，在 GitHub 上搜了 51 组词，找到 1,076 个今年有更新的 AI 交易项目。

| | 项目数 |
|:--|--:|
| 找到 | 1,076 |
| 有 20 天以上在更新 | 114 |
| 其中，数据留了 20 天以上 | 50 |
| 其中，由 AI 交易美股，而且账户或选股能核对 | 9 |

这 9 个项目里有 19 个 AI 账户。圣诞节前一周，还有买卖的只剩 4 个。

## 九个账户，和标普 500 放在一起

这些账户守自己的规矩，也公开账户价值。每个账户只跟它自己那段日子的指数比。

| 账户 | 起止 | 账户 | 标普 500 | t |
|:--|:--|--:|--:|--:|
| [claude-investment-trader](https://github.com/noopdude1-coder/claude-investment-trader) | 4 月 24 日 – 9 月 28 日 | +0.5% | +7.8% | −0.4 |
| [Claude_Trader](https://github.com/HOSH19/Claude_Trader) | 4 月 27 日 – 7 月 24 日 | −1.2% | +3.6% | 0.0 |
| [mindx-portfolio](https://github.com/nuntipatrukpo-coder/mindx-portfolio) | 5 月 8 日 – 9 月 11 日 | +4.4% | +3.9% | 0.0 |
| [Claude-Trader-Experiment](https://github.com/ejmacor/Claude-Trader-Experiment-) | 7 月 2 日 – 12 月 23 日 | −6.1% | −0.8% | −1.0 |
| [LLM-Portfolio-Manager](https://github.com/Vishvesh-Trivedi/LLM-Portfolio-Manager) | 8 月 3 日 – 12 月 1 日 | −1.9% | −2.2% | |
| [claude-portfolio](https://github.com/joesaiagent/claude-portfolio) | 6 月 5 日 – 12 月 23 日 | +0.4% | +0.4% | +0.1 |
| [papertrades.ai](https://github.com/madebysm/aipapertrades)，Gemini | 10 月 28 日 – 11 月 27 日 | +8.4% | −4.0% | +1.4 |
| papertrades.ai，ChatGPT | 10 月 28 日 – 11 月 27 日 | −1.8% | −4.0% | −0.8 |
| papertrades.ai，Claude | 10 月 28 日 – 11 月 27 日 | −3.4% | −4.0% | −1.7 |

五个比指数好，三个比指数差，一个打平：claude-portfolio 换了 92 次持仓，最后和指数一样，都是 +0.4%。
最后一列是扣掉大盘涨跌之后，离运气有多远：在 −2 和 2 之间，运气就能解释。**能算的八个全在里面。**
这不是在给模型下结论。几个月的时间，几乎没有哪个交易员走得出这个范围。

## 排行榜会骗人的两种情况

[LLM Trading Arena](https://github.com/MaxWellApexLab/llm-trading-arena) 从 7 月起公开每一笔订单和每一次报错，正因为这样，下面这些才看得出来。
12 月 24 日，它的股票榜大半说明不了 AI 的水平：

- **本来没有的钱。** 规则写明股票不能借钱，但账本允许现金变成负数。最好的三个账户赚了 8% 到 12%，手里的股票是自有资金的五倍。
- **没人在管的账户。** 模型会下线。有一个从 8 月 24 日起再没答过，有一个从 9 月 29 日起，还有两个从来没答过。
  没动过或者被重置的账户停在 100,000 美元，排在一直认真交易、现在剩 60,188 美元的那个前面。

如果你也办这样的比赛：把模型没作答的天数写出来，现金不够付的订单不要接。

## 怎么算的

- 每个项目都按某一个固定的 commit 来读，写在脚本里。价格来自 Yahoo，含股息。
- papertrades.ai 的三个账户是加元，旁边的指数也换成加元。那场比赛本来就只办一个月，另外还有加密货币、体育等项目，这里不算。
- 有的日志把周五收盘记成周六。日志没有说清时，取和大盘更吻合的那一天。
- Claude_Trader 的日志有几天的净值第二天又变回去了。这里没有删，所以它的 t 更不可靠。
- GitHub 搜索只能搜到项目自己写的介绍，也只有公开项目。肯定有没看到的。

`python scripts/ai_year.py DIR` 会下载这些记录，除了项目数量，每个数字都能重算。

## 把你的加进来

如果你的 AI 是边交易边公开的，[把链接发来](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml)，不管结果好坏都会放进来。

本页只供学习和研究。过去的结果无论好坏，都不构成对任何模型或股票的建议。
