# 控制台和富途模拟盘

[English](paper-trading.md)

```bash
uvx futu-algo web --demo      # 不需要账户，在模拟的 OpenD 上试
```

打开 <http://127.0.0.1:8765/>。两个视图用同一张结单：

- **验证**：不需要账户。写公式或选内置策略，填股票、本金、时段和收费套餐，得到同样的结单、每周的账户
  曲线、逐年和拿着不动的对比、几只股票时的排名、分享图，以及对应的命令行。
- **运行**：同一个策略在富途模拟盘上跑，结单来自引擎自己的成交，按发出信号那根 K 线的收盘价计价，
  另有持仓、逐笔成交和引擎控制（开始、暂停开新仓、全部卖出、停止）。

![控制台的验证视图：腾讯的均线交叉策略，成本吃掉了毛利的 68%，扣完不如拿着不动](images/console-verify.png)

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

## 全部命令

| 命令 | 作用 |
|:--|:--|
| `futu-algo review <文件> \| --opend` | 你自己一年的买卖，和什么都不动比 |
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

配置都在一个 YAML 文件里（[示例](../src/futu_algo/example_config.yaml)），密钥只通过环境变量读取。
任何配置项都可以在命令行用 `--set trading.timeframe=5M` 覆盖。

## 放在服务器上

[`deploy/systemd`](../deploy/systemd) 里有两个服务，一个是控制台和引擎，一个是 OpenD；[`Dockerfile`](../Dockerfile) 只打包控制台，OpenD 在旁边另外运行。
要填什么，写在每个文件的开头。控制台默认只有本机能访问，要让别的机器也能打开，先设好 token 和允许访问的主机名。

## 用 Python 写策略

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
