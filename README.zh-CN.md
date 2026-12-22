# futu_algo

**这一年的买卖，跑赢什么都不动了吗？** 放进富途、moomoo、IBKR 或任何券商一年的成交，看每一笔多赚或
少赚了多少。

### [在浏览器里打开](https://billpwchan.github.io/futu_algo/)

[English](README.md) · [怎么算的](docs/review.zh-CN.md) · [策略榜](https://billpwchan.github.io/futu_algo/board/) · [更新记录](CHANGELOG.md)

<a href="https://billpwchan.github.io/futu_algo/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/review-dark.zh-CN.png">
    <img src="docs/images/review.zh-CN.png" alt="示例账户：2025 年 56 笔买卖，比什么都不动少赚 HK$338,866。账户收益 23.2%，一笔都不做是 55.4%。">
  </picture>
</a>

图里的账户是虚构的，价格是真实的。它 2025 年赚了 23.2%，在券商的 App 里看是不错的一年；如果 1 月 1 日
以后一笔都不做，会赚 55.4%。

每一笔都按年底的价格重算：买入多赚的是股票后来的涨幅，卖出少赚的也是。股息、拆股和费用都算在内，全部
加起来正好等于你的账户减去一笔都没做的同一个账户。

- **每一笔都画在一条线上**：哪几笔决定了这一年，去掉最差的几笔会怎样。
- **每只股票的一年**，买卖点标在股价上。
- **卖飞了什么，躲过了什么。**
- **你、什么都不动、标普 500、恒生指数**，用同样的钱比。
- **费用**，港股印花税单独列。
- **分享图**默认不带金额，想显示再打开。

文件只在页面里读取，不会上传。价格每年一个文件，有 10,000 到 16,000 只美股和港股，所有人下载的都一样，所以连请求
也看不出你持有什么。

## 用哪个文件

| 券商 | 文件 |
|:--|:--|
| 富途 | 已经过完的年份：年度账单（`.xlsx`），手机 App 的 账户 → 全部 → 我的税表。里面有持仓，所以能算收益率 |
| 富途、moomoo | 今年到现在：电脑版的 账户 → 历史，导出成交记录 |
| 盈透 IBKR | 活动报表（Activity statement），Annual 或 Year to Date，语言选英文，CSV |
| 其他 | 有日期、方向、代码、数量、价格的 CSV（[模板](site/samples/template.csv)），或者从表格里复制这些行，直接在页面粘贴 |

打不开的文件请开一个 [issue](https://github.com/billpwchan/futu_algo/issues/new/choose)，贴表头那一行就够，
不要贴成交。

## 在终端里

```bash
uvx futu-algo review 年度账单.xlsx
```

```text
富途年度账单 · 2025-01-01 → 2025-12-31 · 56 笔成交

2025 年的交易，让你比什么都不动少了 HK$338,866。
56 笔里有 24 笔比不动更好。

一买一卖，赚的   +58,131                                             ███████
一买一卖，亏的  −288,885                 ▐██████████████████████████████████
买入后还拿着的   −10,118                █▎
卖掉原来就有的   −94,545    ▐███████████
费用              −3,450    ▏
合计            −338,866    ▐████████████████████████████████████████

账户这一年
你的账户           +23.2%  ████████████████████▌
什么都不动         +55.4%  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
标普 500（VOO）    +18.9%  ━━━━━━━━━━━━━━━━╸
盈富基金 2800      +32.4%  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━╸

卖飞
28 笔卖出，卖飞了 17 笔：卖掉的股票到 2025-12-31 又多赚了 HK$421,939。另外
11 笔躲过了 HK$161,957 的下跌。
                    数量    价格  之后涨跌   又多赚
04-08     卖  NVDA   100   96.60    +93.1%  +69,964
02-19     卖  PLTR   100  111.48    +59.4%  +51,562
01-08     卖  PLTR    50   68.28     +160%  +42,587
```

`--json` 输出全部数字，`--detail` 列出每一笔。`--opend` 从正在运行的
[富途 OpenD](https://openapi.futunn.com/futu-api-doc/) 只读取出今年的成交。没有
[uv](https://docs.astral.sh/uv/) 的话先 `pip install futu-algo`。

## 给 AI 用

两个 [Agent Skill](https://agentskills.io)，Claude Code、Codex、Cursor 等都能装。`trade-review` 把你手上的
文件或截图整理成复盘，照实报告；`hk-strategy-verify` 在 AI 说一个策略能赚钱之前，先扣完成本验证一遍。

```bash
npx skills add billpwchan/futu_algo                 # Codex、Cursor 等

/plugin marketplace add billpwchan/futu_algo        # Claude Code
/plugin install trade-review@futu-algo
/plugin install hk-strategy-verify@futu-algo
```

## 交易之前，用同一把尺子

`verify` 把同一个问题用在一条规则上：一个策略在港股上扣完印花税、佣金和滑点还剩多少，跑不跑得赢拿着
不动？

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700
```

[![策略榜：恒指成分股按当时的名单跑 2016–2025，16 个策略里只有 1 个扣完成本还跑赢拿着不动](docs/images/site-board.png)](https://billpwchan.github.io/futu_algo/board/)

[策略榜](https://billpwchan.github.io/futu_algo/board/)让 16 个策略在 2016–2025 年的恒指成分股上跑过一遍，
名单按当时的，退市的也在里面。只有 1 个跑赢拿着不动。加一个 YAML 文件、开一个 PR，就能把你的策略放上去。

- [验证一个策略](docs/verify.zh-CN.md)：公式、参数、恒指成分股、策略榜
- [控制台和富途模拟盘](docs/paper-trading.zh-CN.md)：网页控制台、OpenD、全部命令、用 Python 写策略
- [架构](docs/ARCHITECTURE.md)

## 开发

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e
```

复盘有两份实现：页面用的 [JavaScript](site/static/review) 和终端用的 [Python](src/futu_algo/review)，照同一份
规格分开写。测试要求两边数字一致，也要和逐日模拟的虚构账户对得上，那些账户旁边都有一个一笔不做的对照。最需要的贡献是再支持一家券商的文件，见 [CONTRIBUTING](CONTRIBUTING.md)。

作者 [Bill Chan](https://github.com/billpwchan)，Apache 2.0 许可。数字用
[D-DIN](https://www.datto.com/fonts/d-din) 字体（SIL Open Font License）。和富途、moomoo、盈透没有关联。

仅供学习和研究。复盘是一年的事后结果，回测和模拟盘也不代表实盘表现。本仓库的任何内容都不是投资建议。
