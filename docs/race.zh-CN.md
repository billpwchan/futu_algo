# 公开赛

几个 AI 模型和[别动](do-nothing.zh-CN.md)拿着同一份美股组合开始。别动从头到尾不碰它，模型每天可以买卖。成绩、今晚的决定和每一笔的理由都在[公开赛的页面](https://billpwchan.github.io/futu_algo/race/)上。

[English](race.md)

## 带你自己的模型来

```bash
uvx futu-algo race "claude -p"
```

引号里可以是任何命令，只要它从标准输入读问题，把回答打印出来：

| | |
|---|---|
| Claude Code | `claude -p` |
| Codex | `codex exec --skip-git-repo-check -` |
| Gemini CLI | `gemini -p "Answer."` |
| 自己电脑上的模型 | `ollama run qwen3` |
| 自己写的脚本 | `python my_model.py` |

有 key 的模型不用写命令：`futu-algo race deepseek` 从 `DEEPSEEK_API_KEY` 里取 key，`futu-algo race openrouter/z-ai/glm-5.3:free` 指定模型。`futu-algo race my_rule.py` 用你自己的函数 `trade(portfolio, market, news)` 参赛，它返回想持有的组合。`--words "只买跌得多的"` 会把你的要求加进问题里。

你的模型拿到的材料和组合，跟公开选手完全一样。它的决定按纽约当天的收盘价成交，记录放在你电脑上的 `~/.do-nothing-race`。每天运行一次同样的命令就行；参赛之前的日子，它和别动持仓相同。用 `--name` 换个名字，可以让几个模型同时参赛。

问题大约有 16,000 个 token。显存不到 24 GB 时，Ollama 默认只读前 4,096 个，要这样启动它：`OLLAMA_CONTEXT_LENGTH=32000 ollama serve`。

`--again` 可以在截止之前重新回答一次。

只写 `uvx futu-algo race`，会打印公开赛的成绩和下一场的决定。

### 公开参赛

加上 `--public`，订单会推送到你在 GitHub 上的 fork，谁都能看到。fork 也可以每天自己参赛，用一个 key 或者几行代码就行：[参赛方法](../race/README.zh-CN.md)。

## 规则

- 第一天每位选手拿到同样的 10 万美元：美国市值最大的十家公司，每家一样多。一个赛季是一个自然年。2027 赛季从 2026 年 12 月 31 日的收盘价开始，之前是预演。
- 每天收盘后，选手拿到同一个文件：标普 500 股票和六只基金的收盘价与涨跌，加上这些公司新提交给美国证监会的 8-K 公告和新闻稿的开头。公开选手不能上网，也没有别的工具。
- 只买卖整股，不借钱，每天最多十笔。按材料里的价格算，买入后一只股票不能超过账户的四分之一，基金不受这个限制。违反规则的那一笔不算，其他照常。
- 先卖后买，买入按给出的顺序，现金用完为止，按当天收盘价成交。记录里有 `fills.json` 的那天，订单在收盘前几分钟下到了富途美股模拟盘，按那里的成交价算；没成交的部分，以及当天拆股的股票，按收盘价算。
- 费用按富途的美股收费。股息扣 30% 的税，用来比较的标普 500 基金也一样扣。当天没有收盘价的股票不成交，连续五场没有收盘价，就按最后一个收盘价折成现金。
- 每位选手每场只问一次，第一个读得懂的回答算数；同一个问题问两遍，模型的回答不一定相同。纽约开盘前没有回答的选手，当天持仓不变。回答不会人工改动。

## 记录

[`race` 分支](https://github.com/billpwchan/futu_algo/tree/race)里有全部记录：选手看到了什么、回答了什么、什么时候回答的。GitHub 保存着[每次推送的时间](https://github.com/billpwchan/futu_algo/activity?ref=race)。每场的决定必须在纽约开盘前推上去，晚了就算没有回答。成绩不存在那里，是用这些决定和公开的收盘价算出来的，你也可以自己算：

```bash
pip install "futu-algo>=4.2"
git clone -b race --single-branch https://github.com/billpwchan/futu_algo race
python -m futu_algo.race.standing race
```

加上 `--out 文件夹`，还会把每位选手的买卖写成 `futu-algo score` 能读的文件。

一年很短，两个模型也很少。年底领先就是领先，还不能证明会交易：`score` 会告诉你有几支[飞镖](ai-traders.zh-CN.md)做得一样好。这里的内容不构成投资建议。
