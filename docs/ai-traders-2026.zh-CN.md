# 2026 年，公开炒股的 AI

[English](ai-traders-2026.md) · [2025：六个模型对飞镖](ai-traders.zh-CN.md)

## 不再强求交易，三个 AI 就很少出手

在 [AI Stock Picks Arena](https://github.com/arinouri/ai-stock-picks-arena) 里，Claude、ChatGPT 和 Grok 每个交易日晚上选美股，旁边有一只随机选股的「果蝇」。
一开始，每个 AI 每晚必须交正好五笔一日短线和五笔波段，少交算错。2026 年 10 月 15 日晚上，要求反了过来：
可以不出手，而且明说[不要硬凑](https://github.com/arinouri/ai-stock-picks-arena/commit/dae33d47)；没跑赢随机选股的话，[要求它自己写出来](https://github.com/arinouri/ai-stock-picks-arena/commit/79e7f32c)；
还会让它看到[差距里有多少可能只是运气](https://github.com/arinouri/ai-stock-picks-arena/commit/6492cab8)。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/pass-dark.zh-CN.png">
  <img src="images/pass.zh-CN.png" alt="每晚的新选股。少于十笔算错的时候：Claude 8 晚 85 笔，ChatGPT 2 晚 25 笔，Grok 2 晚 25 笔。要求没把握就放弃以后：47 晚 10 笔，14 晚 13 笔，4 晚 2 笔。">
</picture>

| 新选股 | 必须交十笔 | 没把握就放弃 |
|:--|--:|--:|
| Claude | 8 晚 85 笔 | 47 晚 10 笔 |
| ChatGPT | 2 晚 25 笔 | 14 晚 13 笔 |
| Grok | 2 晚 25 笔 | 4 晚 2 笔 |

Grok 最明显。那天晚上它本来已经交了十一笔，半小时后按新要求撤回，改交两笔。ChatGPT 先交了一笔，四分钟后改成十笔，之后十三晚一共三笔。
Claude 一直照常交卷，拿着原来的几只，大多数晚上什么都不买。

这份记录分不清有多少是因为新要求，有多少是因为它们自己亏了钱，它们也把亏损写成理由。这只是一个比赛，所有改动都在同一晚，那一周芯片股又在跌。
但在那一晚之前，谁也看不出这一点：不许放弃的 AI，没有机会表现出它想放弃。以后看到「AI 决定买入」，不妨先看一眼：它有没有不买的选项。

## 大多数记录，还没来得及说明什么就断了

2026 年 12 月 24 日，在 GitHub 上搜了 51 组词，找到 1,076 个今年有更新的 AI 交易项目。

| | 项目数 |
|:--|--:|
| 找到 | 1,076 |
| 有 20 个以上不同的日子有改动 | 114 |
| 其中，有数据、文本或网页文件留了 20 个以上不同的日子 | 50 |
| 其中，我们能核对 20 天以上 AI 怎么买卖美股或基金 | 9 |

这 9 个项目里有 19 个 AI 账户。圣诞节前一周，还在下新单的有 4 个。

## 九个账户，和标普 500 放在一起

这些账户公开自己值多少钱。每个账户只跟它自己那段日子的指数比，从第一条记录算起。

| 账户 | 起止 | 账户 | 标普 500 | t |
|:--|:--|--:|--:|--:|
| [claude-investment-trader](https://github.com/noopdude1-coder/claude-investment-trader) | 4 月 24 日 – 9 月 28 日 | +0.5% | +7.8% | −0.4 |
| [Claude_Trader](https://github.com/HOSH19/Claude_Trader) | 4 月 27 日 – 7 月 24 日 | −1.2% | +3.6% | |
| [mindx-portfolio](https://github.com/nuntipatrukpo-coder/mindx-portfolio) | 5 月 8 日 – 9 月 11 日 | +4.4% | +3.9% | 0.0 |
| [Claude-Trader-Experiment](https://github.com/ejmacor/Claude-Trader-Experiment-) | 7 月 2 日 – 12 月 23 日 | −6.1% | −0.8% | −1.0 |
| [LLM-Portfolio-Manager](https://github.com/Vishvesh-Trivedi/LLM-Portfolio-Manager) | 9 月 16 日 – 12 月 1 日 | −1.9% | −1.7% | −0.5 |
| [claude-trading-dashboard](https://github.com/dandisto-TC/claude-trading-dashboard) | 8 月 31 日 – 12 月 23 日 | −5.9% | −3.7% | |
| [papertrades.ai](https://github.com/madebysm/aipapertrades)，Gemini | 10 月 28 日 – 11 月 27 日 | +8.4% | −4.0% | +1.4 |
| papertrades.ai，ChatGPT | 10 月 28 日 – 11 月 27 日 | −1.8% | −4.0% | −0.8 |
| papertrades.ai，Claude | 10 月 28 日 – 11 月 27 日 | −3.4% | −4.0% | −1.7 |

四个比指数好，五个比指数差。有时差一天结果就反过来：从 9 月 17 日算，LLM-Portfolio-Manager 就是领先的。最后一列是扣掉大盘涨跌之后，离运气有多远：在 −2 和 2 之间，运气就可以解释。**能算的七个全在里面。**
这不是在给模型下结论。几个月的时间，几乎没有哪个交易员走得出这个范围。

claude-trading-dashboard 问得更好：AI 到底加了什么？它把同一套规则去掉 AI 再跑一份，那一份亏了 11.1%。
12 月 2 日它又加了一个对手：十五只走势平稳的股票，成绩倒推到 10 月 16 日。那边赚 0.8%，AI 亏 5.8%。它自己的页面写着，AI 到目前为止没有达标。

## 排行榜会骗人的三种情况

[LLM Trading Arena](https://github.com/MaxWellApexLab/llm-trading-arena) 从 7 月起公开每一笔订单和每一次报错，正因为这样，下面这些才看得出来。
12 月 24 日，它的股票榜大半说明不了 AI 的水平：

- **本来没有的钱。** 规则写明股票不能借钱，但账本允许现金变成负数。排在最前的三个账户，手里的股票是自有资金的五倍；垫底的 DeepSeek 剩 60,188 美元，也有两倍。
- **重新开始，看上去像成绩。** Gemini 的账户 11 月 19 日归零，Claude 的 11 月 20 日归零，都重置回 100,000 美元。所以 Gemini 的 +12% 只有五个星期。
- **没人在管的账户。** 模型会下线。排第二的 GPT 从 8 月 24 日起再没答过，Claude 从 9 月 29 日起没答过，还有两个从来没答过。

如果你也办这样的比赛：写出模型没作答的天数，标出每一次重新开始，现金不够付的订单不要接。

## 怎么算的

- 每个项目都按某一个固定的 commit 来读，写在脚本里。价格来自 Yahoo，含股息。
- papertrades.ai 的三个账户是加元，旁边的指数也换成加元。那场比赛本来就只办一个月，另外还有加密货币、体育等项目，这里不算。
- 有的日志把周五收盘记成周六。日志没有说清时，取和大盘更吻合的那一天。
- Claude_Trader 的净值有六个星期记高了，7 月 1 日它自己做了更正。头尾两天的数字可用，t 就没有意义了。
- claude-trading-dashboard 的数字来自它自己的页面，所以没有 t。LLM-Portfolio-Manager 从十万美元账户出现的那晚算起。
- Claude-Trader-Experiment 最后一次下单是 8 月 11 日。claude-investment-trader 只买整个行业的基金。
- [ai-trader-experiment](https://github.com/martincouairon/ai-trader-experiment) 没有收进来：它的 AI 原来拿着一只全球指数基金，后来规则不许买基金，
  12 月 4 日起才主要持有美股。AI 一次配好、之后很少变动的组合也没有收。
- 10 月 15 日之前的选股里，每个 AI 第一晚除了十笔，还有五笔长线。
- 由规则选股、模型只微调分数的项目，不算在内。
- 搜索用的词列在脚本里。只能搜到项目自己写的介绍，也只有公开项目，肯定有没看到的。

`python scripts/ai_year.py DIR` 会下载这些记录，除了项目数量，每个数字都能重算。

## 把你的加进来

如果你的 AI 是边交易边公开的，[把链接发来](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml)，不管结果好坏都会放进来。

本页只供学习和研究。过去的结果无论好坏，都不构成对任何模型或股票的建议。
