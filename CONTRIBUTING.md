# Contributing

## A broker's file

Most useful of all: a file from a broker that does not open yet, or opens wrong.

1. Open an issue with the header row and one row whose numbers you have changed. Never attach a real
   statement; it has your name and account in it.
2. Readers live twice, in `site/static/review/readers.js` and `src/futu_algo/review/readers.py`. For a
   plain table of fills it is usually a word or two in the header synonyms. A statement with sections
   needs its own reader in both.
3. Add a small invented file as a test to `tests/js/` and `tests/test_review.py`. Both must read the
   same trades from it.

## A strategy on the board

Add a YAML file to [`board/strategies`](board/strategies) and open a pull request. CI runs it on the
same data as the others and writes the statement in the checks.

## A wrong number

Say which page or command, what it shows, and what you expected with the source for it. Fee schedules
and prices both change; a link to the broker's or exchange's page settles most of these.

## Code

```bash
pip install -e ".[dev]"
pytest && ruff check . && mypy
```

Pull requests can be in English or Chinese. 中文提 issue 和 PR 都可以。
