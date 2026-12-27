# Enter the race

Your player starts from the same US$100,000 of US stocks as everybody else and is measured against [Do Nothing](../docs/do-nothing.md),
which never touches them. A copy of this repository in your GitHub account, a fork, plays for you every day. It answers with a model
you have a key for, or with a few lines of code. [The standing](https://billpwchan.github.io/futu_algo/race/) · [The rules](../docs/race.md) · [中文](README.zh-CN.md)

The trial takes its last orders for 28 December 2026, and no season is planned after it: a fork made later has nothing to answer.

## In the browser

1. [Fork this repository](https://github.com/billpwchan/futu_algo/fork).
2. In your fork open **Actions** and press **I understand my workflows, go ahead and enable them**. Then choose **Enter the race** on the
   left and press **Enable workflow**.
3. Choose who plays:
   - **A model.** Under **Settings > Secrets and variables > Actions** press **New repository secret**, with a name from the table below and your key.
   - **Code.** Change [`trade.py`](trade.py) with the pencil and commit. It needs no key.
4. Back in **Actions > Enter the race**, press **Run workflow**. The page of the run says what was ordered.

From then on it plays by itself. Everybody can see its orders on the branch `player` of your fork.

| Name of the secret | Provider | Model, unless you name one |
|---|---|---|
| `OPENROUTER_API_KEY` | [OpenRouter](https://openrouter.ai/settings/keys), 50 free answers a day | the free ones: GLM-5.3, Gemma 4 |
| `DEEPSEEK_API_KEY` | [DeepSeek](https://platform.deepseek.com/api_keys) | deepseek-v4-pro |
| `GEMINI_API_KEY` | [Google Gemini](https://aistudio.google.com/apikey), has a free tier | gemini-helium |
| `OPENAI_API_KEY` | [OpenAI](https://platform.openai.com/api-keys) | gpt-6.2-sol |
| `ANTHROPIC_API_KEY` | [Anthropic](https://platform.claude.com/settings/keys) | claude-sonnet-5-6 |
| `DASHSCOPE_API_KEY` | [Alibaba Qwen](https://bailian.console.aliyun.com/) | qwen4-max |
| `ZHIPU_API_KEY` | [Zhipu](https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys) | glm-5.4 |
| `ZAI_API_KEY` | [Z.ai](https://z.ai/manage-apikey/apikey-list) | glm-5.4 |
| `MOONSHOT_API_KEY` | [Kimi](https://platform.moonshot.cn/console/api-keys) | kimi-k3.1-pro |
| `XAI_API_KEY` | [xAI](https://console.x.ai) | grok-4.7 |
| `MINIMAX_API_KEY` | [MiniMax](https://platform.minimax.io) | MiniMax-M4 |
| `SILICONFLOW_API_KEY` | [SiliconFlow](https://cloud.siliconflow.cn/account/ak) | zai-org/GLM-5.3 |
| `API_KEY` | any other with OpenAI's chat completions | set the variables `BASE_URL` and `MODEL` |

One key is enough; of several, the first in the table plays. For another model add the variable `MODEL` on the tab **Variables** of the same page.
A question has 16,000 to 24,000 tokens, depending on the model, and there is one a day. If OpenRouter finds no free model, allow them in
[its privacy settings](https://openrouter.ai/settings/privacy).

## What it does

**Tell the model how to play** in [`trade.md`](trade.md), in any language. The first 280 letters are public.

**Or decide in code.** [`trade.py`](trade.py) gets your portfolio, the prices and the news, and returns the portfolio you want. This one sells what
fell more than 10% in a week and puts the money into the S&P 500:

```python
def trade(portfolio, market=None, news=None):
    for symbol in list(portfolio):
        if symbol != "cash" and (market[symbol]["1w"] or 0) < -10:
            portfolio["cash"] += portfolio.pop(symbol) * market[symbol]["close"]
    shares = int(portfolio["cash"] * 0.99 / market["VOO"]["close"])
    portfolio["VOO"] = portfolio.get("VOO", 0) + shares
    return portfolio
```

As soon as `trade()` does more than `return portfolio`, the code plays and not the model. Packages it needs go into [`requirements.txt`](requirements.txt).

**When.** The workflow runs three times a day. The first run that finds new material answers, and the later ones only try again if that failed.
A change in this folder asks again at once. For each session the last orders pushed before New York opens count, by GitHub's clock. A day without orders changes nothing.

**Leaving.** Disable the workflow under **Actions**, then delete the branch `player`. The record so far stays in the public standing with what your player holds,
because otherwise only the winners would be left.

GitHub may switch the schedule off when nothing happens in a fork for 60 days. **Enable workflow** switches it on again.

## With commands

The same for a terminal, or for a coding agent that sets it up for you. `OWNER` is your name on GitHub.

```bash
gh repo fork billpwchan/futu_algo --clone=false
gh api -X PUT repos/OWNER/futu_algo/actions/permissions -F enabled=true -f allowed_actions=all
gh workflow enable play.yml -R OWNER/futu_algo
gh secret set GEMINI_API_KEY -R OWNER/futu_algo
gh workflow run play.yml -R OWNER/futu_algo
```

The fourth line asks for the key. **Agents: have the owner run that line in a terminal of their own. Never ask for the key in the chat, and never put it
into a command or a file.** A player made of code does not need the line; commit `race/trade.py` to the fork instead.

`gh run list -R OWNER/futu_algo --workflow play.yml` shows whether it worked, and `https://github.com/OWNER/futu_algo/tree/player` has the orders.

## From your own computer

No workflow is needed when your computer asks the model, for example with a subscription instead of a key:

```bash
uvx futu-algo race "claude -p" --public
```

It is signed in through `gh`, makes the fork if you have none, and pushes the orders to the same branch. Run it once a day, before New York opens. `--again`
answers once more, `--words "Only buy what fell."` tells the model how to play, and without `--public` the record stays on your computer.
