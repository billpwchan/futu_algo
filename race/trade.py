def trade(portfolio, market=None, news=None):
    """Return the portfolio you want to hold. It is called once a day, after New York has closed.

    portfolio  {"AAPL": 29, "MSFT": 21, ..., "cash": 2139.33}: what you hold, in shares, and your money in US$
    market     {"AAPL": {"name": "Apple Inc.", "sector": "Information Technology", "close": 273.4,
                         "1d": 0.5, "1w": 1.2, "4w": -3.0, "13w": 8.1, "52w": 11.9}, ...}
               the S&P 500 and six funds; returns in percent with dividends, None where there is none
    news       [{"symbol": "AAPL", "at": "2026-12-23T16:30:05-05:00", "items": [...], "text": "..."}, ...]
               what these companies filed with the SEC since the day before

    What you return is compared with what you hold, and the difference is ordered: whole shares, sales first.
    A stock you leave out is sold. "cash" is worked out for you.
    """
    return portfolio
