# How a review is worked out

[中文](review.zh-CN.md)

A review answers one question about one calendar year: what would this account hold if none of the
year's trades had been made, and how does that compare with what it holds now?

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/review-dark.png">
    <img src="images/review.png" alt="An example account: 56 trades in 2025 left it HK$338,866 behind doing nothing. It returned 23.2%; untouched it would have returned 55.4%.">
  </picture>

The account in the picture is invented; the prices are real. It made 23.2% in 2025 and would look
like a good year in any broker's app. Left alone on 1 January, it would have made 55.4%.

## From memory

The [front page](https://billpwchan.github.io/futu_algo/#year) gives the same sum without a file, for up to three trades somebody
remembers. It opens on this in December and January.

- Doing nothing is no buying and no selling: what was held on 1 January is still held today. A stock bought this year and sold
  again therefore counts for what it made. One bought before and sold this year is compared with having kept it. One bought
  before and still held is doing nothing, and counts for 0.
- Prices are the ones typed in: what was paid, what it was sold at, and today's. Nothing is looked up, so any stock will do.
- "The costliest move" is the one purchase or sale that, left out, would leave the most money more.
- Fees are Futu's fixed plan and the statutory charges, as in the review. Dividends are not in it. US dollars count as HK$7.80
  when there are stocks of both markets. After a split, all prices have to be in today's shares; the page asks when two are five
  times apart.
- What is written down stays in the page and is gone when it closes. The picture is drawn there too.

[`recall.js`](../site/static/home/recall.js) works it out; [its test](../tests/js/recall.test.mjs) has the answers worked out by hand, and holds
it to the review on random trades.

## The file

| Broker | File |
|:--|:--|
| Futu | A finished year: the yearly statement (年度账单, `.xlsx`), in the phone app under Accounts → All → My tax forms. It has your holdings, so the review can show returns |
| Futu, moomoo | This year so far: the filled orders under Accounts → History, exported from the desktop app |
| Interactive Brokers | Activity statement, Annual or Year to Date, English, CSV |
| Any other | A CSV with date, side, symbol, quantity and price ([template](../site/samples/template.csv)), or the rows pasted from a spreadsheet |

A file that does not open is worth an [issue](https://github.com/billpwchan/futu_algo/issues/new/choose):
the header row is enough, never the trades.

In a terminal: `uvx futu-algo review statement.xlsx`. `--json` gives every number, `--detail` every
trade. `--opend` reads the year's fills from a running
[Futu OpenD](https://openapi.futunn.com/futu-api-doc/en/), read-only. Without
[uv](https://docs.astral.sh/uv/): `pip install futu-algo`.

The `trade-review` skill lets an agent do the same with whatever file or screenshot you have.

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
day. For the others the year end can be a percent or two off. Yahoo lists a US dividend a day or two after
its ex-date, so the newest one can be missing until the next rebuild.

A statement's own closing prices are used before the table's.

## How it is checked

- A [test](../tests/test_review_truth.py) lives through invented accounts day by day: long and short
  positions, margin, deposits, shares moved in, options that expire, are exercised or are sold early,
  splits and dividends, in three base currencies. It keeps a second account that makes none of the
  trades, and the review has to find the difference between the two from the statement alone, and
  again from nothing but the list of fills.
- [Files with something wrong in them](../tests/test_review_cases.py), such as a digit too many, an
  assignment far from the market or one export joined to itself, each with its answer worked out by
  hand.
- The review is written twice, in JavaScript and in Python. Both have to give the
  [same report](../tests/test_review_parity.py), field by field.

## What is left out, and said

The page and the terminal say these things right under the total, because they change it.

- A price five times above or below the closes around its day is a slip in the file or a misread date.
  That trade is left out and named. One and a half times is counted and named. Shares that changed
  hands at the strike of an option in the file are an exercise or an assignment and are not checked.
- When a stock's prices fit on none of its days, or its only price is five times off, the ticker has
  passed to another company. The table is not used for it, and the stock is named.
- An amount that is not quantity × price, beyond what fees and rounding explain, is not used. The
  number of such rows is given.
- An option that ran out in the money while the file does not show how it ended counts at what it was
  worth that day, by the close of its stock, and is named. If the stock has no price it counts as
  worth nothing, and is named too.
- Rows that repeat another one exactly are counted, and their number is given.
- Rows that could not be read, orders whose status does not say they were filled, and currencies
  without a rate are left out and counted.
- Dates that could be day first or month first are read as month first.

## Limits

- Prices start on 31 December 2022.
- Options and warrants have no market price in the table. One bought and sold within the year needs
  none. One still open at the end is priced from the statement, or at its last trade. When its stock
  splits ten for one, one contract becomes ten at a tenth of the strike; other ratios are not followed.
- An option held since the year before belongs to doing nothing. If it was exercised or assigned, the
  shares it turned into are in both accounts, and that trade is not scored. If it was sold early, it is
  compared with what it was worth on its last day, by its stock's close of that week.
- For Hong Kong options the file names the stock by letters the table does not know, so those count as
  worth nothing at expiry, and the page names them.
- Stocks that left the exchange, or changed ticker, before December 2026 are missing from the table in
  every year. They are priced at their last trade.
- Shares of another company handed out (a spin-off) count at their value on that day, and the page
  names the stock. Hong Kong distributions of this kind are not in the data.
- US dividends count after 30% tax, or at the rate the statement itself shows. Hong Kong dividends
  count in full. A short position is charged the same net dividend, a little less than it really pays.
- Everything is converted at the exchange rate on the last day.
- When a file has no fees, Futu's fixed plan is used and the page says so.
- One year in hindsight does not show whether the decisions were good ones. Holding had its own
  risk, and the next year will have different prices.
