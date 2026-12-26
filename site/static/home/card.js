// The share image: the level line from edge to edge, the account's own line, and two figures.
// Amounts are left out unless asked for, so it can be posted without showing how much is there.

import { h, lang, pct } from '../js/ui.js';
import { t } from '../strings.js';
import { cash } from './format.js';

const W = 1080;
const H = 1350;
const PAD = 84;
const esc = (x) => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

let fonts;
function fontData() {
  fonts ??= Promise.all(['Bold', 'Regular'].map(async (w) => {
    const bytes = new Uint8Array(await (await fetch(`static/fonts/futu-algo-Figures-${w}.woff2`)).arrayBuffer());
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return `data:font/woff2;base64,${btoa(bin)}`;
  }));
  return fonts;
}

function curve(points, y0, height) {
  const vals = points.map((p) => p[1]);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  const x = (i) => (i / (points.length - 1)) * (W - PAD);
  const y = (v) => y0 + ((hi - v) / (hi - lo || 1)) * height;
  const d = points.map(([, v], i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');
  return { d, zero: y(0), end: [x(points.length - 1), y(vals.at(-1))] };
}

/** The image as SVG text. Drawn from the page's own colours, so it follows light and dark. */
export async function cardSVG({ report: r, name, amounts, sample }) {
  const css = getComputedStyle(document.documentElement);
  const v = (n) => css.getPropertyValue(n).trim();
  const [bold, regular] = await fontData();
  const a = r.account?.pct;
  const text = (x, y, size, weight, fill, body, cls = 'lab', anchor = 'start') =>
    `<text class="${cls}" x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="${v(fill)}" text-anchor="${anchor}">${esc(body)}</text>`;
  const out = [
    text(PAD, 134, 44, 600, '--ink', t(sample ? 'card.sample' : 'card.me', { y: t('r.year', { y: r.year }) })),
    text(W - PAD, 134, 32, 400, '--ink3', t('r.trades', { n: r.counts.trades }), 'lab', 'end'),
  ];
  if (a) {
    out.push(text(PAD - 8, 330, 200, 700, '--ink', pct(a.you), 'fig'));
  } else {
    const per = r.per_turnover * 100;
    out.push(text(PAD - 8, 330, 200, 700, '--ink', `${per < 0 ? '−' : '+'}${Math.abs(per).toFixed(Math.abs(per) < 10 ? 2 : 1)}`, 'fig'));
    out.push(text(PAD, 418, 36, 400, '--ink2', t('card.per')));
  }
  const c = curve(r.curve, a ? 500 : 560, a ? 480 : 420);
  out.push(`<path d="${c.d}L${c.end[0]},${c.zero}L0,${c.zero}Z" fill="${v('--ghost')}" opacity="0.55"/>`);
  out.push(`<rect x="0" y="${c.zero - 1.5}" width="${W}" height="3" fill="${v('--ink')}"/>`);
  out.push(`<path d="${c.d}" fill="none" stroke="${v('--ink')}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/>`);
  out.push(`<circle cx="${c.end[0]}" cy="${c.end[1]}" r="12" fill="${v('--ink')}"/>`);
  const below = r.total < 0;
  // The level line carries its own name, and its return when the file had holdings.
  const on = c.zero + (below ? -28 : 66);
  out.push(text(PAD, on, 38, 400, '--ink', t('r.nothing')));
  if (a) out.push(text(W - PAD, on, 64, 700, '--ink', pct(a.nothing), 'fig', 'end'));
  if (amounts) out.push(text(W - PAD - 26, c.end[1] + (below ? 64 : -34), 52, 700, '--ink', cash(r.total, r.base), 'fig', 'end'));
  // One line to talk about: the sale that ran on furthest, or the best trade when trading paid.
  const early = r.after_sell.rows[0];
  const i = below && early?.later > 0 ? early.i : r.trades.reduce((b, x, k) => (x.after != null && x.score > r.trades[b].score ? k : b), 0);
  const it = r.trades.find((x) => x.i === i) ?? r.trades[i];
  if (it?.after != null) out.push(text(PAD, 1150, 36, 600, '--ink', t(below ? 'card.early' : 'card.best', { s: name(it.key, it.name), x: pct(it.after, 0) })));
  // The image travels without the page, so it says itself when some of the prices are missing.
  const partial = new Set(r.warnings.filter((w) => w.code === 'unpriced' || w.code === 'stale').map((w) => w.key)).size;
  if (partial) out.push(text(PAD, 1202, 28, 400, '--ink3', t(partial > 1 ? 'card.partial' : 'card.partial1', { n: partial })));
  else if (r.warnings.some((w) => ['skipped', 'price_left', 'no_rate', 'after_table'].includes(w.code))) out.push(text(PAD, 1202, 28, 400, '--ink3', t('card.left')));
  out.push(text(PAD, H - 72, 28, 600, '--ink2', 'futu-algo'));
  out.push(text(W - PAD, H - 72, 28, 400, '--ink3', 'billpwchan.github.io/futu_algo', 'lab', 'end'));
  const sans = v('--sans').replace(/"/g, "'");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">
<style>@font-face{font-family:F;src:url(${bold}) format("woff2");font-weight:600 800}@font-face{font-family:F;src:url(${regular}) format("woff2");font-weight:300 500}
text{font-family:F,${sans}}text.lab{font-family:${sans}}</style>
<rect width="100%" height="100%" fill="${v('--ground')}"/>${out.join('')}</svg>`;
}

async function png(svgText) {
  const img = new Image();
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgText)}`;
  await img.decode();
  const canvas = Object.assign(document.createElement('canvas'), { width: W, height: H });
  canvas.getContext('2d').drawImage(img, 0, 0);
  return new Promise((ok) => canvas.toBlob(ok, 'image/png'));
}

/** Whether a picture can go to the phone's own share sheet. */
export const canSend = () => Boolean(navigator.canShare?.({ files: [new File([''], 'a.png', { type: 'image/png' })] })) && matchMedia('(pointer: coarse)').matches;

export function save(src, file) {
  const a = h('a', { href: src, download: file });
  document.body.append(a);
  a.click();
  a.remove();
}

export const send = (blob, file) => navigator.share({ files: [new File([blob], file, { type: 'image/png' })] }).catch(() => {});

export function openCard({ report, sample, name }) {
  const file = `${t('card.file', { y: report.year })}.png`;
  const shot = h('img', { alt: t('r.share'), width: W, height: H });
  const box = h('input', { type: 'checkbox', id: 'amounts' });
  let blob;
  let turn = 0;
  const make = async () => {
    const mine = ++turn;
    const made = await png(await cardSVG({ report, sample, name, amounts: box.checked }));
    if (mine !== turn) return;
    blob = made;
    if (shot.src) URL.revokeObjectURL(shot.src);
    shot.src = URL.createObjectURL(blob);
  };
  box.addEventListener('change', make);
  const phone = canSend();
  const keep = () => save(shot.src, file);
  const dialog = h('dialog', { class: 'card', lang },
    h('div', { class: 'card-shot' }, shot),
    h('div', { class: 'card-acts' },
      h('label', null, box, h('span', null, t('card.amounts'))),
      h('button', { type: 'button', class: 'go', onclick: phone ? () => send(blob, file) : keep }, h('span', null, t(phone ? 'card.send' : 'card.save'))),
      phone ? h('button', { type: 'button', onclick: keep }, t('card.save')) : null,
      h('button', { type: 'button', onclick: () => dialog.close() }, t('card.close'))));
  dialog.addEventListener('close', () => { if (shot.src) URL.revokeObjectURL(shot.src); dialog.remove(); });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
  document.body.append(dialog);
  dialog.showModal();
  make();
}
