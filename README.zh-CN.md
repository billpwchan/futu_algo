# futu_algo

给富途、moomoo 用户的量化和 AI 交易工具：策略扣完费用还剩多少，接上富途 OpenAPI 在模拟盘里自动跑，再看它赢不赢得过一个什么都不做的 agent。

[English](README.md) · [公开赛直播](https://billpwchan.github.io/futu_algo/race/) · [怎么参赛](race/README.zh-CN.md) · [富途模拟盘](docs/paper-trading.zh-CN.md) · [更新记录](CHANGELOG.md)

<a href="https://billpwchan.github.io/futu_algo/race/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://billpwchan.github.io/futu_algo/race/data/standing-zh-dark.svg">
    <img src="https://billpwchan.github.io/futu_algo/race/data/standing-zh.svg" alt="每位选手到最近一个收盘比不动多赚多少。">
  </picture>
</a>

**大家从同样的十只美股开始，Claude 和 GPT 每天买卖，别动从头到尾不动。** 每个决定都在纽约开盘前公开，图在每天收盘后重画。你也可以上场：

- **自己下手**：在[公开赛的页面](https://billpwchan.github.io/futu_algo/race/)点一只股票就卖掉，再买别的。不用注册，下一次收盘后图上就有你的线。
- **写一句话**：[fork 这个仓库](race/README.zh-CN.md)，说说你想怎么交易。GitHub 的机器上有一个开源模型，每天照你这句话买卖，不用 key，也不用开着电脑。
- **用你的模型或代码**：十二家模型的 key 任选一个，或者自己写 `trade()`，或者 `uvx futu-algo race "claude -p" --public`。

现在是预演，2027 赛季从 2026 年 12 月 31 日的收盘价开始。[规则](docs/race.zh-CN.md)

## 能拿它做什么

| 你想 | |
|:--|:--|
| 知道一个策略在港股上扣完印花税、佣金和滑点还剩多少 | `uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700`<br>[公式和参数](docs/verify.zh-CN.md) · [16 个策略的排名](https://billpwchan.github.io/futu_algo/board/) |
| 让它在富途模拟盘里自己跑 | `uvx futu-algo web --demo` 先用模拟账户看看控制台<br>[OpenD、全部命令、用 Python 写策略](docs/paper-trading.zh-CN.md) |
| 知道去年的买卖有没有跑赢什么都不动 | 把富途、moomoo、IBKR 或任何券商的账单放进[这个页面](https://billpwchan.github.io/futu_algo/#view)，文件只在页面里读取，不会上传<br>[文件在哪里导出，结果怎么算](docs/review.zh-CN.md) |
| 下单前多问一句 | `uvx futu-algo ask 卖 100 NVDA`<br>[它会回答什么](docs/do-nothing.zh-CN.md#问) · [在浏览器里问](https://billpwchan.github.io/futu_algo/) |
| 看一个机器人、一个 AI 或者一个朋友是有本事还是运气好 | `uvx futu-algo score trades.csv`<br>[三个什么都不懂的对手](docs/do-nothing.zh-CN.md#记分) |
| 让你的 agent 下单前先问它 | `npx skills add billpwchan/futu_algo`，Claude Code 里用 `/plugin install do-nothing --marketplace billpwchan/futu_algo`<br>[写在脚本或机器人里](docs/do-nothing.zh-CN.md#放在你的-agent-旁边) |

`uvx` 随 [uv](https://docs.astral.sh/uv/) 一起装好，用完不留东西。没有 uv 的话：`pip install futu-algo`。

## 别动

```python
def trade(portfolio, market=None, news=None):
    return portfolio
```

这就是它的全部策略，这里的一切都和它比。行情好的时候，会交易的 AI 都能拿出一份赚钱的成绩，别动就是对照组。一个 agent 如果赢不了一个原样返回参数的函数，早点知道比较好。

它也不是总对。涨 10% 止盈、跌 8% 止损这类常见规则有十条，2023 到 2026 年放到美股和港股上逐年比，[74 场里它赢了 37 场](docs/do-nothing.zh-CN.md#它的战绩)。股票整体不行的时候，它就输。

## 我们量过的

<a href="docs/ai-traders.zh-CN.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/darts-dark.zh-CN.png">
    <img src="docs/images/darts.zh-CN.png" alt="100 支飞镖里成绩不输给模型的有几支。按日志算：MiniMax-M2 1，DeepSeek V3.1 2，Claude 3.7 Sonnet 14，GPT-5 15，Gemini 2.5 Flash 24，Qwen3 Max 35。从日志公开那天起跟单：6，47，26，27，8，19。">
  </picture>
</a>

- **六个 AI 炒股。** [AI-Trader](https://github.com/HKUDS/AI-Trader) 公开了六个大模型的每一笔买卖。按日志算，100 支随机的飞镖里只有一两支不输给最好的两个。从日志公开那天起照着跟单，没有一个能到 5 支以下。两个星期太短，谁好谁坏都还说不准。[全部数字，以及怎么把你的 agent 加进来](docs/ai-traders.zh-CN.md)
- **16 个策略**，放到 2016–2025 年的恒指成分股上，名单按当时的算，退市的也在里面。扣完成本，[只有 1 个](https://billpwchan.github.io/futu_algo/board/)跑赢拿着不动。加一个 YAML 文件、开一个 PR，就能把你的策略放上去。

## 开发

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

[架构](docs/ARCHITECTURE.md) · [参与贡献](CONTRIBUTING.md)。最需要的是再支持一家券商的文件。

作者 [Bill Chan](https://github.com/billpwchan)，Apache 2.0 许可。数字用 [D-DIN](https://www.datto.com/fonts/d-din) 字体（SIL Open Font License）。和富途、moomoo、盈透没有关联。

仅供学习和研究。比赛、复盘和回测说的都是过去。本仓库的任何内容都不是投资建议，「别动」这条建议也不是。
