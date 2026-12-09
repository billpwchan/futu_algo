// Strings, formatting and a small element builder. The statement's own words (labels,
// judgments, evidence) come from the server, so the page, the terminal and the share image
// say the same thing; only the page's controls are worded here.

const STRINGS = {
  'nav.verify': ['Verify', '验证', '驗證'],
  'nav.run': ['Run', '运行', '運行'],
  'theme.ink': ['Dark', '深色', '深色'],
  'theme.paper': ['Light', '浅色', '淺色'],

  'v.strategy': ['Strategy', '策略', '策略'],
  'v.formula': ['Formula', '公式', '公式'],
  'v.formula_hint': ['TDX or Futu formula: BUY and SELL lines', '通达信或富途公式：写出 BUY 和 SELL', '通達信或富途公式：寫出 BUY 和 SELL'],
  'v.stocks': ['Stocks', '股票', '股票'],
  'v.stocks_hint': ['Codes, e.g. 700 939 2800', '代码，比如 700 939 2800', '代碼，例如 700 939 2800'],
  'v.not_found': ['not found', '找不到', '找不到'],
  'v.hk_only': ['Hong Kong stocks only, for now', '暂时只支持港股', '暫時只支援港股'],
  'v.ticket': ['Money in', '本金', '本金'],
  'v.hkd': ['HKD', '港元', '港元'],
  'v.period': ['Period', '期间', '期間'],
  'v.from': ['From', '从', '從'],
  'v.to': ['To', '到', '到'],
  'v.years': ['{n} years', '{n} 年', '{n} 年'],
  'v.fees': ['Fees', '收费', '收費'],
  'plan.futu': ['Futu fixed plan', '富途固定套餐', '富途固定套餐'],
  'plan.statutory': ['Statutory costs only', '只算法定收费', '只算法定收費'],
  'plan.custom': ['My broker', '我的券商', '我的券商'],
  'v.commission': ['Commission', '佣金', '佣金'],
  'v.min': ['Minimum', '最低', '最低'],
  'v.platform': ['Platform fee', '平台费', '平台費'],
  'v.per_order': ['HKD / order', '港元 / 笔', '港元 / 筆'],
  'v.slip': ['Slippage', '滑点', '滑點'],
  'v.ticks': ['{n} ticks each side', '每边 {n} 个价位', '每邊 {n} 個價位'],
  'v.go': ['Verify', '验证', '驗證'],
  'v.going': ['Verifying…', '验证中…', '驗證中…'],
  'v.card': ['Save share image', '保存分享图', '保存分享圖'],
  'v.card_dark': ['Dark share image', '深色分享图', '深色分享圖'],
  'v.copy': ['Copy command', '复制命令', '複製命令'],
  'v.copied': ['Copied', '已复制', '已複製'],
  'v.to_run': ['Run it on paper', '放到模拟盘运行', '放到模擬盤運行'],
  'v.curves': ['The account, week by week', '账户每周的变化', '賬戶每週的變化'],
  'v.years_t': ['Year by year', '逐年', '逐年'],
  'v.partial': ['part year', '不满一年', '不滿一年'],
  'v.partial_key': ['paler: part of a year', '浅色：不满一年', '淺色：不滿一年'],
  'v.details': ['Fees, lot and checks', '收费、每手和检查', '收費、每手和檢查'],
  'v.hide': ['Hide', '收起', '收起'],
  'v.tickets': ['With other money in', '换个本金', '換個本金'],
  'v.tk_none': ['cannot buy a lot', '买不起', '買不起'],
  'v.tk_short': ['* some signals could not buy a board lot', '* 有信号买不起一手', '* 有信號買不起一手'],
  'v.median': ['Median', '中位数', '中位數'],
  'v.first': ['Verifying the example: a 5/20-day moving-average cross on Tencent.', '先验证一个例子：腾讯上的 5 日 / 20 日均线交叉。', '先驗證一個例子：騰訊上的 5 日 / 20 日均線交叉。'],
  'v.slow': ['First use of a stock downloads years of daily prices; a few seconds more.', '第一次用到的股票要先下载多年日线，再等几秒。', '第一次用到的股票要先下載多年日線，再等幾秒。'],
  'v.need_stock': ['Add at least one stock.', '至少填一只股票。', '至少填一隻股票。'],
  'v.need_rule': ['Write a formula or pick a strategy.', '写一个公式，或选一个内置策略。', '寫一個公式，或選一個內置策略。'],
  'v.name': ['Name it for the share image', '给公式起个名字，分享图上用', '給公式起個名字，分享圖上用'],

  'r.running': ['Running', '运行中', '運行中'],
  'r.halted': ['New entries paused', '已暂停开仓', '已暫停開倉'],
  'r.stopped': ['Not running', '未运行', '未運行'],
  'r.env.SIMULATE': ['Futu paper account', '富途模拟账户', '富途模擬賬戶'],
  'r.env.REAL': ['Futu live account', '富途真实账户', '富途真實賬戶'],
  'r.env.demo': ['Demo: simulated OpenD and prices', '演示：模拟的 OpenD 和行情', '演示：模擬的 OpenD 和行情'],
  'r.mode.dry_run': ['local fills, nothing sent to Futu', '本地模拟成交，不发到富途', '本地模擬成交，不發到富途'],
  'r.phase.continuous': ['Market open', '交易中', '交易中'],
  'r.phase.pre_open': ['Opening auction', '开市竞价', '開市競價'],
  'r.phase.lunch': ['Lunch break', '午休', '午休'],
  'r.phase.closing_auction': ['Closing auction', '收市竞价', '收市競價'],
  'r.phase.after_hours': ['After the close', '已收市', '已收市'],
  'r.phase.closed': ['Market closed', '休市', '休市'],
  'r.to_close': ['{t} to the close', '距收市 {t}', '距收市 {t}'],
  'r.start': ['Start', '启动', '啟動'],
  'r.stop': ['Stop', '停止', '停止'],
  'r.halt': ['Pause new entries', '暂停开仓', '暫停開倉'],
  'r.resume': ['Resume entries', '恢复开仓', '恢復開倉'],
  'r.flatten': ['Sell everything', '全部卖出', '全部賣出'],
  'r.sure_flatten': ['Sell all {n} holdings now?', '现在卖出全部 {n} 只持仓？', '現在賣出全部 {n} 隻持倉？'],
  'r.sure_stop': ['Stop the engine? Holdings stay as they are.', '停止运行？持仓保持不动。', '停止運行？持倉保持不動。'],
  'r.yes': ['Yes', '确认', '確認'],
  'r.no': ['Cancel', '取消', '取消'],
  'r.since': ['Since {d}', '{d} 起', '{d} 起'],
  'r.invested': ['{m} put to work', '投入 {m}', '投入 {m}'],
  'r.round_trips': ['{n} round trips', '{n} 个来回', '{n} 個來回'],
  'r.nothing': ['No fills yet. The statement starts with the first one.', '还没有成交。第一笔成交后，这里开始记账。', '還沒有成交。第一筆成交後，這裡開始記賬。'],
  'r.holdings': ['Holding now', '现在持有', '現在持有'],
  'r.none_held': ['Nothing held.', '没有持仓。', '沒有持倉。'],
  'r.working': ['Working orders', '在途订单', '在途訂單'],
  'r.cancel_all': ['Cancel all', '全部撤单', '全部撤單'],
  'r.sure_cancel': ['Cancel all {n} working orders?', '撤销全部 {n} 张在途订单？', '撤銷全部 {n} 張在途訂單？'],
  'r.filled_of': ['{a} of {b}', '{a} / {b}', '{a} / {b}'],
  'r.limit': ['Limit', '限价', '限價'],
  'r.done': ['Filled', '已成交', '已成交'],
  'r.fills': ['Fills', '成交', '成交'],
  'r.when': ['Time', '时间', '時間'],
  'r.stock': ['Stock', '股票', '股票'],
  'r.side': ['Trade', '买卖', '買賣'],
  'r.buy': ['Buy {n}', '买 {n}', '買 {n}'],
  'r.sell': ['Sell {n}', '卖 {n}', '賣 {n}'],
  'r.price': ['Filled', '成交价', '成交價'],
  'r.ref': ['Signal', '信号价', '信號價'],
  'r.slip': ['Slippage', '滑点', '滑點'],
  'r.fee': ['Fees', '费用', '費用'],
  'r.shares': ['Shares', '股数', '股數'],
  'r.last': ['Last', '现价', '現價'],
  'r.pl': ['P/L before fees', '未扣费盈亏', '未扣費盈虧'],
  'r.updated': ['Updated {t}', '更新于 {t}', '更新於 {t}'],
  'r.refresh': ['Refresh', '刷新', '刷新'],
  'r.setup_t': ['Run a verified strategy on your Futu paper account', '把验证过的策略放到富途模拟账户上跑', '把驗證過的策略放到富途模擬賬戶上跑'],
  'r.setup_p': ['After each signal it places the order through OpenD, and this page keeps the same statement as Verify: what it made, what each cost took, and just holding.', '每次出信号，它通过 OpenD 下单；这一页记的是和验证同样的账：赚了多少，每项成本拿走多少，以及拿着不动。', '每次出信號，它通過 OpenD 下單；這一頁記的是和驗證同樣的賬：賺了多少，每項成本拿走多少，以及拿著不動。'],
  'r.step1': ['Install Futu OpenD, sign in, and leave it running.', '安装富途 OpenD，登录后保持运行。', '安裝富途 OpenD，登入後保持運行。'],
  'r.step2': ['Write a starter config, then replace its trading section with the strategy you verified:', '生成一份配置，再把其中的 trading 一节换成刚才验证的策略：', '生成一份配置，再把其中的 trading 一節換成剛才驗證的策略：'],
  'r.get_opend': ['Download OpenD', '下载 OpenD', '下載 OpenD'],
  'r.step3': ['Start the console with that config:', '用这份配置打开控制台：', '用這份配置打開控制台：'],
  'r.demo': ['To look around first, the demo runs on a simulated OpenD:', '想先看看，演示版用模拟的 OpenD：', '想先看看，演示版用模擬的 OpenD：'],
  'r.copy': ['Copy', '复制', '複製'],
  'r.error': ['Last error: {e}', '最近的错误：{e}', '最近的錯誤：{e}'],

  'gate.title': ['This console needs its token', '这个控制台需要访问令牌', '這個控制台需要訪問令牌'],
  'gate.go': ['Open', '打开', '打開'],
};

const LANGS = ['en', 'zh-Hans', 'zh-Hant'];

function pickLang() {
  const saved = localStorage.getItem('futu-algo.lang');
  if (LANGS.includes(saved)) return saved;
  const nav = (navigator.language || 'en').toLowerCase();
  if (/^zh-(tw|hk|mo|hant)/.test(nav)) return 'zh-Hant';
  if (nav.startsWith('zh')) return 'zh-Hans';
  return 'en';
}

export let lang = pickLang();

export function setLang(next) {
  lang = next;
  localStorage.setItem('futu-algo.lang', next);
  document.documentElement.lang = next;
}

export function s(key, vars) {
  const row = STRINGS[key];
  let text = row ? row[LANGS.indexOf(lang)] : key;
  if (vars) for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, v);
  return text;
}

export const isZh = () => lang !== 'en';

export function h(tag, attrs, ...kids) {
  const node = document.createElementNS(
    tag === 'svg' || attrs?.svg ? 'http://www.w3.org/2000/svg' : 'http://www.w3.org/1999/xhtml',
    tag,
  );
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false || k === 'svg') continue;
    if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (k === 'text') node.textContent = v;
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    node.append(kid instanceof Node ? kid : String(kid));
  }
  return node;
}

export const svg = (tag, attrs, ...kids) => h(tag, { ...attrs, svg: true }, ...kids);

const MINUS = '−';

export function pct(x, digits = 1) {
  if (x == null || Number.isNaN(x)) return '';
  const v = x * 100;
  const text = Math.abs(v).toFixed(digits);
  if (Number(text) === 0) return `${(0).toFixed(digits)}%`;
  return `${v < 0 ? MINUS : '+'}${text}%`;
}

export function pctShort(x) {
  const v = x * 100;
  const a = Math.abs(v);
  // A small cost still shows as one: -0.04%, not 0%.
  const text = a >= 10 ? a.toFixed(0) : a >= 0.1 ? a.toFixed(1).replace(/\.0$/, '') : a.toFixed(2);
  if (Number(text) === 0) return '0%';
  return `${v < 0 ? MINUS : '+'}${text}%`;
}

export function money(x, { sign = true, cents = false } = {}) {
  if (x == null || Number.isNaN(x)) return '';
  const a = Math.abs(x);
  const text = cents
    ? a.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : a >= 1000 ? Math.round(a).toLocaleString('en-US') : a.toFixed(a >= 100 ? 0 : 2);
  const prefix = !sign ? '' : x < -0.005 ? MINUS : x > 0.005 ? '+' : '';
  return `${prefix}HK$${text}`;
}

export function price(x) {
  if (x == null) return '';
  return x >= 100 ? x.toFixed(1) : x >= 10 ? x.toFixed(2) : x.toFixed(3);
}

export function tenThousands(n) {
  if (isZh()) {
    const w = n / 10000;
    const unit = lang === 'zh-Hant' ? '萬' : '万';
    return `${Number.isInteger(w) ? w : w.toFixed(1)} ${unit}`;
  }
  return n >= 1e6 ? `${n / 1e6}m` : `${n / 1000}k`;
}

export function duration(minutes) {
  const hh = Math.floor(minutes / 60);
  const mm = Math.round(minutes % 60);
  if (isZh()) return hh ? `${hh} 小时 ${mm} 分`.replace('小时', lang === 'zh-Hant' ? '小時' : '小时') : `${mm} 分钟`.replace('分钟', lang === 'zh-Hant' ? '分鐘' : '分钟');
  return hh ? `${hh}h ${mm}m` : `${mm}m`;
}

// Exchange time, written the same in every language: 12-09 11:46.
export function clock(iso, tz = 'Asia/Hong_Kong') {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', {
    timeZone: tz, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${parts.month}-${parts.day} ${parts.hour}:${parts.minute}`;
}

export async function copy(text, button, label) {
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = s('v.copied');
    setTimeout(() => { button.textContent = label; }, 1400);
  } catch {
    button.textContent = label;
  }
}
