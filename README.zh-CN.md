# 别动

**一个什么都不做的交易 agent。** 它的全部策略：

```python
def trade(portfolio, market=None, news=None):
    return portfolio
```

这个仓库剩下的代码都用来记分。

### [在浏览器里问它](https://billpwchan.github.io/futu_algo/)

[English](README.md) · [方法和战绩](docs/do-nothing.zh-CN.md) · [复盘去年的买卖](#轮到你了) · [更新记录](CHANGELOG.md)

<a href="https://billpwchan.github.io/futu_algo/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/ask-dark.zh-CN.png">
    <img src="docs/images/ask.zh-CN.png" alt="我想卖出 NVDA。别动。2023 年以来，13 周里跌了 30% 以上的美股，接下来 13 周跑赢现金的占 43%，跑赢标普 500 的占 38%。">
  </picture>
</a>

## 动手之前先问一句

```bash
uvx futu-algo ask 卖 100 NVDA
```

```text
「别动」的建议：别动。

  你     卖 100 股 NVDA，每股 141.44，共 US$14,144
  别动   100 股 NVDA 拿着

NVDA 最近 13 周跌了 36%。2023 年以来，13 周里跌了 30% 以上的美股有 2,307
次，接下来 13 周跑赢现金的占 43%，跑赢标普 500 的占 38%。
跑赢现金的比例，最差的一季是 8%，最好的一季是 64%。
这一笔的费用是 US$2.58。

按 2026 年 12 月 21 日的收盘价记下了，第 1 笔，在 ~/.do-nothing.csv。过些日
子看谁对：futu-algo score
```

美股、港股和 ETF 都行，写代码就好。数字怎么变，建议都不变。

有人问你该不该卖？把答案发给他：[billpwchan.github.io/futu_algo/?sell=NVDA](https://billpwchan.github.io/futu_algo/?sell=NVDA)

过几个星期，它告诉你谁对。下面这本账是虚构的，价格是真实的。这一本里「别动」输了：

```text
$ uvx futu-algo score

这些想法比「别动」多赚 US$9,037。
2026 年 9 月 25 日以来记下 10 笔。按 2026 年 12 月 21 日的价格，值得做的有
7 笔。

          笔数   值得做      比别动
  你         5        4   +US$9,264
  agent      5        3     −US$227

  幸好别动
  2026-10-02   agent   买 20 股 MSFT，517.50              −US$1,163
  2026-09-25   agent   买 100 股 腾讯控股 00700，436.59   −US$1,123
  2026-10-09   你      卖 40 股 AAPL，336.64                −US$225

  值得动手
  2026-09-25   你      卖 50 股 NVDA，225.09   +US$4,171
  2026-11-20   你      买 60 股 PLTR，143.52   +US$3,809
  2026-10-30   agent   买 10 股 META，614.92   +US$1,077
```

账本是你电脑上的一个 CSV 文件，什么都不会发出去。价格是全市场一个文件，所有人下载的都一样。

## 放在你的 agent 旁边

会交易的 AI，或者天天告诉你该买什么的 AI，得有个东西来比。「别动」就是对照组。装上这个 [Agent Skill](https://agentskills.io)，agent 每次下单前先问它一句，把回答转告你；每个想法都记在提出它的人名下，以后一起算分。它不拦单，也不下单。

```bash
npx skills add billpwchan/futu_algo                                  # Codex、Cursor 等
/plugin install do-nothing --marketplace billpwchan/futu_algo        # Claude Code
```

写在脚本或机器人里，放在下单之前：

```python
import subprocess
subprocess.run(["uvx", "futu-algo", "ask", "buy", "10", "NVDA", "--by", "my-bot", "--json"])
```

一个 agent 如果赢不了一个原样返回参数的函数，早点知道比较好。

## 它的战绩

十条常见的规则，比如涨 10% 止盈、跌 8% 止损、跟着 40 周均线走，放到 5 美元以上的美股和 1 港元以上的港股上，从 2023 年起逐年比。卖出后的钱放短期国债，规则都不收费用。

<a href="docs/do-nothing.zh-CN.md#它的战绩">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/record-dark.zh-CN.png">
    <img src="docs/images/record.zh-CN.png" alt="74 场，赢 37 场。美股：2023 年 7 条规则赢 6 条，2024 年 10 条赢 6 条，2025 年 10 条全赢，2026 年 10 条赢 2 条。港股：7 条赢 0 条，10 条赢 4 条，10 条赢 9 条，10 条赢 0 条。">
  </picture>
</a>

算到 2026 年 12 月 21 日，正好一半。不数股票只数、改看平均涨幅，是 74 场赢 46 场。股票整体不行的时候它就输：港股平均一只 2023 年跌 13%、2026 年跌 16%；美股 2026 年平均只涨 4%，和短期国债差不多。算上成本又不一样：2016–2025 年的恒指成分股，扣掉印花税、佣金和滑点，[策略榜](https://billpwchan.github.io/futu_algo/board/)上 16 个策略它赢了 15 个。

[每条规则逐年的结果](docs/do-nothing.zh-CN.md#它的战绩)，以及为什么这些数字还是偏向它。

## 轮到你了

去年你自己的买卖，跑赢什么都不动了吗？把富途、moomoo、IBKR 或任何券商的账单放进[这个页面](https://billpwchan.github.io/futu_algo/#view)。文件只在页面里读取，不会上传。

<a href="https://billpwchan.github.io/futu_algo/#view">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/review-dark.zh-CN.png">
    <img src="docs/images/review.zh-CN.png" alt="示例账户：2025 年 56 笔买卖，比什么都不动少赚 HK$338,866。账户收益 23.2%，一笔都不做是 55.4%。">
  </picture>
</a>

图里的账户是虚构的，价格是真实的。它 2025 年赚了 23.2%，在券商的 App 里看是不错的一年；如果 1 月 1 日以后一笔都不做，会赚 55.4%。

每一笔都按年底的价格重算，股息、拆股和费用都算在内，全部加起来正好等于你的账户减去一笔都没做的同一个账户。你会看到哪几笔决定了这一年，卖飞了什么，躲过了什么，以及你、什么都不动、标普 500、恒生指数用同样的钱各赚多少。

| 券商 | 文件 |
|:--|:--|
| 富途 | 已经过完的年份：年度账单（`.xlsx`），手机 App 的 账户 → 全部 → 我的税表。里面有持仓，所以能算收益率 |
| 富途、moomoo | 今年到现在：电脑版的 账户 → 历史，导出成交记录 |
| 盈透 IBKR | 活动报表（Activity statement），Annual 或 Year to Date，语言选英文，CSV |
| 其他 | 有日期、方向、代码、数量、价格的 CSV（[模板](site/samples/template.csv)），或者从表格里复制这些行，直接在页面粘贴 |

打不开的文件请开一个 [issue](https://github.com/billpwchan/futu_algo/issues/new/choose)，贴表头那一行就够，不要贴成交。

在终端里：`uvx futu-algo review 年度账单.xlsx`。`--json` 输出全部数字，`--detail` 列出每一笔。`--opend` 从正在运行的[富途 OpenD](https://openapi.futunn.com/futu-api-doc/) 只读取出今年的成交。没有 [uv](https://docs.astral.sh/uv/) 的话先 `pip install futu-algo`。

`trade-review` 这个 Skill 让 agent 替你做同样的事，给它文件或截图都行。[复盘是怎么算的](docs/review.zh-CN.md)。

## 一个策略，先验证再交易

`verify` 把同一个问题用在一条规则上：它在港股上扣完印花税、佣金和滑点还剩多少，跑不跑得赢拿着不动？

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700
```

<a href="https://billpwchan.github.io/futu_algo/board/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/site-board-dark.zh-CN.png">
    <img src="docs/images/site-board.zh-CN.png" alt="策略榜：恒指成分股按当时的名单跑 2016–2025，16 个策略里只有 1 个扣完成本还跑赢拿着不动">
  </picture>
</a>

恒指成分股按当时的名单，退市的也在里面，16 个策略只有 1 个跑赢拿着不动。加一个 YAML 文件、开一个 PR，就能把你的策略放上去。

- [验证一个策略](docs/verify.zh-CN.md)：公式、参数、恒指成分股、策略榜
- [控制台和富途模拟盘](docs/paper-trading.zh-CN.md)：网页控制台、OpenD、全部命令、用 Python 写策略
- [架构](docs/ARCHITECTURE.md)

## 开发

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

复盘有两份实现：页面用的 [JavaScript](site/static/review) 和终端用的 [Python](src/futu_algo/review)，照同一份规格分开写。测试要求两边数字一致，也要和逐日模拟的虚构账户对得上，那些账户旁边都有一个一笔不做的对照。最需要的贡献是再支持一家券商的文件，见 [CONTRIBUTING](CONTRIBUTING.md)。

作者 [Bill Chan](https://github.com/billpwchan)，Apache 2.0 许可。数字用 [D-DIN](https://www.datto.com/fonts/d-din) 字体（SIL Open Font License）。和富途、moomoo、盈透没有关联。

仅供学习和研究。概率、复盘和回测说的都是过去。本仓库的任何内容都不是投资建议，「别动」这条建议也不是。
