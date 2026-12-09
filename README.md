<a href="https://github.com/billpwchan/billpwchan"><img src="https://raw.githubusercontent.com/billpwchan/billpwchan/output/banner-futu_algo.svg" alt="futu_algo" width="100%"></a>

# futu_algo

**在港股上用真钱之前，先看一个策略扣完印花税、佣金和滑点还剩多少，跑不跑得赢拿着不动。**

[策略榜](https://billpwchan.github.io/futu_algo/) · [交易账单](https://billpwchan.github.io/futu_algo/bill/) · [更新记录](CHANGELOG.md) · [English](README.en.md)

[![CI](https://img.shields.io/github/actions/workflow/status/billpwchan/futu_algo/ci.yml?style=flat-square&color=161b22&label=CI)](.github/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/futu-algo?style=flat-square&color=161b22)](https://pypi.org/project/futu-algo/)
[![Python](https://img.shields.io/badge/python-3.11%2B-161b22?style=flat-square)](pyproject.toml)
[![License](https://img.shields.io/github/license/billpwchan/futu_algo?style=flat-square&color=161b22)](LICENSE)

[![策略榜：恒指成分股按当时的名单跑 2016–2025，16 个策略里只有 1 个扣完成本还跑赢拿着不动](docs/images/site-board.png)](https://billpwchan.github.io/futu_algo/)

在富途买卖一次 10 万港元的腾讯，印花税、交易所收费和券商收费加起来是 HK$315，一个来回 0.32%，
还没算滑点。一年来回二三十次的策略，光成本每年就是 6% 到 10%。多数回测不算这些，或者只算一个
笼统的佣金率；futu_algo 逐项算，用每一天当时在用的收费表，再拿同一只股票、同一段时间拿着不动来比。

## 一条命令

```bash
uvx futu-algo verify "BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));" 00700
```

```
  腾讯控股 00700
  BUY: CROSS(MA(C,5),MA(C,20)); SELL: CROSS(MA(C,20),MA(C,5));
  2016-12-09 → 2026-12-09 · 本金 10 万港元 · 富途固定套餐 · 滑点每边 1 个价位

  不扣成本        +65.1%  ██████████████████████████████████▊
    印花税        −21.8%                         ▐██████████▊
    交易所收费     −2.2%                        █▏
    券商收费       −8.2%                   ▐████▏
    滑点          −11.8%             ▐█████▋
  扣完成本        +21.1%  ███████████▎
  拿着不动        +97.4%  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  成本吃掉了毛利的 68%，扣完不如拿着不动。

  72 个来回        平均每个毛赚 0.65%，回本要 0.44%
  去掉最赚的 4 个  −61.3%
  跑赢拿着不动     11 年里有 4 年
  最大回撤         −49.6%，拿着不动 −69.7%
```

不需要券商账户，也不需要 OpenD。日线来自东方财富（没有的依次用腾讯、Yahoo），分红、拆股和实物分派都算进去：
下单按当时的真实价格，拿着的人收到分红。公式照通达信、富途的写法写；用到未来函数（`ZIG`、`BACKSET`
等）或日线里没有的数据，会告诉你是第几行，不会悄悄近似。

没有 [uv](https://docs.astral.sh/uv/) 的话，`pip install futu-algo` 之后用 `futu-algo verify ...`。

| 参数 | 作用 |
|:--|:--|
| `macd`、`kdj`、`rsi`、`ma_cross`、`ema_ribbon`、`boll`、`donchian` | 内置策略，可以代替公式；`-p fast_period=10` 改参数 |
| `--universe hsi` | 代替股票代码：恒指成分股，按当时的名单（见下） |
| `--start 2019-01-01 --end 2024-12-31` | 时段，默认最近十年 |
| `--ticket 50000` | 本金，默认 10 万港元 |
| `--plan statutory` | 只算法定收费，不算券商；`--commission 0.03 --min-commission 3 --platform-fee 15` 自定义套餐 |
| `--hold 20` | 买入后持有 N 天就卖，给只有 BUY 的公式用 |
| `--card` | 存一张分享图 |
| `--detail` | 逐年、其他本金和收费表 |
| `--json` | 全部数字 |

## 恒指成分股，按当时的名单

```bash
uvx futu-algo verify macd --universe hsi
```

只拿今天的恒指成分股回测十年，等于事先知道了谁会留下来。`--universe hsi` 用的是每只股票在指数里的
那几段时间：进指数那天起才能买，被剔除前一天全部卖出，已经退市的（恒生银行、利丰、百丽……）也在里面。
名单在 [`hsi.csv`](src/futu_algo/verify/universes/hsi.csv)，2015 年以来 113 只股票，和恒指公司每季的
检讨公告逐期核对过。每段单独跑，再按时间合起来算年化；没有数据的股票会点名，并说明占多少。

113 只股票的日线打包在 [`data` release](https://github.com/billpwchan/futu_algo/releases/tag/data)，
第一次运行时自动下载，之后只用本地缓存。

## 策略榜

[billpwchan.github.io/futu_algo](https://billpwchan.github.io/futu_algo/) 上，每个策略都按上面这种方式
在恒指成分股上跑过十年（2016–2025，每只 10 万港元，富途固定套餐，滑点每边一个价位），按扣完成本后的
年化排名，旁边是同样的股票拿着不动。点开一行能看到完整的结单和逐年对比。

2026 年 12 月的结果：16 个策略里只有 1 个（KDJ 超卖金叉，年化 +1.2%）扣完成本还跑赢拿着不动（+0.9%），
同期盈富基金 2800 是 +4.3%。不扣成本时 13 个是赚的，其中 10 个扣完成本变成了亏。

榜上有 7 个内置策略、6 个经典公式，还有 3 个让 Claude 写的「能在港股赚钱的通达信公式」，一个字没改。

想把你的策略放上去：在 [`board/strategies`](board/strategies) 加一个 YAML 文件，开一个 PR。

```yaml
name: 5 日线上穿 20 日线
author: your-github-name
formula: |
  BUY: CROSS(MA(C,5), MA(C,20));
  SELL: CROSS(MA(C,20), MA(C,5));
```

CI 用同一份数据、同样的条件验证它，把结单写进检查结果；合并之后榜单自动更新。本地跑整个榜：
`futu-algo board`。

## 你自己的交易账单

[billpwchan.github.io/futu_algo/bill](https://billpwchan.github.io/futu_algo/bill/)：从富途牛牛电脑版导出
成交记录（简体、繁体或英文界面都可以），拖进页面，就能看到这一年的港股交易交了多少印花税、交易所收费和
券商收费，平仓的来回扣完成本还剩多少，按股票分开列，还能存成图。文件只在浏览器里读取和计算，不会上传。

<img src="docs/images/bill-card.png" alt="交易账单的分享图（示例交易）：一年交给成本的总额，以及平仓来回扣完成本的瀑布图" width="360">

## 给 AI 用

AI 写交易策略很快，也很容易说「这个策略能赚钱」。装上 `hk-strategy-verify` 这个 Skill，Claude Code、
Codex、Cursor 在说一个港股策略能赚钱之前，会先跑一遍 verify，把扣完成本、和拿着不动比的结果照实告诉你。

```bash
# Claude Code
/plugin marketplace add billpwchan/futu_algo
/plugin install hk-strategy-verify@futu-algo

# Codex、Cursor 和其他支持 Agent Skills 的工具
npx skills add billpwchan/futu_algo
```

Skill 本身在 [`skills/hk-strategy-verify/SKILL.md`](skills/hk-strategy-verify/SKILL.md)。

## 网页控制台和富途模拟盘

```bash
uvx futu-algo web --demo      # 不需要账户，在模拟的 OpenD 上试
```

打开 <http://127.0.0.1:8765/>。两个视图用同一张结单：

- **验证**：不需要账户。写公式或选内置策略，填股票、本金、时段和收费套餐，得到同样的结单、每周的账户
  曲线、逐年和拿着不动的对比、几只股票时的排名、分享图，以及对应的命令行。
- **运行**：同一个策略在富途模拟盘上跑，结单来自引擎自己的成交，按发出信号那根 K 线的收盘价计价，
  另有持仓、逐笔成交和引擎控制（开始、暂停开新仓、全部卖出、停止）。

![控制台的验证视图：腾讯的均线交叉策略，成本吃掉了毛利的 68%，扣完不如拿着不动](docs/images/console-verify.png)

接真实行情和模拟盘需要 [Futu OpenD](https://www.futunn.com/download/OpenAPI)，登录并有港股行情权限（LV1
以上）：

```bash
pip install futu-algo
futu-algo init config.yaml           # 带注释的配置文件和 .env.example
futu-algo check -c config.yaml       # 检查配置、OpenD、额度和模拟账户
futu-algo web -c config.yaml         # 控制台，在「运行」视图开始
```

只支持模拟盘（`SIMULATE`）。`REAL` 已经实现但上了两道锁：配置里 `trading.allow_real: true`，并且环境变量
`FUTU_ALGO_ALLOW_REAL=1`。

<details>
<summary><b>全部命令</b></summary>

| 命令 | 作用 |
|:--|:--|
| `futu-algo verify <公式或策略> <股票…> \| --universe hsi` | 扣完港股成本的结单，不需要账户 |
| `futu-algo board [board]` | 在本地跑整个策略榜，写出 `results.json` 和排名表 |
| `futu-algo web --demo` | 控制台，模拟的 OpenD 和行情 |
| `futu-algo web -c config.yaml [--engine]` | 控制台；`--engine` 同时开始模拟盘 |
| `futu-algo trade -c config.yaml [--dry-run]` | 无界面跑模拟盘；`--dry-run` 只在本地成交 |
| `futu-algo backtest -c config.yaml -s rsi -p period=9 --symbols HK.00700` | 用富途分钟线回测 |
| `futu-algo replay -c config.yaml --start 2026-09-01` | 把缓存的 K 线回放给实盘引擎，看它会怎么做 |
| `futu-algo screen -c config.yaml -p liquid_uptrend` | 富途服务器端选股 |
| `futu-algo data fetch\|list\|quota -c config.yaml` | K 线缓存和历史额度 |
| `futu-algo strategies [--json]` | 内置策略和参数 |
| `futu-algo account\|positions\|orders -c config.yaml` | 查看富途账户 |
| `futu-algo cancel-all\|flatten -c config.yaml` | 紧急操作 |

配置都在一个 YAML 文件里（[示例](src/futu_algo/example_config.yaml)），密钥只通过环境变量读取。
任何配置项都可以在命令行用 `--set trading.timeframe=5M` 覆盖。

</details>

<details>
<summary><b>用 Python 写策略</b></summary>

策略返回指标列和每根 K 线的信号：`1` 持有，`0` 空仓，`NaN` 不变。通达信函数保持通达信的语义，公式可以
逐行翻译。同一个类用在回测、回放和实盘里。

```python
import pandas as pd
from pydantic import Field
from futu_algo.indicators import CROSS, LLV, MA, REF
from futu_algo.strategy import Strategy, StrategyParams, events


class Params(StrategyParams):
    fast: int = Field(20, ge=2)
    slow: int = Field(60, ge=3)


class PullbackTrend(Strategy):
    name = "pullback_trend"
    title = "MA trend with pullback entry"
    Params = Params

    def warmup_bars(self) -> int:
        return self.params.slow

    def indicators(self, bars: pd.DataFrame) -> pd.DataFrame:
        c = bars["close"]
        return pd.DataFrame(
            {"fast": MA(c, self.params.fast), "slow": MA(c, self.params.slow), "low20": LLV(bars["low"], 20)},
            index=bars.index,
        )

    def signals(self, bars, ind):
        buy = CROSS(ind["fast"], ind["slow"]) & (bars["close"] > REF(ind["low20"], 1) * 1.05)
        return events(buy, CROSS(ind["slow"], ind["fast"]))
```

把文件放在配置里 `strategy_paths` 列出的文件夹，用 `name: pullback_trend` 引用。

</details>

## 开发

```bash
git clone https://github.com/billpwchan/futu_algo.git && cd futu_algo
pip install -e ".[dev]"
pytest                       # 单元、集成和对拍测试；需要 Node 的网页测试没有 Node 时跳过
ruff check . && mypy
pip install -e ".[e2e]" && pytest -m e2e     # 控制台的浏览器测试（Chromium）
site/build.sh _site          # 生成策略榜和账单网站
```

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) 讲设计、成交时点和已知的局限。

---

作者 [Bill Chan](https://github.com/billpwchan)，Apache 2.0 许可。数字用 [D-DIN](https://www.datto.com/fonts/d-din)
字体（SIL Open Font License）。同系列：[futu_tick_downloader](https://github.com/billpwchan/futu_tick_downloader)（逐笔数据）·
[strategy_powerbacktest](https://github.com/billpwchan/strategy_powerbacktest)（研究回测）。

<details>
<summary><b>免责声明</b></summary>

仅供学习和研究。股票交易有亏损的风险。回测和模拟盘的结果不代表实盘表现。本仓库的任何内容都不是投资建议，
作者不对任何交易结果负责。
</details>
