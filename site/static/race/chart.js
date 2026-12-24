// The race: Do Nothing is a level line, because its whole season is known already. The grey ground is as far as
// luck alone gets this many players. Everybody is a line that starts on the level one, one close at a time.

import { svg } from '../js/ui.js';

const DAY = 864e5;
const ms = (d) => Date.parse(`${d}T00:00:00Z`);
const iso = (t) => new Date(t).toISOString().slice(0, 10);
const MINUS = '−';

export function percent(x, digits = 2) {
  const body = Math.abs(x).toFixed(digits);
  return `${Number(body) === 0 ? '' : x < 0 ? MINUS : '+'}${body}%`;
}

function step(span) {
  const raw = span / 5;
  const mag = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].find((n) => n * mag >= raw) * mag;
}

/** The last day drawn: far enough ahead to leave the race room, and no further than the season goes. */
export function horizon(sessions, start, end) {
  const gone = ms(sessions.at(-1)) - ms(start);
  return iso(Math.min(ms(end), ms(start) + Math.max(28 * DAY, gone * 1.6)));
}

/** Days to write under the chart: Mondays while it shows weeks, the first of the month after that. */
function ticks(start, end) {
  const out = [];
  const short = ms(end) - ms(start) < 75 * DAY;
  for (let t = ms(start) + DAY; t < ms(end); t += DAY) {
    const d = new Date(t);
    if (short ? d.getUTCDay() === 1 : d.getUTCDate() === 1) out.push(iso(t));
  }
  return { short, days: out };
}

/**
 * lines: [{id, color, width, values}], values by session, null before a line begins; crowd: lists of values for the
 * thin lines behind them; luck: {high, low} by session.
 */
export function race({ sessions, start, end, lines, crowd = [], luck, width, height, label, words, month, date, onpoint }) {
  const small = width < 640;
  const foot = 26;
  const top = 10;
  const to = horizon(sessions, start, end);
  const all = [...lines.flatMap((l) => l.values), ...crowd.flat(), ...(luck ? [...luck.high, ...luck.low] : [])].filter((v) => v != null);
  const reach = Math.max(0.5, ...all.map(Math.abs));
  // Room on both sides of the level line, whichever way the field has gone.
  const hi = Math.max(...all, reach * 0.35) + reach * 0.12;
  const lo = Math.min(...all, -reach * 0.35) - reach * 0.12;
  const x = (d) => ((ms(d) - ms(start)) / (ms(to) - ms(start))) * (width - 8) + 4;
  const y = (v) => top + ((hi - v) / (hi - lo)) * (height - top - foot);
  const path = (values) => values.reduce((a, v, i) => (v == null ? a : `${a}${a ? 'L' : 'M'}${x(sessions[i]).toFixed(1)},${y(v).toFixed(1)}`), '');
  const g = svg('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: 'track' });
  const last = x(sessions.at(-1));
  if (luck) {
    const back = sessions.map((d, i) => `L${x(d).toFixed(1)},${y(luck.low[i]).toFixed(1)}`).reverse().join('');
    g.append(svg('path', { d: `${path(luck.high)}${back}Z`, class: 'luck' }));
  }
  const { short, days } = ticks(start, to);
  let before = -Infinity;
  for (const d of days) {
    if (x(d) - before < (small ? 60 : 84) || x(d) > width - 66) continue;
    before = x(d);
    g.append(svg('text', { x: before, y: height - 6, 'font-size': 12, fill: 'var(--ink3)', class: 'lab' }, short ? date(d) : month(new Date(ms(d)).getUTCMonth())));
  }
  for (const values of crowd) g.append(svg('path', { d: path(values), class: 'one' }));
  g.append(svg('line', { x1: 0, x2: width, y1: y(0), y2: y(0), stroke: 'var(--ink)', 'stroke-width': 4 }));
  // In the room right of the last close: on one line, or on two, or not at all once the season has filled the chart.
  const long = (t) => [...t].reduce((a, c) => a + (c > '⺀' ? 13 : 6.6), 0);
  const room = sessions.length < 3 ? width : width - last - 14;
  const parts = words.nothing.split('|');
  const rows = long(parts.join('')) < room ? [parts.join('')] : Math.max(...parts.map(long)) < room ? parts : [];
  rows.forEach((t, i) => g.append(svg('text', { x: width, y: y(0) + 20 + 17 * i, 'text-anchor': 'end', 'font-size': 13, fill: 'var(--ink)', class: 'lab' }, t.trim())));
  const by = step(hi - lo);
  for (let v = Math.ceil(lo / by) * by; v <= hi; v += by) {
    if (Math.abs(v) < by / 2) continue;
    // The words under the level line are there.
    if (y(v) > y(0) && y(v) < y(0) + 10 + 20 * rows.length) continue;
    g.append(svg('text', { x: width, y: y(v) + 4, 'text-anchor': 'end', 'font-size': 11, fill: 'var(--ink3)' }, percent(v, by < 1 ? 1 : 0)));
  }
  // How far luck goes is written where it ends, when it has gone far enough to stand clear of the level line.
  if (luck && width - last > (small ? 74 : 110)) {
    const wide = (v) => (v > 0 ? y(0) - y(v) > 16 : y(v) - y(0) > 14 + 17 * rows.length);
    if (wide(luck.high.at(-1))) g.append(svg('text', { x: last + 10, y: y(luck.high.at(-1)) + 4, 'font-size': 12, fill: 'var(--ink3)', class: 'lab' }, words.lucky));
    if (wide(luck.low.at(-1))) g.append(svg('text', { x: last + 10, y: y(luck.low.at(-1)) + 4, 'font-size': 12, fill: 'var(--ink3)', class: 'lab' }, words.unlucky));
  }
  const dots = [];
  for (const l of lines) {
    g.append(svg('path', { d: path(l.values), fill: 'none', stroke: l.color, 'stroke-width': l.width, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    const dot = svg('circle', { r: l.width + 2.5, fill: l.color, stroke: 'var(--ground)', 'stroke-width': 2 });
    g.append(dot);
    dots.push([dot, l]);
  }
  const stem = svg('line', { y1: top, y2: height - foot, stroke: 'var(--ink3)', 'stroke-width': 1, visibility: 'hidden' });
  g.append(stem);
  const show = (i) => {
    const n = i ?? sessions.length - 1;
    for (const [dot, l] of dots) {
      dot.setAttribute('visibility', l.values[n] == null ? 'hidden' : 'visible');
      dot.setAttribute('cx', x(sessions[n]));
      dot.setAttribute('cy', y(l.values[n] ?? 0));
    }
    stem.setAttribute('visibility', i == null ? 'hidden' : 'visible');
    stem.setAttribute('x1', x(sessions[n]));
    stem.setAttribute('x2', x(sessions[n]));
    onpoint(n);
  };
  show(null);
  const at = (e) => {
    const r = g.getBoundingClientRect();
    const px = ((e.clientX - r.left) * width) / r.width;
    let best = 0;
    sessions.forEach((d, i) => { if (Math.abs(x(d) - px) < Math.abs(x(sessions[best]) - px)) best = i; });
    show(best);
  };
  g.style.touchAction = 'pan-y';
  g.addEventListener('pointermove', at);
  g.addEventListener('pointerdown', at);
  g.addEventListener('pointerleave', () => show(null));
  return g;
}
