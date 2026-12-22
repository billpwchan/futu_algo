# How a review is worked out

[中文](review.zh-CN.md)

A review answers one question about one calendar year: what would this account hold if none of the
year's trades had been made, and how does that compare with what it holds now?

## One trade

Take a purchase of 100 shares at 50 that closes the year at 60. Without it the account would have
5,000 more in cash and 100 fewer shares worth 6,000, so the trade added 1,000, less its fee. A sale is
the same with the sign turned round: selling 100 shares at 50 that end the year at 60 cost 1,000,
whatever they were first bought for.

```
score = side × shares × (price at the end + dividends since − trade price) − fee
```

`side` is +1 for a purchase and −1 for a sale. Shares and prices are carried through any split
between the trade and the end of the year. The scores of all trades add up to the account as it is
minus the account with no trades in it. There is no remainder: that is what the sum means.

## The parts

The same total, divided another way. Inside the year, a purchase and a later sale of the same stock
(or a sale and a later purchase) make a round trip, first in, first out.

| Part | What it holds |
|:--|:--|
| Round trips that made money, that lost | shares × (sale − purchase), with dividends in between |
| Bought and still held | the purchases left over, at the price at the end |
| Sold what you already had | the sales left over: what the shares did after they left |
| Fees | every fee in the file |

## Returns

A statement with holdings (Futu's yearly statement, IBKR's activity statement) also gives
returns. The account's is its profit over the average capital in it, deposits and withdrawals
weighted by the days they were there (Modified Dietz). "Doing nothing" holds the opening shares and
cash to the end of the year; a deposit stays in cash and shares moved in from another broker stay as
they are. The index figures put the same opening value and the same
deposits into VOO or 2800 with dividends reinvested. All four are divided by the same capital, so
they can be compared.

Interest, money-market funds, currency exchange and share offers are in the account's return but are
not trades. The page shows them as one amount. Margin interest is in that amount too, not in the
score of the purchases it paid for.

## Prices

One file a year holds the weekly closes, splits and dividends of 10,000 to 16,000 US and Hong Kong
stocks, ETFs and REITs. The browser downloads the whole file and looks the stocks up in it, so the
request says nothing about what is in the account. It is rebuilt after every US close by the
[`Prices` workflow](../.github/workflows/prices.yml) from Yahoo's data; Hong Kong year ends come from
Tencent for the 400 or so most traded stocks, because Yahoo leaves out the closing auction of a half
day. For the others the year end can be a percent or two off.

A statement's own closing prices are used before the table's.

## How it is checked

- A [test](../tests/test_review_truth.py) lives through invented accounts day by day: long and short
  positions, margin, deposits, shares moved in, options that expire, are exercised or are sold early,
  splits and dividends, in three base currencies. It keeps a second account that makes none of the
  trades, and the review has to find the difference between the two from the statement alone.
- The review is written twice, in JavaScript and in Python. Both have to give the
  [same report](../tests/test_review_parity.py), field by field.

## What is left out, and said

The page and the terminal say these things right under the total, because they change it.

- A price five times above or below the closes around its day is a slip in the file or a misread date.
  That trade is left out and named. One and a half times is counted and named.
- When none of a stock's prices fit, the ticker has passed to another company. The table is not used
  for it.
- Rows that could not be read, orders whose status does not say they were filled, and currencies
  without a rate are left out and counted.
- Dates that could be day first or month first are read as month first.

## Limits

- Prices start on 31 December 2022.
- Options and warrants have no market price in the table. With a statement, positions closed or
  expired within the year are exact, and an option held since the year before and sold early is
  compared with what it was worth on its last day. One still open at the end is priced from the
  statement, or at its last trade. A list of fills cannot tell an option you wrote from one you
  already had; it is taken as written, and the page says so when that matters.
- Stocks that left the exchange, or changed ticker, before December 2026 are missing from the table in
  every year. They are priced at their last trade.
- Shares of another company handed out (a spin-off) count at their value on that day, and the page
  names the stock. Hong Kong distributions of this kind are not in the data.
- US dividends count after 30% tax, or at the rate the statement itself shows. Hong Kong dividends
  count in full.
- Everything is converted at the exchange rate on the last day.
- When a file has no fees, Futu's fixed plan is used and the page says so.
- One year in hindsight does not show whether the decisions were good ones. Holding had its own
  risk, and the next year will have different prices.
