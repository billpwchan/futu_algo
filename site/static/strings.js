// The site's own words. Chart labels and formatting come from the console's ui.js, so a
// statement reads the same here, in the console, in the terminal and on the share image.

import { lang } from './js/ui.js';

const LANGS = ['en', 'zh-Hans', 'zh-Hant'];

const STRINGS = {
  'nav.mark': ['Do Nothing', '别动', '別動'],
  'nav.review': ['Trades', '我的交易', '我的交易'],
  'nav.race': ['Race', '公开赛', '公開賽'],
  'nav.board': ['Board', '策略榜', '策略榜'],
  'nav.code': ['GitHub', 'GitHub', 'GitHub'],
  'theme.ink': ['Dark', '深色', '深色'],
  'theme.paper': ['Light', '浅色', '淺色'],

  'b.hero': [
    'strategies still beat just holding after Hong Kong costs.',
    '个策略扣完港股的成本，还跑赢拿着不动。',
    '個策略扣完港股的成本，還跑贏拿著不動。',
  ],
  'b.universe': ['Hang Seng Index members, as they were at the time', '恒指成分股，按当时的名单', '恒指成份股，按當時的名單'],
  'b.ticket': ['HK${n} per stock', '每只本金 {n}港元', '每隻本金 {n}港元'],
  'b.plan': ['Futu fixed plan', '富途固定套餐', '富途固定套餐'],
  'b.slip': ['slippage {n} tick each side', '滑点每边 {n} 个价位', '滑點每邊 {n} 個價位'],
  'b.per_year': ['figures a year', '数字都是年化', '數字都是年化'],
  'b.hold_line': [
    'Just holding the same stocks for the same days: {hold} a year. The Tracker Fund 2800: {market} a year.',
    '同样的股票、同样的时段拿着不动：年化 {hold}。同期盈富基金 2800：年化 {market}。',
    '同樣的股票、同樣的時段拿著不動：年化 {hold}。同期盈富基金 2800：年化 {market}。',
  ],
  'b.col.strategy': ['Strategy', '策略', '策略'],
  'b.col.gross': ['Before costs', '不扣成本', '不扣成本'],
  'b.col.cost': ['Costs', '成本', '成本'],
  'b.col.net': ['After costs', '扣完成本', '扣完成本'],
  'b.col.trips': ['Trips a year', '每年来回', '每年來回'],
  'b.by': ['by {a}', '{a}', '{a}'],
  'b.hold_mark': ['just holding {x}', '拿着不动 {x}', '拿著不動 {x}'],
  'b.scope': [
    '{trips} round trips a year per stock. Per trip: {edge} before costs, {cost} in costs.',
    '每只每年 {trips} 个来回。平均每个来回：不扣成本 {edge}，成本 {cost}。',
    '每隻每年 {trips} 個來回。平均每個來回：不扣成本 {edge}，成本 {cost}。',
  ],
  'b.beat': [
    'Ahead of just holding after costs on {beat} of {n} stocks.',
    '扣完成本跑赢拿着不动的：{n} 只里有 {beat} 只。',
    '扣完成本跑贏拿著不動的：{n} 隻裡有 {beat} 隻。',
  ],
  'b.years': ['Ahead of just holding in {a} of {b} years', '{b} 年里有 {a} 年跑赢拿着不动', '{b} 年裡有 {a} 年跑贏拿著不動'],
  'b.years_key': ['Strategy, after costs', '策略，扣完成本', '策略，扣完成本'],
  'b.years_hold': ['Just holding', '拿着不动', '拿著不動'],
  'b.rerun': ['Run it yourself', '自己跑一遍', '自己跑一遍'],
  'b.builtin': ['Built-in strategy {name}', '内置策略 {name}', '內置策略 {name}'],
  'b.copy': ['Copy', '复制', '複製'],
  'b.copied': ['Copied', '已复制', '已複製'],
  'b.lookahead': ['It reads future bars; the result is void.', '用到了未来数据，结果作废。', '用到了未來數據，結果作廢。'],

  'b.join.title': ['Put a strategy on the board', '把你的策略放上来', '把你的策略放上來'],
  'b.join.text': [
    'Add one YAML file under board/strategies and open a pull request. CI verifies it on the same data and terms and writes its statement into the check; once merged, the board updates itself.',
    '在 board/strategies 加一个 YAML 文件，开一个 PR。CI 会用同一份数据、同样的条件验证它，把结单写进检查结果；合并后榜单自动更新。',
    '在 board/strategies 加一個 YAML 檔案，開一個 PR。CI 會用同一份數據、同樣的條件驗證它，把結單寫進檢查結果；合併後榜單自動更新。',
  ],
  'b.join.go': ['Start the file on GitHub', '在 GitHub 上新建这个文件', '在 GitHub 上新建這個檔案'],
  'b.use.title': ['Verify your own, on any HK stock', '在任何港股上验证你自己的', '在任何港股上驗證你自己的'],
  'b.use.text': [
    'No broker account. One command prints the same statement for any formula and any stocks; --universe hsi runs it on the index as above.',
    '不需要券商账户。一条命令就能给任何公式、任何股票打出同样的结单；加 --universe hsi 就是上面这种按当时名单的恒指验证。',
    '不需要券商帳戶。一條命令就能給任何公式、任何股票打出同樣的結單；加 --universe hsi 就是上面這種按當時名單的恒指驗證。',
  ],
  'b.use.skill': [
    'For Claude Code, Codex or Cursor, the skill makes the agent run this before it tells you a strategy works:',
    '在 Claude Code、Codex 或 Cursor 里装上这个 Skill，AI 说一个策略能赚钱之前会先跑一遍：',
    '在 Claude Code、Codex 或 Cursor 裡裝上這個 Skill，AI 說一個策略能賺錢之前會先跑一遍：',
  ],
  'b.foot.rule': [
    'Each stock can be bought from the day it joined the index and is sold the day before it left. Signals at the close fill at the next open, in whole board lots.',
    '每只股票从进入指数那天起才能买，被剔除前一天全部卖出。收盘出信号，次日开盘按整手成交。',
    '每隻股票從進入指數那天起才能買，被剔除前一天全部賣出。收盤出信號，翌日開盤按整手成交。',
  ],
  'b.foot.data': [
    'Daily bars: East Money, else Yahoo, else Tencent, for each stock, with dividends, splits and in-specie distributions. Membership: Hang Seng Indexes review announcements. Updated {d}.',
    '日线：每只股票依次取东方财富、Yahoo、腾讯，用第一家有的，含分红、拆股和实物分派。指数名单：恒生指数公司历次检讨公告。更新于 {d}。',
    '日線：每隻股票依次取東方財富、Yahoo、騰訊，用第一家有的，含分紅、拆股和實物分派。指數名單：恒生指數公司歷次檢討公告。更新於 {d}。',
  ],
  'b.foot.missing': [
    'Left out for lack of public daily bars: {codes}.',
    '公开数据里没有日线、没有算进去的：{codes}。',
    '公開數據裡沒有日線、沒有算進去的：{codes}。',
  ],
  'b.loading': ['Loading the board…', '正在读取榜单…', '正在讀取榜單…'],
  'b.load_error': ['The board could not be loaded. Try again later.', '榜单没有读取成功，请稍后再试。', '榜單沒有讀取成功，請稍後再試。'],
};

export function t(key, vars) {
  const row = STRINGS[key];
  let text = row ? row[LANGS.indexOf(lang)] : key;
  if (vars) for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, v);
  // One trade, one holding.
  return lang === 'en' ? text.replace(/(^|\s)1 (trade|holding)s\b/, (_, before, what) => `${before}1 ${what}`) : text;
}

export function add(more) {
  Object.assign(STRINGS, more);
}
