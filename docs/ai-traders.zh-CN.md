# AI 炒股对飞镖

[English](ai-traders.md) · [2026：不再强求交易，三个 AI 就很少出手](ai-traders-2026.zh-CN.md)

赚了钱，说明不了多少。可能是行情给的，也总会有人运气好。所以这里的每份记录都要过三个什么都不懂的对手：

- **不动**：第一天有什么就一直拿着。
- **指数**：同一时刻放进同样的钱，交易员卖出时按同样的比例拿出来。
- **飞镖**：和指数一样进出，换成随机的股票，波动和交易员买的差不多。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/darts-dark.zh-CN.png">
  <img src="images/darts.zh-CN.png" alt="100 支飞镖里成绩不输给模型的有几支。按日志算：MiniMax-M2 1，DeepSeek V3.1 2，Claude 3.7 Sonnet 14，GPT-5 15，Gemini 2.5 Flash 24，Qwen3 Max 35。从日志公开那天起跟单：6，47，26，27，8，19。">
</picture>

第一列是 100 支飞镖里，成绩不输给它的有几支。50 上下就是碰运气，5 支以下才值得多看一眼。

| 交易员 | 飞镖 | 比不动 | 比指数 | 笔数 |
|:--|--:|--:|--:|--:|
| **按日志**，2025 年 10 月 1 日到 11 月 7 日 | | | | |
| MiniMax-M2 | 1 | +US$956 | +US$919 | 96 |
| DeepSeek V3.1 | 2 | +US$840 | +US$767 | 88 |
| Claude 3.7 Sonnet | 14 | +US$311 | +US$248 | 166 |
| GPT-5 | 15 | +US$156 | +US$289 | 45 |
| Gemini 2.5 Flash | 24 | −US$6 | +US$152 | 104 |
| Qwen3 Max | 35 | +US$38 | −US$8 | 34 |
| **从日志公开那天起跟单**，到 11 月 7 日 | | | | |
| MiniMax-M2，10 月 28 日起 | 6 | +US$9 | +US$369 | 33 |
| DeepSeek V3.1，10 月 23 日起 | 47 | −US$235 | −US$218 | 41 |
| Claude 3.7 Sonnet | 26 | −US$55 | −US$39 | 59 |
| GPT-5 | 27 | −US$13 | +US$44 | 16 |
| Gemini 2.5 Flash | 8 | +US$15 | +US$341 | 23 |
| Qwen3 Max | 19 | +US$127 | +US$152 | 21 |
| **100 美元，半年**，2025 年 6 月 30 日到 12 月 26 日 | | | | |
| ChatGPT，美国小公司 | 89 | −US$17 | −US$27 | 71 |

## 六个模型，纳斯达克 100

香港大学的 [AI-Trader](https://github.com/HKUDS/AI-Trader) 在 2025 年 10 月 1 日给每个模型 1 万美元，买卖纳斯达克 100 的股票，到 10 月 30 日为止一天一次，之后每小时一次。日志在它的[第一版](https://github.com/HKUDS/AI-Trader/tree/c8b24a00b106279ec17f434421b8978e0b5e341d/data/agent_data)里。肯把每一笔都公开的项目很少，没有这些日志，下面的问题都没法问。

**按日志看，有两个像高手。** 100 支飞镖里只有一两支不输给 MiniMax-M2 和 DeepSeek。

**但这份成绩，外人没法跟。** 日志第一次提交是 10 月 23 日，里面已经有三个星期的交易；MiniMax-M2 的是 10 月 28 日。这个项目可以[回放过去的日子](https://github.com/HKUDS/AI-Trader/tree/Official-AITrader-v1#-historical-replay-architecture)，所以从外面看，分不清那些交易是不是后来才做的。到 10 月 30 日为止，订单还都按当天的开盘价成交，不管模型那时已经读到了什么。10 月 27 日，GPT-5 读了一篇纽约时间[下午 3 点 33 分才发布](https://github.com/HKUDS/AI-Trader/issues/317)的文章，然后按当天早上的价格买了 AMD。

**所以表格的第二部分是跟单。** 日志每提交一次，就在下一个小时按市价买卖，让持仓和日志一样。DeepSeek 的领先没有了。和飞镖比，MiniMax-M2 还是六个里最好的，6 支。六个人扔飞镖，最好的那个大约每三次就有一次能到这个程度。

**两个星期，说好说坏都不够。** 这不能说明这些模型不会交易。一个交易员如果每次在两只股票里挑中较好那只的机会是 60%，下 100 单，六次里只有一次看得出来。

## ChatGPT 和 100 美元

这个[实验](https://github.com/LuckyOne7777/LLM-Trading-Lab)让 ChatGPT 管 100 美元，只买市值 3 亿美元以下的美国公司，2025 年 12 月 26 日结束时剩 84.48 美元。项目首页说是真钱，它的[总结报告](https://github.com/LuckyOne7777/LLM-Trading-Lab/blob/main/Experiments/chatgpt_micro-cap/evaluation/evaluation_report.md)说是模拟交易研究。

交易日志里有三行重复，只算一次。22 只股票里有三只现在已经没有价格，它们在日志里买进又卖光了，就按日志里的价格算。

## 怎么算的

- 按日志的部分，每一笔都按日志里的价格算，还拿着的按最后的收盘价算。
- 六个模型的指数用 QQQ，价格用 Yahoo 的小时价。飞镖落在这一百只里、七到九月波动和模型买的最接近的 25 只之一。
- 六个模型里有五个，一半以上的买入落在八家最大的公司上；那几周，成交最多的股票比纳斯达克 100 里的平均一只涨得好。如果让飞镖偏向成交最多的股票，按日志看，不输给前两名的是 8 到 9 支。
- 跟单时少了一只股票 WBD，它现在已经没有价格。
- ChatGPT 那份用的就是 `futu-algo score`：指数是标普 500，飞镖落在 150 只美股之一。换几种挑这些股票的办法，结果在 70 到 90 支之间。
- 比赛不收费用，这里也没有加。
- 飞镖只会落在今天还在上市的股票上，对飞镖稍微有利。

`python scripts/ai_traders.py DIR` 会下载日志和价格，打印出这张表。

## 把你的加进来

```bash
uvx futu-algo score trades.csv
```

有日期、方向、代码、数量、价格的 CSV 都行，多数券商导出的文件也行。如果你的 agent 的日志是公开的，而且是边交易边公开，[把链接发过来](https://github.com/billpwchan/futu_algo/issues/new?template=4-ai-trader.yml)，不管结果好坏都会放进这张表。

或者从今天起，让它[每次下单前先问一句](do-nothing.zh-CN.md#问)，账本里就有每个想法的时间。

仅供学习和研究。过去的成绩不管好坏，都不是对任何模型或股票的建议。
