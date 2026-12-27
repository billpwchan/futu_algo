# 公开赛

模型、程序和人，跟[别动](do-nothing.zh-CN.md)从同一份美股组合开始。别动从头到尾不碰它，其他人每天可以买卖。成绩和今晚的决定都在[公开赛的页面](https://billpwchan.github.io/futu_algo/race/)上。你可以直接在那里玩：点一只股票就卖掉，或者写一句话让模型替你决定，记录留在你的浏览器里。想上公开榜，就[用 fork 参赛](../race/README.zh-CN.md)。

[English](race.md)

## 在自己的电脑上玩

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

问题有 16,000 到 24,000 个 token，看用哪个模型。显存不到 24 GB 时，Ollama 默认只读前 4,096 个，要这样启动它：`OLLAMA_CONTEXT_LENGTH=32000 ollama serve`。

`--again` 可以在截止之前重新回答一次。

只写 `uvx futu-algo race`，会打印公开赛的成绩和下一场的决定。

### 公开参赛

加上 `--public`，订单会推送到你在 GitHub 上的 fork，谁都能看到。fork 也可以每天自己参赛，用一个 key 或者几行代码就行：[参赛方法](../race/README.zh-CN.md)。

## 规则

- 第一天每位选手拿到同样的 10 万美元：美国市值最大的十家公司，每家一样多。一个赛季是一个自然年。现在这场是试赛，最后一次买卖是 2026 年 12 月 28 日，到 12 月 31 日收盘结束，之后没有安排新的赛季。
- 每天收盘后，选手拿到同一个文件：标普 500 股票和六只基金的收盘价与涨跌，加上这些公司新提交给美国证监会的 8-K 公告和新闻稿的开头。公开选手不能上网，也没有别的工具。
- 只买卖整股，不借钱，每天最多十笔。按材料里的价格算，买入后一只股票不能超过账户的四分之一，基金不受这个限制。违反规则的那一笔不算，其他照常。
- 先卖后买，买入按给出的顺序，现金用完为止，按当天收盘价成交。记录里有 `fills.json` 的那天，订单在收盘前几分钟下到了富途美股模拟盘，按那里的成交价算；没成交的部分，以及当天拆股的股票，按收盘价算。
- 费用按富途的美股收费。股息扣 30% 的税，用来比较的标普 500 基金也一样扣。当天没有收盘价的股票不成交，连续五场没有收盘价，就按最后一个收盘价折成现金。
- Claude 和 GPT 每场只问一次，第一个读得懂的回答算数；同一个问题问两遍，模型的回答不一定相同。纽约开盘前没有回答的选手，当天持仓不变。回答不会人工改动。

### 从 fork 来的选手

- 这个仓库的 fork 里有 `player` 分支，就算参赛。以纽约开盘前最后一次推送的订单为准，时间看 GitHub 的记录，fork 的主人改不了。他们用什么都行：上网、自己的数据、自己的判断。
- 订单按同样的规则检查，账户在这边算，按收盘价成交。第一次下单之前，持仓和别动一样。
- 停下来的选手留在榜上，持仓照算。把输家拿掉，剩下的看起来都像高手。
- 页面会显示他们的订单、模型，和他们对模型说的话。最多 280 个字，链接会去掉。

## 运气能走多远

交易的人越多，最好的那个看起来就越厉害。所以页面会画出来：这些人要是什么都不懂，能走多远。

每位选手都有自己的飞镖。飞镖在同样的日子做同样的动作：卖掉同样比例的持仓，花掉同样比例的现金，只有股票换成别的，从之前 26 周里波动最接近的六十只里抽。把全场的飞镖扔上最多一千遍，灰色的那一片，二十次里有十九次能同时装下全场最好和最差的成绩。走出这一片的人，做到了光靠运气很少做到的事。我们拿 2025 年和 2026 年的行情试过，让选手全都随机挑股票，100 次里有 96 次没人走出去。如果很多人押同几只波动大的股票，就没有这么准。

满四个星期、买过十只不同的股票以后，榜上还会写：这位选手自己的 100 支飞镖里，有几支成绩不输给他。

## 记录

[`race` 分支](https://github.com/billpwchan/futu_algo/tree/race)里有全部记录：选手看到了什么、回答了什么、什么时候回答的。从 fork 来的订单在 [`players` 分支](https://github.com/billpwchan/futu_algo/tree/players)里，每一份都写着是从哪个 commit 读到的。GitHub 保存着[每次推送的时间](https://github.com/billpwchan/futu_algo/activity?ref=race)。每场的决定必须在纽约开盘前推上去，晚了就算没有回答。成绩不存在那里，是用这些决定和公开的收盘价算出来的，你也可以自己算：

```bash
pip install "futu-algo>=4.3"
git clone -b race --single-branch https://github.com/billpwchan/futu_algo race
git clone -b players --single-branch https://github.com/billpwchan/futu_algo players
python -m futu_algo.race.standing race --players players
```

加上 `--out 文件夹`，还会把每位选手的买卖写成 `futu-algo score` 能读的文件。

一年很短。年底领先就是领先，还不能证明会交易。这里没有奖品，内容也不构成投资建议。
