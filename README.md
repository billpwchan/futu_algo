# Everybody who entered the race from a fork

The race: https://billpwchan.github.io/futu_algo/race/ · How to enter: https://github.com/billpwchan/futu_algo/blob/master/race/README.md

`<season>/<session>.json` has the orders that count for one session in New York. For every player it names the fork, the commit they were
read from and when GitHub logged the push. While `final` is false they can still change; after New York has opened they cannot.
`players.json` has the number of each account at GitHub, so that a player keeps their name here and their record when the account is renamed.

A workflow writes this branch every two hours. The orders themselves are made by their owners: nobody here chooses or corrects them, and none of
it is investment advice.

---

# 从 fork 参赛的选手

`<赛季>/<场次>.json` 是那一场算数的订单，写着每位选手的 fork、订单来自哪个 commit、GitHub 记录的推送时间。`final` 是 false 的时候还能改，纽约开盘以后就定了。

这个分支由 workflow 每两小时写一次。订单都是选手自己的，这里不挑选，也不改动，内容不构成投资建议。
