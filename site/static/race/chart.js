// The race: Do Nothing is a level line drawn to the end of the season, because its whole season is known
// already. Everybody else is a line that wanders off it, one close at a time.

import { svg } from '../js/ui.js';

const ms = (d) => Date.parse(`${d}T00:00:00Z`);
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

/** lines: [{id, color, width, values}], values by session. */
export function race({ sessions, start, end, lines, width, height, label, nothing, month, onpoint }) {
  const small = width < 640;
  const foot = 26;
  const top = 10;
  const all = lines.flatMap((l) => l.values);
  const reach = Math.max(1, ...all.map(Math.abs));
  // Room on both sides of the level line, whichever way the field has gone.
  const hi = Math.max(...all, reach * 0.35) + reach * 0.12;
  const lo = Math.min(...all, -reach * 0.35) - reach * 0.12;
  const x = (d) => ((ms(d) - ms(start)) / (ms(end) - ms(start))) * (width - 8) + 4;
  const y = (v) => top + ((hi - v) / (hi - lo)) * (height - top - foot);
  const g = svg('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: 'track' });
  const by = step(hi - lo);
  for (let v = Math.ceil(lo / by) * by; v <= hi; v += by) {
    if (Math.abs(v) < by / 2) continue;
    g.append(svg('line', { x1: 0, x2: width, y1: y(v), y2: y(v), stroke: 'var(--ghost)', 'stroke-width': 1, opacity: 0.7 }));
    // The words under the level line are there.
    if (y(v) > y(0) && y(v) < y(0) + 40) continue;
    g.append(svg('text', { x: width, y: y(v) - 5, 'text-anchor': 'end', 'font-size': 11, fill: 'var(--ink3)' }, percent(v, by < 1 ? 1 : 0)));
  }
  let last = -Infinity;
  const from = new Date(ms(start) + 864e5);
  for (const d = new Date(Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), 1)); d.getTime() < ms(end); d.setUTCMonth(d.getUTCMonth() + 1)) {
    const at = d.toISOString().slice(0, 10);
    if (at < start || x(at) - last < (small ? 44 : 60)) continue;
    last = x(at);
    g.append(svg('text', { x: last, y: height - 6, 'font-size': 12, fill: 'var(--ink3)', class: 'lab' }, month(d.getUTCMonth())));
  }
  g.append(svg('line', { x1: 0, x2: width, y1: y(0), y2: y(0), stroke: 'var(--ink)', 'stroke-width': 4 }));
  g.append(svg('text', { x: width, y: y(0) + 20, 'text-anchor': 'end', 'font-size': 13, fill: 'var(--ink)', class: 'lab' }, nothing));
  const dots = [];
  for (const l of lines) {
    const d = l.values.map((v, i) => `${i ? 'L' : 'M'}${x(sessions[i]).toFixed(1)},${y(v).toFixed(1)}`).join('');
    g.append(svg('path', { d, fill: 'none', stroke: l.color, 'stroke-width': l.width, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    const dot = svg('circle', { r: l.width + 2.5, fill: l.color, stroke: 'var(--ground)', 'stroke-width': 2 });
    g.append(dot);
    dots.push([dot, l]);
  }
  const stem = svg('line', { y1: top, y2: height - foot, stroke: 'var(--ink3)', 'stroke-width': 1, visibility: 'hidden' });
  g.append(stem);
  const show = (i) => {
    const n = i ?? sessions.length - 1;
    for (const [dot, l] of dots) { dot.setAttribute('cx', x(sessions[n])); dot.setAttribute('cy', y(l.values[n])); }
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
