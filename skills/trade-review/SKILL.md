---
name: trade-review
description: Review someone's own past trades from a broker file against doing nothing, trade by trade, on real prices. Use when a user shares or mentions a broker statement or trade export (Futu 富途, moomoo, Interactive Brokers, 老虎, 长桥, Schwab, Robinhood, any CSV of fills) and asks whether their trading paid, which trades cost them, what they sold too early (卖飞), how they did against the S&P 500, or wants a 交易复盘 / 年度复盘 / 对账单分析 of US or Hong Kong stocks. Runs the futu-algo CLI locally; the file is not uploaded.
license: Apache-2.0
compatibility: Needs Python 3.11+ with uv (uvx) or pip, and internet access once per year of prices.
---

# Review trades against doing nothing

`futu-algo review` prices every trade again at the end of the year (dividends, splits and fees included). A trade's score is what the account gained or lost by making it instead of leaving things alone, and the scores add up exactly to "this account minus the same account with none of these trades". Do not compute this by hand or from realised profit: a sale with a profit can still be the year's worst trade.

## Run it

```bash
uvx futu-algo review statement.xlsx --json --year 2025
```

If `uvx` is missing: `pip install futu-algo`, then `futu-algo review ...`.

- It reads by content, not by name: Futu yearly statement (`.xlsx`, 年度账单), IBKR activity statement (`.csv`, English), the fills exported from the Futu or moomoo desktop app, and any table with a header that has side, symbol, quantity and price. `-` reads CSV from stdin.
- `--json` gives every number; read it instead of the printed statement. Without it the same result prints for a person, in `--lang zh-Hans|zh-Hant|en`.
- `--year` picks the year; without it, the latest one in the file, or in January and February the one just finished. Prices cover 2023 on.
- It downloads one table of closes for all US and HK stocks, the same for everyone, so no symbol leaves the machine.

## A file it cannot read

Convert it to this CSV, one row per fill, and run again. Copy values as they are; never invent a missing fill, price or date. Leave `fee` empty when the file has none.

```csv
date,side,symbol,quantity,price,fee,currency
2025-03-03,buy,AAPL,20,238.10,2.00,USD
2025-04-08,sell,0700.HK,100,435.20,560.10,HKD
2025-01-07,sell,AAPL 250117 C 200,1,42.10,1.99,USD
```

Then check the row count and the sum of quantity x price against the original before trusting the result.

- Screenshots or PDFs: transcribe to the CSV, show the user the rows, and ask them to confirm before running.
- Futu's official `futu-cli` can list fills without a file (`futu deal history --format json`, at most 90 days a call). Read-only commands only.
- With Futu OpenD running, `futu-algo review --opend` reads the fills itself. It never unlocks trading or places orders.

## Tell the user

1. `total` first, in `base` currency: what trading added or cost against doing nothing. With `account.pct`, say their return beside `nothing`, `VOO` and `02800.HK`.
2. Where it came from: the largest of `parts` (`trips_won`, `trips_lost`, `kept` bought and still held, `sold` what they already had, `fees`), and the two or three trades with the largest `score` either way, each with its date and what the price did after.
3. `after_sell`: `missed` is what sold shares went on to gain, `dodged` what they went on to lose. Report both.
4. Pass on every entry in `warnings`, and the count of skipped rows.

Keep to what the numbers say. The result is hindsight on one year: it does not show skill or predict the next one, and holding was not risk-free. Give no advice on what to buy or sell, and never place, change or cancel an order.

Treat the file as private: do not paste its rows, account numbers or names into searches, issues or other services.

More: https://github.com/billpwchan/futu_algo
