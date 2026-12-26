// The year from memory: up to three trades written down, and at once what they left somebody with beside
// doing nothing. One form holds the trade being written; the others stand above it as a line each.
// Everything stays in this page's memory and is gone when it closes.

import { h, isZh, lang } from '../js/ui.js';
import { t } from '../strings.js';
import { amountOf, together } from './recall.js';
import { cash, count, month, symbol } from './format.js';
import { canSend, save, send } from './card.js';
import { picture } from './picture.js';

const MOST = 3;
const FIELDS = ['stock', 'market', 'bought', 'buy', 'sold', 'sell', 'now', 'much', 'unit'];
const NUMBERS = ['buy', 'sell', 'now', 'much'];
// Browsers inside a chat app neither download nor share; there a long press on the picture does both.
const INSIDE = /MicroMessenger|QQ\/|Weibo|DingTalk|xhsdiscover/i.test(navigator.userAgent);

const blank = () => ({ stock: '', market: isZh() ? 'HK' : 'US', bought: '', buy: '', sold: '', sell: '', now: '', much: '', unit: 'money', chosen: false });
const started = (x) => ['stock', 'bought', 'sold', ...NUMBERS].some((k) => x[k]);
const plain = (x) => x.toLocaleString('en-US', { maximumFractionDigits: 3 });
/** Chinese and Latin letters or figures side by side take a space. */
const spaced = (x) => (isZh() ? x.replace(/([\u4e00-\u9fff])(?=[A-Za-z0-9])/g, '$1 ').replace(/([A-Za-z0-9])(?=[\u4e00-\u9fff])/g, '$1 ').trim() : x);
/** What came out of remembered prices is said in whole dollars. */
const whole = (x, ccy) => `${symbol(ccy)}${Math.round(Math.abs(x)).toLocaleString('en-US')}`;
const longMonth = (m) => (isZh() ? month(m - 1) : new Date(2000, m - 1, 1).toLocaleString('en-GB', { month: 'long' }));

/** Wires the section up. `known(text)` gives {key, market} for what somebody typed, `name(key)` a stock's name.
 *  Returns what to call when the language or the colours change. */
export function year({ known, name }) {
  const root = document.getElementById('year');
  const form = root.querySelector('form');
  const [said, figure, why, go] = ['.said', '.figure', '.why', '.go'].map((x) => root.querySelector(x));
  const [others, note, add, drop] = ['.others', '.note', '.add', '.drop'].map((x) => form.querySelector(x));
  const sent = root.querySelector('.sent');
  const shot = h('img', { width: 1080, height: 1350 });
  const press = h('p', null);
  const words = window.season(lang);
  const trades = [{ ...blank(), ...Object.fromEntries(FIELDS.map((k) => [k, form[k].value])) }];
  let open = 0;
  let sum = null;
  let blob = null;
  let turn = 0;
  const say = (key, more) => t(key, { ...window.season(lang), ...more });
  const file = () => `${say('y.file')}.png`;

  const read = (x) => {
    const at = known(x.stock);
    return { ...x, code: at?.key?.replace('.HK', ''), ...Object.fromEntries(NUMBERS.map((k) => [k, amountOf(x[k])])),
      bought: Number(x.bought) || x.bought, sold: Number(x.sold) || x.sold };
  };
  const nameOf = (x) => {
    const key = known(x.stock)?.key;
    if (/^[\d.HKhk]+$/.test(x.stock.trim()) && key) return name(key);
    return (key && !key.endsWith('.HK') ? key : x.stock.trim()) || t('y.some');
  };

  function reason() {
    if (!sum.done) return started(trades[open]) || trades.length > 1 ? [t('y.first')] : [t('y.empty'), t('y.first')];
    const out = [];
    const { worst } = sum;
    if (sum.total >= 0.5) out.push(t('y.won'));
    if (worst) {
      const x = read(trades[worst.i]);
      const sale = worst.side < 0;
      const vars = {
        s: nameOf(trades[worst.i]), p: plain(sale ? x.sell : x.buy), now: plain(sale ? x.now : x.sell && x.sold !== 'held' ? x.sell : x.now),
        when: Number(sale ? x.sold : x.bought) ? t('y.when', { m: longMonth(sale ? x.sold : x.bought) }) : '',
      };
      out.push(t(sale ? 'y.sale' : x.sold === 'held' ? 'y.buy_held' : 'y.buy_sold', vars));
      // With one trade that lost, the large number has said it already.
      if (Math.abs(worst.gain + sum.total) >= 1) out.push(t(sale ? 'y.kept' : 'y.unbought', { x: whole(worst.gain, sum.ccy) }));
    } else if (Math.abs(sum.total) < 0.5) out.push(t('y.still'));
    return out.map(spaced);
  }

  function hint() {
    const x = trades[open];
    const r = sum.each[open];
    const bad = NUMBERS.find((k) => x[k].trim() && amountOf(x[k]) == null && !form[k].closest('.row').hidden && !form[k].matches('.off'));
    if (bad) return t('y.bad', { x: x[bad].trim() });
    if (!started(x)) return '';
    if (r.missing) {
      const list = r.missing.map((k) => t(`y.need.${k}`));
      return t('y.todo', { x: list.join(isZh() ? '、' : ', ') });
    }
    if (r.untouched) return '';
    if (r.split) return t('y.split');
    if (!read(x).now) return t('y.early');
    const f = whole(r.fees, r.ccy);
    if (x.unit === 'shares') return t('y.done_money', { v: whole(r.qty * r.price, r.ccy), f });
    return t('y.done', { n: count(r.qty < 10 ? Math.round(r.qty * 100) / 100 : Math.round(r.qty)), f });
  }

  /** The picture is made ahead, because a phone only opens its share sheet straight from the tap. */
  async function shoot() {
    const mine = ++turn;
    const ready = sum.done > 0;
    go.hidden = !ready;
    sent.hidden = !ready;
    blob = null;
    if (!ready) return;
    const canvas = await picture(sum, window.season(lang));
    if (mine !== turn) return;
    shot.src = canvas.toDataURL('image/png');
    shot.alt = `${say(sum.total <= -0.5 ? 'y.pic.less' : 'y.pic.more')} ${figure.textContent}`;
    canvas.toBlob((b) => { if (mine === turn) blob = b; }, 'image/png');
  }

  function render() {
    sum = together(trades.map(read), words.year);
    const some = Math.abs(sum.total) >= 0.5;
    said.textContent = say(some && sum.total < 0 ? 'y.less' : 'y.more');
    figure.textContent = some ? whole(sum.total, sum.ccy) : '0';
    figure.style.setProperty('--n', Math.max(figure.textContent.length, 6));
    figure.classList.toggle('none', !sum.done);
    // A sentence goes to the next line whole when it can.
    why.replaceChildren(...reason().flatMap((x, i) => [i ? ' ' : '', h('span', null, x)]));

    const x = trades[open];
    const [before, held] = [x.bought === 'before', x.sold === 'held'];
    // A price that nothing hangs on is not asked for.
    for (const [k, off] of [['buy', before], ['sell', held]]) form[k].classList.toggle('off', off);
    for (const k of ['now', 'much']) form[k].closest('.row').hidden = before && held;
    form.querySelector('[for=y-much]').textContent = t(before ? 'y.much_sold' : 'y.much_bought');
    form.unit.options[0].textContent = t(x.market === 'US' ? 'y.USD' : 'y.HKD');
    for (const o of form.sold.options) o.disabled = Number(o.value) > 0 && Number(o.value) < Number(x.bought);
    for (const k of ['bought', 'sold']) form[k].classList.toggle('unset', !x[k]);
    note.textContent = hint();
    add.hidden = Boolean(sum.each[open].missing) || trades.length >= MOST;
    drop.hidden = !started(x) && trades.length === 1;
    root.querySelector('.peg').hidden = !sum.mixed;
    root.classList.toggle('writing', Boolean(sum.each[open].missing));
    others.replaceChildren(...trades.flatMap((y, i) => (i === open ? [] : [h('button', { type: 'button', onclick: () => turnTo(i) },
      h('span', null, y.stock.trim() ? nameOf(y) : t('y.some')),
      h('b', null, sum.each[i].missing ? t('y.blank') : sum.each[i].ccy ? cash(Math.round(sum.each[i].score), sum.each[i].ccy).replace(/\.00$/, '') : '0'))])));
    shoot();
  }

  /** The market follows from the name until somebody says otherwise. */
  function guess(x) {
    if (!x.chosen) x.market = known(x.stock)?.market ?? blank().market;
  }

  function fill() {
    for (const k of FIELDS) form[k].value = trades[open][k];
    render();
  }
  function turnTo(i) { open = i; fill(); }

  form.addEventListener('input', (e) => {
    const x = trades[open];
    x[e.target.name] = e.target.value;
    if (e.target.name === 'market') x.chosen = true;
    guess(x);
    form.market.value = x.market;
    if (Number(x.sold) && Number(x.sold) < Number(x.bought)) form.sold.value = x.sold = '';
    render();
  });
  // An amount left behind is shown as it was read: 5万 is 50,000.
  form.much.addEventListener('change', () => {
    const n = amountOf(form.much.value);
    if (n) form.much.value = trades[open].much = plain(n);
  });
  // Enter goes on to the next thing left to fill in.
  form.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || !e.target.matches('input')) return;
    e.preventDefault();
    const fields = [...form.querySelectorAll('input, .row > select, .choose select')].filter((el) => el.offsetParent && getComputedStyle(el).visibility !== 'hidden');
    const next = fields.slice(fields.indexOf(e.target) + 1).find((el) => !el.value);
    if (next) next.focus(); else e.target.blur();
  });
  form.addEventListener('submit', (e) => e.preventDefault());
  // On a phone the keyboard pushes the number out of sight; it comes back when the form is left.
  form.addEventListener('focusout', (e) => {
    if (e.relatedTarget || !sum.done) return;
    setTimeout(() => {
      if (!form.contains(document.activeElement) && said.getBoundingClientRect().top < 60 && !sum.each[open].missing) window.scrollTo({ top: 0, behavior: 'smooth' });
    }, 80);
  });
  add.addEventListener('click', () => { trades.push(blank()); turnTo(trades.length - 1); form.stock.focus(); });
  drop.addEventListener('click', () => {
    trades.splice(open, 1);
    if (!trades.length) trades.push(blank());
    turnTo(trades.length - 1);
  });
  go.addEventListener('click', () => {
    if (INSIDE) {
      go.hidden = true;
      sent.scrollIntoView({ block: 'start', behavior: 'smooth' });
    } else if (canSend() && blob) send(blob, file());
    else save(shot.src, file());
  });

  sent.append(shot, press);
  // The months that have been, in January all of last year's.
  const last = window.season('en').in === 'This year' ? new Date().getMonth() + 1 : 12;
  for (const k of ['bought', 'sold']) for (const o of [...form[k].options]) if (Number(o.value) > last) o.remove();

  const reword = () => {
    for (const x of trades) guess(x);
    form.market.value = trades[open].market;
    for (const el of root.querySelectorAll('[data-t]')) {
      const text = say(el.dataset.t);
      if ('placeholder' in el) el.placeholder = text; else el.textContent = text;
    }
    for (const k of ['bought', 'sold']) for (const o of form[k].options) if (Number(o.value)) o.textContent = longMonth(Number(o.value));
    for (const [k, key] of [['market', 'y.market'], ['buy', 'y.need.buy'], ['sell', 'y.need.sell'], ['now', 'y.need.now'], ['unit', 'y.unit']]) form[k].setAttribute('aria-label', t(key));
    go.firstChild.textContent = t(canSend() || INSIDE ? 'y.send' : 'y.save');
    press.textContent = INSIDE ? t('y.press') : '';
    render();
  };
  reword();
  return { reword, repaint: shoot };
}
