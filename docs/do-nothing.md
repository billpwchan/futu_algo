# Do Nothing: method and record

[中文](do-nothing.zh-CN.md)

Do Nothing is an agent whose strategy returns the portfolio it was given
([`agent.py`](../src/futu_algo/nothing/agent.py)). It has two commands. `ask` answers an idea and
writes it down. `score` says what the ideas would have done. The [first screen of the
site](https://billpwchan.github.io/futu_algo/#ask) answers the same way without writing anything down.

<a href="https://billpwchan.github.io/futu_algo/#ask">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/ask-dark.png">
    <img src="images/ask.png" alt="I am about to sell NVDA. Do nothing. Of the US stocks that fell more than 30% in 13 weeks, 43% beat cash over the next 13 and 38% beat the S&amp;P 500.">
  </picture>
</a>

## Ask

```bash
futu-algo ask sell 100 NVDA
futu-algo ask buy 200 0700.HK at 610 --by my-agent --note "earnings on Thursday"
```

A direction, a number of shares and a code, in any order, in English or Chinese. `at PRICE` is the
price you have in mind; without it that is the last close. The fee is worked out from it, and the score does not use it. `--by` says
whose idea it is, `--note` why. `--json` prints the answer for a program.

```text
Do Nothing says: do nothing.

  You          sell 100 NVDA at 141.44, US$14,144
  Do Nothing   keep the 100 NVDA

NVDA is down 36% in 13 weeks. Of the US stocks that fell more than 30% in 13
weeks, 43% beat cash over the next 13 and 38% beat the S&P 500 (2,307 cases
since 2023).
The first of the two ran from 8% in the worst quarter to 64% in the best.
The trade costs US$2.58 in fees.

Written down as idea 1 in ~/.do-nothing.csv. It counts from the next close.
To see who was right, later: futu-algo score
```

The answer has four parts.

- **Do nothing.** This part is a constant.
- **What the stock did in the last 13 weeks**, with dividends.
- **What stocks that had moved like it did next.** Of all the times a stock rose or fell by this much in
  13 weeks, how often the next 13 beat cash, and how often they beat the index.
- **What the trade costs** at Futu's fees: the fixed plan, with stamp duty and exchange fees in Hong Kong.

The base rate knows the size of the move and the market, and nothing about the company. It is there because
the size of a recent move is so often the reason for a trade, and it says very little:

| US stocks that in 13 weeks | Beat cash over the next 13 | Beat the S&P 500 | Worst to best quarter, against cash |
|:--|--:|--:|--:|
| fell more than 30% | 43% | 38% | 8% to 64% |
| fell 15 to 30% | 50% | 42% | 30% to 71% |
| fell 5 to 15% | 53% | 45% | 31% to 82% |
| moved less than 5% | 55% | 41% | 30% to 81% |
| rose 5 to 15% | 52% | 40% | 27% to 76% |
| rose 15 to 30% | 51% | 43% | 25% to 71% |
| rose more than 30% | 46% | 40% | 23% to 65% |

For Hong Kong stocks the second column runs from 32% to 45%. Which quarter it was mattered far more
than what the stock had done.

## Score

```bash
futu-algo score                    # every idea in the book
futu-algo score --by my-agent      # one name
futu-algo score trades.csv         # the trades in a file
```

An idea counts as done at the first close after it was asked about. It gets no price from before the news that caused it, and
no limit order that was never filled. At the last close it is priced again:

```
score = side × shares × (price now + dividends since − first close) − fee
```

`side` is +1 for a purchase and −1 for a sale. A sale that was followed by a rise has a negative score, whatever
the shares were bought for. Splits and spin-offs are carried through, and dividends are counted after
withholding tax (30% on US stocks). This is the arithmetic of [the review](review.md), and a test holds the
two to the same numbers. It does not matter whether you made the trade.

This is what it makes of an [experiment](https://github.com/LuckyOne7777/LLM-Trading-Lab) in which ChatGPT ran US$100 of small companies for six
months and every trade is public, with three repeated lines taken out:

```text
$ uvx futu-algo score chatgpt.csv

Do Nothing is ahead by US$17.
The same money in the index is ahead of them by US$27.
71 trades since 30 Jun 2025. At the prices of 21 Dec 2026, 31 are ahead of
doing nothing and 33 of the index.

            trades   against nothing   against the index   a dart does as well
  chatgpt       71            −US$17              −US$27             89 in 100
    buys        35           −US$183             −US$280             71 in 100
    sells       36           +US$166             +US$253             36 in 100

  the average trade against the index, after      1w      4w      13w      26w
  chatgpt                                      +1.6%   +1.2%    +0.7%    −0.9%
    buys                                       +2.4%   −0.4%    −9.3%   −12.3%
    sells                                      +0.8%   +2.9%   +10.4%   +10.2%

The index is the same money in the S&P 500 or the Hang Seng from the same
day. A dart is the same days and the same money on random stocks that swung
about as much. If it does as well more than 5 times in 100, luck is enough
to explain the result. That takes ten stocks and four weeks to say.
```

### Three opponents

- **Against nothing** is that score. Cash earns nothing in it, so in a rising market most purchases come out ahead: of random purchases of
  US stocks in 2023, 77% did by the end of the year, and 36% beat the index.
- **Against the index** is the score less what the same money made in the S&P 500 (VOO) or the Hang Seng (2800) from the same day.
  When you sell a third of what you bought, a third of the index is sold with it.
- **A dart** does the same with a random stock for each of yours, one that swung about as much in the half year before, and trades for
  pennies if yours does. Two thousand are thrown. The column says how many in 100 did at least as well as you.

A dart that does as well 40 times in 100 means that luck explains the result easily. Five or fewer is rare for somebody who
picks at random: of 386 traders who did in 2025, 6% got there, and of 67 in Hong Kong 4%. The column needs ten different
stocks and a median age of four weeks, and says *too early* before that. A stock asked about ten times has one dart, so asking often
proves nothing.

Skill takes long to show. For a trader who takes the better of two stocks a given share of the time, this is how often the count falls to
5 or below:

| Takes the better of two | 10 ideas | 30 | 100 | 300 |
|:--|--:|--:|--:|--:|
| 50% of the time, by chance | 4% | 5% | 4% | 5% |
| 60% | 9% | 13% | 16% | 28% |
| 70% | 14% | 15% | 40% | 82% |

`python scripts/nothing_luck.py TABLES_DIR` prints these numbers.

The second table has the average idea against the index after 1, 4, 13 and 26 weeks, before fees. An idea that is right for a week and wrong for a
quarter shows there. When every idea is yours, purchases and sales also get a row each, because they are different skills.

### A file of trades

`score FILE` reads a broker's export, a bot's log or any CSV with date, side, symbol, quantity and price, and counts every trade at its own
price. A stock that has no price any more counts if the file bought and sold it in full. [AI traders against a
dart](ai-traders.md) has public logs scored this way.

### The book

A CSV at `~/.do-nothing.csv`, or wherever `$DO_NOTHING_BOOK` or `--book` says, with one idea a line:

```csv
date,side,symbol,quantity,price,fee,currency,by,note,asked,seal
2026-12-23,sell,NVDA,50,150,2.29,USD,my-agent,earnings,2026-12-23T17:47:29Z,85dc105866d5
```

`asked` is when the idea was written down and `date` the day whose close it counts from. `seal` is made of the line and
the seal before it, so `score` can name a line that was changed or follows one that was taken out. It catches a slip and a tidy
hand. Somebody who sets out to forge a book can make new seals. To prove to others when an idea was had, commit the book to a public
repository as you go.

The site's review reads the same file: drop it in to see the ideas of one year on the charts.

### What the score does not see

- **Trades you should have made and did not.** It judges what was asked, so ask about everything.
- **Risk.** Two books with the same score may have swung very differently on the way.
- **Stocks that have left the market.** The darts land on what is listed today, which flatters them a little. An idea about a stock without
  prices is named and left out.
- **Splits nobody reported.** A stock that moves more than fivefold in a week is named, for you to look up.
- **Half days.** The few sessions that close early count as closing at the usual hour.

## Put it beside your agent

With this [Agent Skill](https://agentskills.io) an agent asks before every order, passes the answer on, and every idea is scored under the name of whoever had it. It never
blocks an order and never places one.

```bash
npx skills add billpwchan/futu_algo                                  # Codex, Cursor and others
/plugin install do-nothing --marketplace billpwchan/futu_algo        # Claude Code
```

In a script or a bot, before the order goes out:

```python
import subprocess
subprocess.run(["uvx", "futu-algo", "ask", "buy", "10", "NVDA", "--by", "my-bot", "--json"])
```

Somebody asks you whether to sell? Send them the answer: [billpwchan.github.io/futu_algo/?sell=NVDA](https://billpwchan.github.io/futu_algo/?sell=NVDA)

## Its record

  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/record-dark.png">
    <img src="images/record.png" alt="37 of 74. US stocks: 6 of 7 rules in 2023, 6 of 10 in 2024, 10 of 10 in 2025, 2 of 10 in 2026. Hong Kong stocks: 0 of 7, 4 of 10, 9 of 10, 0 of 10.">
  </picture>

Each year every US and Hong Kong stock with a price for each week starts out held. Do Nothing keeps it. A rule
looks at weekly closes and acts at the same close; while it is out, the money is in Treasury bills. The six
rules that take profit or stop out sell once and stay out until the end of the year. Each cell has the
share of stocks on which doing nothing ended the year higher, and its average lead in points of the
opening value. Only stocks the rule touched count. The last three rules need a year of earlier prices, so they
start in 2024.

### US stocks

| Rule | 2023 | 2024 | 2025 | 2026 to 21 Dec |
|:--|--:|--:|--:|--:|
| Take profit at +10% | 51%, +4.2 | 51%, +6.0 | 51%, +8.0 | 37%, −5.3 |
| Take profit at +20% | 53%, +4.7 | 47%, +5.2 | 53%, +10.2 | 34%, −8.9 |
| Take profit at +50% | 57%, +6.3 | 43%, +4.9 | 54%, +12.5 | 31%, −16.6 |
| Stop loss at −8% | 63%, +7.9 | 51%, +6.9 | 59%, +13.7 | 43%, −1.7 |
| Stop loss at −20% | 67%, +8.4 | 48%, +5.2 | 62%, +18.6 | 45%, −0.3 |
| Trailing stop, 15% off the high | 64%, +9.5 | 50%, +6.4 | 60%, +14.9 | 42%, −2.4 |
| Sell in May, back in November | 31%, −11.6 | 65%, +8.2 | 68%, +16.4 | 45%, −0.8 |
| Hold above the 10-week average |  | 66%, +8.0 | 61%, +5.6 | 52%, +1.1 |
| Hold above the 40-week average |  | 65%, +3.6 | 69%, +6.5 | 51%, −0.2 |
| Hold what rose in the last 13 weeks |  | 63%, +4.2 | 62%, +5.0 | 48%, −0.3 |
| **Ahead on more than half of the stocks** | 6 of 7 | 6 of 10 | 10 of 10 | 2 of 10 |
| **Ahead on average** | 6 of 7 | 10 of 10 | 10 of 10 | 1 of 10 |

### Hong Kong stocks

| Rule | 2023 | 2024 | 2025 | 2026 to 21 Dec |
|:--|--:|--:|--:|--:|
| Take profit at +10% | 20%, −25.6 | 47%, +5.8 | 60%, +31.7 | 19%, −26.6 |
| Take profit at +20% | 24%, −24.3 | 46%, +3.6 | 55%, +28.5 | 21%, −28.7 |
| Take profit at +50% | 29%, −24.1 | 39%, −4.3 | 46%, +25.7 | 22%, −30.6 |
| Stop loss at −8% | 26%, −14.9 | 47%, +4.8 | 65%, +24.8 | 22%, −18.1 |
| Stop loss at −20% | 27%, −11.6 | 49%, +6.1 | 54%, +10.3 | 23%, −14.7 |
| Trailing stop, 15% off the high | 23%, −18.3 | 49%, +4.7 | 57%, +23.8 | 22%, −21.5 |
| Sell in May, back in November | 17%, −16.1 | 55%, +5.5 | 76%, +34.8 | 19%, −16.3 |
| Hold above the 10-week average |  | 54%, +0.6 | 62%, +10.1 | 33%, −12.1 |
| Hold above the 40-week average |  | 60%, +1.5 | 73%, +10.9 | 31%, −16.0 |
| Hold what rose in the last 13 weeks |  | 60%, +2.9 | 62%, +8.2 | 34%, −11.7 |
| **Ahead on more than half of the stocks** | 0 of 7 | 4 of 10 | 9 of 10 | 0 of 10 |
| **Ahead on average** | 0 of 7 | 9 of 10 | 10 of 10 | 0 of 10 |

In all, doing nothing was ahead on average in 46 of 74 and on more than half of the stocks in 37 of 74.

`python scripts/nothing_record.py TABLES_DIR` prints these tables from the
[price files](https://github.com/billpwchan/futu_algo/releases/tag/data).

## Where the numbers are kind to it

- **Stocks that went bust are missing.** The price files hold what is listed today, so companies that were delisted along
  the way are not counted. That flatters holding, most of all after a big fall.
- **So are stocks that stopped trading for a while**, and stocks that rose threefold or lost two thirds in one
  week, where the tables cannot tell a split Yahoo missed from the real thing. Putting back the 149 that fell (`--falls`) turns
  46 of 74 into 45, and 37 stays 37.
- **Selling once is a hard rule to win with.** A trader who takes profit usually buys something else. Here the money
  waits in Treasury bills until December, which costs a lot in a year that rises.
- **Half is a close call.** In eight of the 74 the share of stocks is within 1.5 points of 50%: five count as wins, three
  as losses.
- **Four years are few**, and the S&P 500 rose in every one of them. The quarters in the base rates do
  not overlap, and there are fifteen of them.

And where they are kind to the rules:

- **No fees and no spread**, and every rule trades at the very close that triggered it.
- **No tax** on what was sold.

Funds are counted apart in the base rates and left out of the record, and so are stocks under US$5 or HK$1 at the
start of a year. Cash is the Treasury bill fund BIL. The indexes are VOO and 2800, with dividends. Prices come from
Yahoo and Tencent, as described under [Prices](review.md#prices).

## Prior art

Morningstar asks the same question of US funds: what would the portfolio have made if the manager had
stopped trading? It calls the answer the
[do-nothing portfolio](https://www.morningstar.com/stocks/more-lessons-do-nothing-portfolio). This project asks it of
you and of your software, one trade at a time.
