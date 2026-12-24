# Console and Futu paper trading

[中文](paper-trading.zh-CN.md)

`uvx futu-algo web --demo` opens the console on a simulated OpenD. **Verify** lays out the same
statement for a formula or strategy on any HK stocks with no account; **Run** keeps it for the
strategy on your Futu paper account, from the engine's own fills, with holdings, fills and the
engine controls.

![The console's Verify view: a moving-average cross on Tencent, where costs took 68% of what it made before costs and it trails just holding](images/console-verify.png)

With [Futu OpenD](https://www.futunn.com/download/OpenAPI) running:

```bash
pip install futu-algo
futu-algo init config.yaml
futu-algo check -c config.yaml
futu-algo web -c config.yaml
```

Paper trading (`SIMULATE`) is the supported environment. `REAL` is implemented but needs both
`trading.allow_real: true` and `FUTU_ALGO_ALLOW_REAL=1`.

## Every command

| Command | What it does |
|:--|:--|
| `futu-algo review <file> \| --opend` | A year of your own trades against doing nothing |
| `futu-algo verify <formula or strategy> <stocks…> \| --universe hsi` | What a strategy keeps on Hong Kong stocks after costs; no account |
| `futu-algo board [board]` | Run the whole strategy board locally; writes `results.json` and the ranking |
| `futu-algo web --demo` | The console on a simulated OpenD and prices |
| `futu-algo web -c config.yaml [--engine]` | The console; `--engine` also starts paper trading |
| `futu-algo trade -c config.yaml [--dry-run]` | Paper trading without a screen; `--dry-run` fills locally only |
| `futu-algo backtest -c config.yaml -s rsi -p period=9 --symbols HK.00700` | Backtest on Futu's minute bars |
| `futu-algo replay -c config.yaml --start 2026-09-01` | Play cached bars to the live engine and see what it would do |
| `futu-algo screen -c config.yaml -p liquid_uptrend` | Futu's server-side stock screen |
| `futu-algo data fetch\|list\|quota -c config.yaml` | The bar cache and the history quota |
| `futu-algo strategies [--json]` | Built-in strategies and their parameters |
| `futu-algo account\|positions\|orders -c config.yaml` | Look at the Futu account |
| `futu-algo cancel-all\|flatten -c config.yaml` | Emergency actions |

Everything is configured in one YAML file ([example](../src/futu_algo/example_config.yaml)); secrets are
read from environment variables only. Any setting can be overridden with `--set trading.timeframe=5M`.

## On a server

[`deploy/systemd`](../deploy/systemd) has a service for the console with its engine and one for OpenD, and the
[`Dockerfile`](../Dockerfile) builds the console alone, with OpenD running beside it. Each file says at the top what to fill in.
The console listens on this computer only; before opening it to others set a token and the names it may be reached by.

## Strategies in Python

A strategy returns indicator columns and a signal for each bar: `1` hold, `0` flat, `NaN` no change. The
TDX functions keep TDX's meaning, so a formula translates line by line, and one class serves
backtests, replays and trading.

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

Put the file in a folder listed under `strategy_paths` in the configuration and refer to it as
`name: pullback_trend`.
