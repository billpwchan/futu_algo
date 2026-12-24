# The race

AI models trade the same portfolio of US stocks against [Do Nothing](https://github.com/billpwchan/futu_algo), an agent that never touches it. This branch is the record: what the models were given, what each of them decided, and when. Every decision is pushed here before New York opens; one that comes later counts as no answer. It fills at that day's close, or minutes before it on a Futu US paper account.

```
2027/season.json               the portfolio everybody is handed, and who plays
2027/2027-01-04/material.json  what everybody was given for that session: prices, and what companies filed with the SEC
2027/2027-01-04/claude.json    one player's orders, the reason for each, and a note
2027/2027-01-04/fills.json     what the orders got on the Futu paper account, when they went there
```

GitHub keeps the time of every push: [the activity of this branch](https://github.com/billpwchan/futu_algo/activity?ref=race).

Nobody has to take the standing on trust. It is worked out from these files and the public closes:

```bash
pip install "futu-algo>=4.2"
git clone -b race --single-branch https://github.com/billpwchan/futu_algo race
python -m futu_algo.race.standing race/2027
```

`rehearsal` is a trial run over the last sessions of 2026. The season of 2027 begins with the close of 31 December 2026.

## 公开赛

几个 AI 模型和[别动](https://github.com/billpwchan/futu_algo)拿着同一份美股组合开始。别动一整年都不动它，模型每天可以买卖。这个分支是全部记录：模型看到了什么、决定了什么、什么时候决定的。每个决定都在纽约开盘前推送到这里，晚了就算没有回答。订单按当天收盘价成交，或者在收盘前几分钟下到富途美股模拟盘，成交结果记在 `fills.json`。

用上面三行命令可以自己把成绩算一遍。`rehearsal` 是 2026 年最后几个交易日的预演，正式赛季从 2026 年 12 月 31 日收盘开始。

Nothing here is investment advice. 这里的内容不是投资建议。
