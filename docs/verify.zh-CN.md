# 验证一个策略

[English](verify.md)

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
名单在 [`hsi.csv`](../src/futu_algo/verify/universes/hsi.csv)，2015 年以来 113 只股票，和恒指公司每季的
检讨公告逐期核对过。每段单独跑，再按时间合起来算年化；没有数据的股票会点名，并说明占多少。

113 只股票的日线打包在 [`data` release](https://github.com/billpwchan/futu_algo/releases/tag/data)，
第一次运行时自动下载，之后只用本地缓存。

## 策略榜

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/site-board-dark.zh-CN.png">
    <img src="images/site-board.zh-CN.png" alt="策略榜：恒指成分股按当时的名单跑 2016–2025，16 个策略里只有 1 个扣完成本还跑赢拿着不动">
  </picture>

[billpwchan.github.io/futu_algo](https://billpwchan.github.io/futu_algo/board/) 上，每个策略都按上面这种方式
在恒指成分股上跑过十年（2016–2025，每只 10 万港元，富途固定套餐，滑点每边一个价位），按扣完成本后的
年化排名，旁边是同样的股票拿着不动。点开一行能看到完整的结单和逐年对比。

2026 年 12 月的结果：16 个策略里只有 1 个（KDJ 超卖金叉，年化 +1.2%）扣完成本还跑赢拿着不动（+0.9%），
同期盈富基金 2800 是 +4.3%。不扣成本时 13 个是赚的，其中 10 个扣完成本变成了亏。

榜上有 7 个内置策略、6 个经典公式，还有 3 个让 Claude 写的「能在港股赚钱的通达信公式」，一个字没改。

想把你的策略放上去：在 [`board/strategies`](../board/strategies) 加一个 YAML 文件，开一个 PR。

```yaml
name: 5 日线上穿 20 日线
author: your-github-name
formula: |
  BUY: CROSS(MA(C,5), MA(C,20));
  SELL: CROSS(MA(C,20), MA(C,5));
```

CI 用同一份数据、同样的条件验证它，把结单写进检查结果；合并之后榜单自动更新。本地跑整个榜：
`futu-algo board`。
