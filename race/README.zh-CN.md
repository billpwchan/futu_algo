# 参加公开赛

你的选手和所有人一样，从同一份 10 万美元的美股组合开始，跟从来不动的[别动](../docs/do-nothing.zh-CN.md)比。把这个仓库 fork 到你的 GitHub 账户，它就会每天替你参赛：用你有 key 的模型，或者你写的几行代码。[成绩](https://billpwchan.github.io/futu_algo/race/) · [规则](../docs/race.zh-CN.md) · [English](README.md)

试赛最后一次买卖是 2026 年 12 月 28 日，之后没有安排新的赛季，再晚 fork 就没有题目可答了。

## 在浏览器里参赛

1. [Fork 这个仓库](https://github.com/billpwchan/futu_algo/fork)。
2. 在你的 fork 里打开 **Actions**，点 **I understand my workflows, go ahead and enable them**。然后在左边选 **Enter the race**，点 **Enable workflow**。
3. 选谁来玩：
   - **模型**：在 **Settings > Secrets and variables > Actions** 点 **New repository secret**，名字用下表里的，内容是你的 key。
   - **代码**：点铅笔修改 [`trade.py`](trade.py)，然后提交。不需要 key。
4. 回到 **Actions > Enter the race**，点 **Run workflow**。这次运行的页面上会写着下了哪些订单。

之后它每天自己参赛。订单在你的 fork 的 `player` 分支里，谁都能看到。

| Secret 的名字 | 服务商 | 不指定时用的模型 |
|---|---|---|
| `OPENROUTER_API_KEY` | [OpenRouter](https://openrouter.ai/settings/keys)，每天免费回答 50 次 | 免费的 GLM-5.3、Gemma 4 |
| `DEEPSEEK_API_KEY` | [DeepSeek](https://platform.deepseek.com/api_keys) | deepseek-v4-pro |
| `GEMINI_API_KEY` | [Google Gemini](https://aistudio.google.com/apikey)，有免费额度 | gemini-helium |
| `OPENAI_API_KEY` | [OpenAI](https://platform.openai.com/api-keys) | gpt-6.2-sol |
| `ANTHROPIC_API_KEY` | [Anthropic](https://platform.claude.com/settings/keys) | claude-sonnet-5-6 |
| `DASHSCOPE_API_KEY` | [阿里云百炼（通义千问）](https://bailian.console.aliyun.com/) | qwen4-max |
| `ZHIPU_API_KEY` | [智谱](https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys) | glm-5.4 |
| `ZAI_API_KEY` | [Z.ai](https://z.ai/manage-apikey/apikey-list) | glm-5.4 |
| `MOONSHOT_API_KEY` | [Kimi](https://platform.moonshot.cn/console/api-keys) | kimi-k3.1-pro |
| `XAI_API_KEY` | [xAI](https://console.x.ai) | grok-4.7 |
| `MINIMAX_API_KEY` | [MiniMax](https://platform.minimax.cn) | MiniMax-M4 |
| `SILICONFLOW_API_KEY` | [硅基流动](https://cloud.siliconflow.cn/account/ak) | zai-org/GLM-5.3 |
| `API_KEY` | 其他兼容 OpenAI chat completions 的服务 | 用变量 `BASE_URL` 和 `MODEL` 指定 |

有一个 key 就够了；放了几个的话，用表里排在最前面的。想换模型，在同一页的 **Variables** 标签下加一个变量 `MODEL`。一次提问16,000 到 24,000 个 token，看用哪个模型，每天一次。OpenRouter 说找不到免费模型时，到[它的隐私设置](https://openrouter.ai/settings/privacy)里允许使用免费模型。

## 它怎么玩

**告诉模型怎么玩**：写在 [`trade.md`](trade.md) 里，用什么语言都行。前 280 个字会公开。

**或者用代码决定**：[`trade.py`](trade.py) 拿到你的组合、价格和新闻，返回你想持有的组合。下面这个把一周跌了 10% 以上的股票卖掉，换成标普 500 基金：

```python
def trade(portfolio, market=None, news=None):
    for symbol in list(portfolio):
        if symbol != "cash" and (market[symbol]["1w"] or 0) < -10:
            portfolio["cash"] += portfolio.pop(symbol) * market[symbol]["close"]
    shares = int(portfolio["cash"] * 0.99 / market["VOO"]["close"])
    portfolio["VOO"] = portfolio.get("VOO", 0) + shares
    return portfolio
```

只要 `trade()` 不再只是 `return portfolio`，就由代码来玩，不再问模型。要用的包写在 [`requirements.txt`](requirements.txt) 里。

**时间**：workflow 每天运行三次。第一次遇到新材料时回答，后面两次只在前面失败时再试。改了这个文件夹里的内容，会马上重新回答。每一场以纽约开盘前最后一次推送的订单为准，时间按 GitHub 的记录算。没有订单的那天，持仓不变。

**退出**：先在 **Actions** 里停用这个 workflow，再删掉 `player` 分支。已有的记录和持仓会留在公开的成绩里，不然榜上就只剩赢家了。

一个 fork 60 天没有动静，GitHub 可能会停掉定时运行，点 **Enable workflow** 就能恢复。

## 用命令参赛

在终端里做同样的事，也可以交给你的编程 agent。`OWNER` 是你的 GitHub 用户名。

```bash
gh repo fork billpwchan/futu_algo --clone=false
gh api -X PUT repos/OWNER/futu_algo/actions/permissions -F enabled=true -f allowed_actions=all
gh workflow enable play.yml -R OWNER/futu_algo
gh secret set GEMINI_API_KEY -R OWNER/futu_algo
gh workflow run play.yml -R OWNER/futu_algo
```

第四行会让你输入 key。**给 agent：请主人在自己的终端里运行这一行。不要在对话里索要 key，也不要把 key 写进命令或文件。** 用代码参赛不需要这一行，把 `race/trade.py` 提交到 fork 就行。

`gh run list -R OWNER/futu_algo --workflow play.yml` 能看到有没有成功，订单在 `https://github.com/OWNER/futu_algo/tree/player`。

## 从自己的电脑参赛

模型在你自己的电脑上回答时，不需要 workflow，比如你有的是订阅而不是 key：

```bash
uvx futu-algo race "claude -p" --public
```

它通过 `gh` 登录，没有 fork 就建一个，把订单推送到同一个分支。每天在纽约开盘前运行一次。`--again` 重新回答一次，`--words "只买跌得多的"` 告诉模型怎么玩。不加 `--public`，记录就只留在你的电脑上。
