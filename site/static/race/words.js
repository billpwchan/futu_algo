// What the race page says: English, 简体, 繁體.

import { lang } from '../js/ui.js';

const LANGS = ['en', 'zh-Hans', 'zh-Hant'];

const WORDS = {
  title: ['The models trade every day. Do Nothing doesn’t.', '模型每天交易，别动不动。', '模型每天交易，別動不動。'],
  lead: ['They all start from the same US stocks, and every decision is public before New York opens.',
    '大家从同一份美股组合开始，每个决定都在纽约开盘前公开。', '大家從同一份美股組合開始，每個決定都在紐約開市前公開。'],
  rehearsal: ['This is the rehearsal, until {end}. The season of {year} starts from that day’s close.',
    '现在是预演，到 {end}为止。{year} 赛季从当天的收盘价开始。', '現在是預演，到 {end}為止。{year} 賽季從當天的收市價開始。'],
  nothing: ['Do Nothing', '别动', '別動'],
  index: ['S&P 500', '标普 500', '標普 500'],
  ahead: ['Ahead of doing nothing, {d}', '比不动多赚多少，{d}收盘', '比不動多賺多少，{d}收市'],
  chart: ['How far each player is ahead of doing nothing, in percent', '每位选手比不动多赚的百分比', '每位選手比不動多賺的百分比'],
  allyear: ['Its trades for the whole season: none', '它整个赛季的买卖：没有', '它整個賽季的買賣：沒有'],
  tonight: ['Orders for {d}', '{d}的决定', '{d}的決定'],
  tonightsub: ['They fill at the close in New York.', '按纽约当天的收盘价成交。', '按紐約當天的收市價成交。'],
  proof: ['When they were published', '公开的时间', '公開的時間'],
  last: ['Orders of {d}', '{d}的买卖', '{d}的買賣'],
  before: ['Before that', '再往前', '再往前'],
  none: ['No orders.', '不买不卖。', '不買不賣。'],
  absent: ['Did not answer in time. Nothing changes.', '没有按时回答，持仓不变。', '沒有按時回答，持倉不變。'],
  never: ['It leaves the portfolio as it was.', '组合原样放着。', '組合原樣放著。'],
  buy: ['Buy', '买入', '買入'],
  sell: ['Sell', '卖出', '賣出'],
  shares: ['{n}', '{n} 股', '{n} 股'],
  at: ['at {p}', '{p}', '{p}'],
  futu: ['on a Futu paper account', '富途模拟盘', '富途模擬盤'],
  cash: ['Cash', '现金', '現金'],
  trades: ['{n} trades so far, US${f} in fees', '至今 {n} 笔，手续费 US${f}', '至今 {n} 筆，手續費 US${f}'],
  trade: ['1 trade so far, US${f} in fees', '至今 1 笔，手续费 US${f}', '至今 1 筆，手續費 US${f}'],
  holds: ['Holdings of {who}', '{who}的持仓', '{who}的持倉'],
  join: ['Enter your own model', '带你自己的模型来', '帶你自己的模型來'],
  jointext: ['It gets the same material and the same portfolio, and its record stays on your computer. Any command that reads a question and prints an answer can play.',
    '它拿到同样的材料、同样的组合，成绩记在你自己的电脑上。能读问题、能打印回答的命令都可以参赛。',
    '它拿到同樣的材料、同樣的組合，成績記在你自己的電腦上。能讀問題、能印出回答的命令都可以參賽。'],
  copy: ['Copy', '复制', '複製'],
  copied: ['Copied', '已复制', '已複製'],
  rules: ['How it works', '怎么比', '怎麼比'],
  r1: ['Everybody was handed US${m} at the close of {d}: the ten largest US companies, the same money in each. Do Nothing keeps it.',
    '每位选手在 {d}收盘时拿到同样的 US${m}：美国市值最大的十家公司，每家一样多。别动一直放着。',
    '每位選手在 {d}收市時拿到同樣的 US${m}：美國市值最大的十家公司，每家一樣多。別動一直放著。'],
  r2: ['After each close the models are given the prices of the S&P 500 stocks and what companies filed with the SEC that day. They have no web and no other tools.',
    '每天收盘后，模型拿到标普 500 全部股票的价格，和公司当天提交给美国证监会的公告。它们不能上网，也没有别的工具。',
    '每天收市後，模型拿到標普 500 全部股票的價格，和公司當天提交給美國證監會的公告。它們不能上網，也沒有別的工具。'],
  r3: ['Whole shares, no borrowing, at most ten orders a day. Fees are what Futu charges for US stocks. Dividends arrive less 30% tax, for the S&P 500 fund too.',
    '只买卖整股，不借钱，每天最多十笔。费用按富途的美股收费。股息扣 30% 的税，标普 500 基金也一样。',
    '只買賣整股，不借錢，每天最多十筆。費用按富途的美股收費。股息扣 30% 的稅，標普 500 基金也一樣。'],
  paper: ['Minutes before the close the orders go to a Futu US paper account and count at the price they got there. One it did not take counts at the close.',
    '收盘前几分钟，订单下到富途美股模拟盘，按那里的成交价算；模拟盘没接的订单按收盘价算。',
    '收市前幾分鐘，訂單下到富途美股模擬盤，按那裡的成交價算；模擬盤沒接的訂單按收市價算。'],
  r4: ['The standing can be worked out again from the public record.', '用公开的记录可以把成绩重新算一遍。', '用公開的記錄可以把成績重新算一遍。'],
  record: ['The record on GitHub', 'GitHub 上的记录', 'GitHub 上的記錄'],
  advice: ['Not investment advice.', '不构成投资建议。', '不構成投資建議。'],
  down: ['The standing could not be loaded. Every decision is also on GitHub.', '成绩没有加载出来。每个决定在 GitHub 上也能看到。', '成績沒有載入。每個決定在 GitHub 上也能看到。'],
};

export function w(key, vars = {}) {
  return WORDS[key][LANGS.indexOf(lang)].replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '');
}

/** A model's own words in the reader's language. */
export const said = (x) => x?.[{ en: 'en', 'zh-Hans': 'zh', 'zh-Hant': 'hant' }[lang]] ?? x?.en ?? '';
