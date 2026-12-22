// The review's marks. One idea runs through them: a level line is the account with no trades in
// it, and everything the trades did is drawn as distance from that line. Drawn at the size they
// are shown, so type never scales; hover and touch find the nearest date or trade.

import { svg } from '../js/ui.js';

const DAY = 864e5;
const ms = (d) => Date.parse(`${d}T00:00:00Z`);

export function textWidth(text, size) {
  let w = 0;
  for (const ch of String(text)) w += /[⺀-￿]/.test(ch) ? size : size * 0.56;
  return w;
}

function niceStep(span, target) {
  const raw = span / Math.max(target, 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const n = raw / mag;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * mag;
}

function frame(width, height, label, cls) {
  return svg('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: cls });
}

const text = (x, y, body, a = {}) => svg('text', { x, y, 'font-size': 12, fill: 'var(--ink3)', ...a }, body);
const line = (x1, y1, x2, y2, a = {}) => svg('line', { x1, y1, x2, y2, stroke: 'var(--ghost)', 'stroke-width': 1, ...a });

/** Month names along the foot, as many as fit. */
function months(g, x, from, to, y, name, room) {
  const a = new Date(ms(from) + DAY);
  let last = -Infinity;
  for (const d = new Date(Date.UTC(a.getUTCFullYear(), a.getUTCMonth(), 1)); d.getTime() < ms(to); d.setUTCMonth(d.getUTCMonth() + 1)) {
    const at = x(d.getTime());
    if (at - last < room || d.getTime() < ms(from)) continue;
    last = at;
    g.append(text(at, y, name(d.getUTCMonth()), { class: 'lab' }));
  }
}

/** Follow the pointer: `pick(x, y)` returns what is nearest, `show(it)` draws it; null clears. */
function track(g, pick, show) {
  const at = (e) => {
    const r = g.getBoundingClientRect();
    const k = g.viewBox.baseVal.width / r.width;
    show(pick((e.clientX - r.left) * k, (e.clientY - r.top) * k));
  };
  g.style.touchAction = 'pan-y';
  g.addEventListener('pointermove', at);
  g.addEventListener('pointerdown', at);
  g.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') show(null); });
}

/**
 * The account against the level line.
 * points: [[date, gap]]; ends: {nothing, you} the words at the two line ends, each [name, figure].
 * The level line comes in from the window's edge, `bleed` px before the year starts.
 */
export function gapCurve({ points, ends, width, height, bleed = 0, fmt, month, label, onpoint }) {
  const small = width < 640;
  const right = small ? bleed : 168;
  const top = small ? 30 : 20;
  const pw = width - right;
  const vals = points.map((p) => p[1]);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  const span = hi - lo || 1;
  // On a phone the account's own label goes under (or over) the line's last stretch.
  const under = vals.at(-1) < 0;
  const foot = 26 + (small && under ? 26 : 0);
  // Room on the line's other side, so the level line never sits on the edge.
  const min = lo - span * (lo < 0 ? 0.06 : 0.16);
  const max = hi + span * (hi > 0 ? 0.06 : 0.16);
  const t0 = ms(points[0][0]);
  const t1 = ms(points.at(-1)[0]);
  const x = (t) => bleed + ((t - t0) / (t1 - t0 || 1)) * (pw - bleed);
  const y = (v) => top + ((max - v) / (max - min)) * (height - top - foot);
  const g = frame(width, height, label, 'gap-curve');

  const step = niceStep(span, small ? 3 : 4);
  for (let v = Math.ceil(min / step) * step; v <= max; v += step) {
    if (Math.abs(v) < step / 2) continue;
    g.append(line(bleed, y(v), pw, y(v), { opacity: 0.7 }));
    g.append(text(bleed, y(v) - 5, fmt(v), { 'font-size': 11 }));
  }
  const xy = points.map(([d, v]) => [x(ms(d)), y(v)]);
  const path = xy.map(([a, b], i) => `${i ? 'L' : 'M'}${a.toFixed(1)},${b.toFixed(1)}`).join('');
  g.append(svg('path', { d: `${path}L${pw},${y(0)}L${bleed},${y(0)}Z`, fill: 'var(--ghost)', opacity: 0.55 }));
  g.append(line(0, y(0), pw, y(0), { stroke: 'var(--ink)', 'stroke-width': 1.5 }));
  g.append(svg('path', { d: path, fill: 'none', stroke: 'var(--ink)', 'stroke-width': 2.75, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
  months(g, x, points[0][0], points.at(-1)[0], height - 6, month, small ? 56 : 64);

  const yEnd = y(vals.at(-1));
  g.append(svg('circle', { cx: xy.at(-1)[0], cy: yEnd, r: 4.5, fill: 'var(--ink)' }));
  const tag = (words, yy, strong) => {
    const [name, figure] = words;
    if (small) {
      g.append(svg('text', { x: strong ? pw : bleed, y: yy, 'text-anchor': strong ? 'end' : 'start', 'font-size': 13, fill: 'var(--ink)' },
        svg('tspan', { class: 'lab', 'font-weight': strong ? 600 : 400 }, name),
        figure ? svg('tspan', { dx: 6, 'font-weight': 700, 'font-size': 15 }, figure) : null));
      return;
    }
    g.append(text(pw + 16, yy, name, { class: 'lab', 'font-size': 14, fill: 'var(--ink)', 'font-weight': strong ? 600 : 400 }));
    if (figure) g.append(text(pw + 16, yy + 25, figure, { 'font-size': 24, 'font-weight': 700, fill: strong ? 'var(--ink)' : 'var(--ink2)' }));
  };
  if (small) {
    tag(ends.nothing, y(0) + (under ? -9 : 18), false);
    const near = xy.filter(([a]) => a > pw - textWidth(ends.you.join(' '), 15) - 12).map((q) => q[1]);
    tag(ends.you, under ? Math.max(...near) + 24 : Math.max(Math.min(...near) - 14, 14), true);
  } else {
    // Two labels of two lines each need 56px between them.
    let a = y(0) - (ends.nothing[1] ? 6 : -4);
    let b = yEnd - (ends.you[1] ? 6 : -4);
    const need = ends.nothing[1] ? 58 : 24;
    if (Math.abs(a - b) < need) {
      const mid = (a + b) / 2;
      a = mid + (under ? -need / 2 : need / 2);
      b = mid + (under ? need / 2 : -need / 2);
    }
    const low = height - foot - (ends.you[1] ? 25 : 0);
    if (Math.max(a, b) > low) { const d = Math.max(a, b) - low; a -= d; b -= d; }
    if (Math.min(a, b) < 14) { const d = 14 - Math.min(a, b); a += d; b += d; }
    tag(ends.nothing, a, false);
    tag(ends.you, b, true);
  }

  const cross = svg('g', { visibility: 'hidden', 'pointer-events': 'none' });
  const stem = line(0, 0, 0, 0, { stroke: 'var(--ink)', 'stroke-width': 1 });
  const dot = svg('circle', { r: 5, fill: 'var(--ink)', stroke: 'var(--ground)', 'stroke-width': 2 });
  cross.append(stem, dot);
  g.append(svg('rect', { x: 0, y: 0, width: pw, height, fill: 'transparent' }), cross);
  track(g, (px) => {
    let best = 0;
    xy.forEach(([a], i) => { if (Math.abs(a - px) < Math.abs(xy[best][0] - px)) best = i; });
    return best;
  }, (i) => {
    cross.setAttribute('visibility', i == null ? 'hidden' : 'visible');
    if (i != null) {
      for (const [k, v] of Object.entries({ x1: xy[i][0], x2: xy[i][0], y1: y(0), y2: xy[i][1] })) stem.setAttribute(k, v);
      dot.setAttribute('cx', xy[i][0]);
      dot.setAttribute('cy', xy[i][1]);
    }
    onpoint?.(i);
  });
  return g;
}

/**
 * Each trade as a stem from the level line: up for what it added, down for what it cost.
 * marks: [{day, value, buy, tag}], in time order.
 */
export function stems({ marks, from, to, width, height, bleed = 0, month, label, onmark, onpick }) {
  const small = width < 640;
  const foot = 26;
  const top = 26;
  const lo = Math.min(0, ...marks.map((m) => m.value));
  const hi = Math.max(0, ...marks.map((m) => m.value));
  const span = hi - lo || 1;
  const low = height - foot - (lo < 0 ? 24 : 8);
  const x = (t) => bleed + ((t - ms(from)) / (ms(to) - ms(from) || 1)) * (width - bleed * 2 - 6);
  const y = (v) => top + ((hi - v) / span) * (low - top);
  const g = frame(width, height, label, 'stems');
  g.append(line(0, y(0), width, y(0), { stroke: 'var(--ink)', 'stroke-width': 1.5 }));
  // Trades of one day stand side by side.
  const seen = new Map();
  const pos = marks.map((m) => {
    const n = seen.get(m.day) || 0;
    seen.set(m.day, n + 1);
    return [x(ms(m.day)) + n * 5, y(m.value)];
  });
  const r = marks.length > 300 ? 2 : marks.length > 120 ? 2.75 : 3.75;
  const nodes = marks.map((m, i) => {
    const [px, py] = pos[i];
    const node = svg('g', { class: 'stem' },
      line(px, y(0), px, py, { stroke: 'var(--ink2)', 'stroke-width': marks.length > 300 ? 0.75 : 1.25 }),
      svg('circle', { cx: px, cy: py, r, fill: m.buy ? 'var(--ink)' : 'var(--ground)', stroke: 'var(--ink)', 'stroke-width': 1.5 }));
    g.append(node);
    return node;
  });
  // Name the extremes only; a label that would touch another is left to the pointer.
  const placed = [];
  const order = marks.map((_, i) => i).sort((a, b) => Math.abs(marks[b].value) - Math.abs(marks[a].value));
  for (const i of order.slice(0, small ? 5 : 12)) {
    if (Math.abs(marks[i].value) < span * 0.06) continue;
    const w = textWidth(marks[i].tag, 12);
    const up = marks[i].value > 0;
    const cx = Math.min(Math.max(pos[i][0], bleed + w / 2), width - bleed - w / 2);
    const cy = pos[i][1] + (up ? -10 : 19);
    const box = [cx - w / 2 - 4, cy - 12, cx + w / 2 + 4, cy + 3];
    const hits = placed.some((b) => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3])
      || pos.some(([px, py], j) => {
        if (j === i || px < box[0] || px > box[2]) return false;
        const [a, b] = [Math.min(py, y(0)) - r, Math.max(py, y(0)) + r];
        return a < box[3] && b > box[1];
      });
    if (hits) continue;
    placed.push(box);
    g.append(text(cx, cy, marks[i].tag, { class: 'lab', 'text-anchor': 'middle', fill: 'var(--ink2)' }));
  }
  months(g, x, from, to, height - 6, month, small ? 56 : 64);
  g.append(svg('rect', { x: 0, y: 0, width, height, fill: 'transparent' }));
  let on = null;
  const show = (i) => {
    if (on != null) nodes[on].classList.remove('on');
    on = i;
    g.classList.toggle('picking', i != null);
    if (i != null) { nodes[i].classList.add('on'); g.insertBefore(nodes[i], g.lastChild); }
    onmark?.(i);
  };
  track(g, (px, py) => {
    let best = null;
    let d = Infinity;
    pos.forEach(([a, b], i) => {
      const yy = Math.max(Math.min(py, Math.max(b, y(0))), Math.min(b, y(0)));
      const e = (a - px) ** 2 * 4 + (yy - py) ** 2 * 0.25;
      if (e < d) { d = e; best = i; }
    });
    return best;
  }, show);
  if (onpick) g.addEventListener('click', () => { if (on != null) onpick(on); });
  return g;
}

/** One stock's year: weekly closes, a filled dot where it was bought, a hollow one where it was sold. */
export function priceLine({ days, closes, marks, width, height, label, onpoint, small = true }) {
  const all = closes.filter((v) => v != null).concat(marks.map((m) => m.price));
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const pad = small ? 7 : 9;
  const t0 = ms(days[0]);
  const t1 = ms(days.at(-1));
  const x = (t) => pad + ((t - t0) / (t1 - t0 || 1)) * (width - pad * 2);
  const y = (v) => pad + ((hi - v) / (hi - lo || 1)) * (height - pad * 2);
  const g = frame(width, height, label, 'price');
  let d = '';
  let pen = false;
  const xy = [];
  closes.forEach((v, i) => {
    if (v == null) { pen = false; return; }
    const p = [x(ms(days[i])), y(v), i];
    xy.push(p);
    d += `${pen ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`;
    pen = true;
  });
  // No market price (an option, a delisted stock): the trades' own prices are all there is.
  if (!xy.length && marks.length > 1) d = marks.map((m, i) => `${i ? 'L' : 'M'}${x(ms(m.day)).toFixed(1)},${y(m.price).toFixed(1)}`).join('');
  g.append(svg('path', { d, fill: 'none', stroke: 'var(--taken)', 'stroke-width': small ? 1.5 : 1.75, 'stroke-linejoin': 'round' }));
  const most = Math.max(...marks.map((m) => m.value), 1);
  for (const m of marks) {
    g.append(svg('circle', {
      cx: x(ms(m.day)), cy: y(m.price), r: 3 + 2.5 * Math.sqrt(m.value / most),
      fill: m.buy ? 'var(--ink)' : 'var(--ground)', stroke: m.buy ? 'var(--ground)' : 'var(--ink)', 'stroke-width': m.buy ? 1 : 1.75,
    }));
  }
  if (onpoint && xy.length) {
    const rule = line(0, pad, 0, height - pad, { stroke: 'var(--ink3)', visibility: 'hidden' });
    g.append(rule, svg('rect', { x: 0, y: 0, width, height, fill: 'transparent' }));
    track(g, (px) => xy.reduce((a, b) => (Math.abs(b[0] - px) < Math.abs(a[0] - px) ? b : a)), (p) => {
      rule.setAttribute('visibility', p ? 'visible' : 'hidden');
      if (p) { rule.setAttribute('x1', p[0]); rule.setAttribute('x2', p[0]); }
      onpoint(p ? p[2] : null);
    });
  }
  return g;
}
