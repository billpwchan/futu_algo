// The picture somebody sends: one level line from edge to edge, which is doing nothing, and their number
// standing on it or hanging from it. Drawn from the page's colours, so it follows light and dark.

import { lang } from '../js/ui.js';
import { t } from '../strings.js';
import { symbol } from './format.js';

export const W = 1080;
export const H = 1350;
const PAD = 84;
const ADDRESS = 'billpwchan.github.io/futu_algo';
const FIG = '"futu-algo Figures"';

/** Draws on a canvas and gives it back. `total` in `ccy`; a draw has no currency. */
export async function picture({ total, ccy }, words) {
  await Promise.all([700, 400].map((w) => document.fonts.load(`${w} 100px ${FIG}`)));
  const css = getComputedStyle(document.documentElement);
  const v = (n) => css.getPropertyValue(n).trim();
  const canvas = Object.assign(document.createElement('canvas'), { width: W, height: H, lang });
  const g = canvas.getContext('2d');
  const put = (text, x, y, size, weight, fill, { family = v('--sans'), align = 'left', most = W - 2 * PAD } = {}) => {
    g.font = `${weight} ${size}px ${family}`;
    const wide = g.measureText(text).width;
    if (wide > most) g.font = `${weight} ${Math.floor((size * most) / wide)}px ${family}`;
    g.fillStyle = v(fill);
    g.textAlign = align;
    g.fillText(text, x, y);
  };
  const draw = Math.abs(total) < 0.5;
  const number = draw ? '0' : `${symbol(ccy)}${Math.round(Math.abs(total)).toLocaleString('en-US')}`;
  g.fillStyle = v('--ground');
  g.fillRect(0, 0, W, H);
  put(t(total < 0 && !draw ? 'y.pic.less' : 'y.pic.more', words), PAD, 150, 52, 600, '--ink');

  // The number is set as large as it fits, and its height decides how far it is from the line.
  g.font = `700 100px ${FIG}`;
  const size = Math.min(290, Math.floor((100 * (W - 2 * PAD)) / g.measureText(number).width));
  const tall = size * 0.71;
  const below = total < 0 && !draw;
  const level = below ? 420 : 760;
  g.fillStyle = v('--ink');
  g.fillRect(0, level - 4, W, 8);
  put(t('y.pic.line'), W - PAD, below ? level - 30 : level + 62, 36, 400, '--ink2', { align: 'right' });
  put(number, PAD - size * 0.03, below ? level + 76 + tall : level - 60, size, 700, '--ink', { family: FIG, most: W });

  const said = t(draw ? 'y.pic.draw' : below ? 'y.pic.lost' : 'y.pic.won').split('\n');
  said.forEach((line, i) => put(line, PAD, 1010 + i * 76, 52, 600, '--ink'));
  put(ADDRESS, PAD, H - 84, 38, 400, '--ink2');
  return canvas;
}
