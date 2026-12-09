// The statement's marks, drawn as SVG in the page's own colours (CSS variables), so the
// waterfall here reads exactly like the share image and the terminal.

import { svg, pctShort, s } from './ui.js';

const GAP = 18;
const GAP_HOLD = 44;

export const narrow = () => matchMedia('(max-width: 640px)').matches;

function textWidth(text, size) {
  let w = 0;
  for (const ch of text) w += /[\u2e80-\uffff]/.test(ch) ? size : size * 0.56;
  return w;
}

function niceStep(span, target) {
  const raw = span / Math.max(target, 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const n = raw / mag;
  return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * mag;
}

/**
 * steps: [{label, value, stamp?}] costs taken, positive numbers.
 * fmt: how a figure is written; sub: optional second line under each label.
 */
export function waterfall({ gross, steps, net, hold, labels, fmt = pctShort, sub = null, width = 840, rows = false }) {
  if (rows) return waterfallRows({ gross, steps, net, hold, labels, fmt, sub });
  const levels = [0, gross];
  let level = gross;
  for (const st of steps) { level -= st.value; levels.push(level); }
  const lo = Math.min(0, net, hold ?? 0, ...levels);
  const hi = Math.max(0, net, hold ?? 0, ...levels);
  const span = hi - lo || 1;

  const labelLines = sub ? 2 : 1;
  const top = 34;
  const plot = 250;
  const negRoom = lo < 0 ? 30 : 0;
  const base = top + plot;
  const height = base + negRoom + 22 + labelLines * 18 + 6;
  const y = (v) => top + ((hi - v) / span) * (plot - (lo < 0 ? 0 : 0));
  // Columns: before costs, one per cost, after costs (widest), then holding apart on the right.
  const units = [1, ...steps.map(() => 0.8), 1.45];
  const N = steps.length + 1;
  const withHold = hold != null;
  const unit = (width - GAP * N - (withHold ? GAP_HOLD : 0)) / (units.reduce((a, b) => a + b, 0) + (withHold ? 1 : 0));
  const xs = [];
  let x = 0;
  for (const u of units) { xs.push([x, u * unit]); x += u * unit + GAP; }
  if (withHold) xs.push([width - unit, unit]);

  const g = svg('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': labels.aria || '' });
  const zero = y(0);
  g.append(svg('line', { x1: 0, x2: xs[N][0] + xs[N][1], y1: zero, y2: zero, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));
  if (withHold) g.append(svg('line', { x1: xs[N + 1][0], x2: width, y1: zero, y2: zero, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));

  const rect = (i, a, b, fill) => {
    const [x0, w] = xs[i];
    const y0 = Math.min(y(a), y(b));
    const h = Math.max(Math.abs(y(a) - y(b)), 1.5);
    g.append(svg('rect', { x: x0, y: y0, width: w, height: h, fill }));
  };
  const figure = (i, a, b, text, size, fill, weight = 600) => {
    const [x0, w] = xs[i];
    const rises = b >= a;
    const yy = rises ? Math.min(y(a), y(b)) - 10 : Math.max(y(a), y(b)) + size + 4;
    g.append(svg('text', {
      x: x0 + w / 2, y: yy, 'text-anchor': 'middle', 'font-size': size, 'font-weight': weight, fill,
    }, text));
  };
  const connector = (i, v) => {
    const xa = xs[i][0] + xs[i][1];
    const xb = xs[i + 1][0];
    g.append(svg('line', { x1: xa, x2: xb, y1: y(v), y2: y(v), stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.7 }));
  };

  rect(0, 0, gross, 'var(--ghost)');
  figure(0, 0, gross, fmt(gross), 17, 'var(--ink2)');
  level = gross;
  steps.forEach((st, k) => {
    connector(k, level);
    rect(k + 1, level, level - st.value, st.stamp ? 'var(--stamp)' : 'var(--taken)');
    figure(k + 1, level, level - st.value, fmt(-st.value), 14, st.stamp ? 'var(--stamp)' : 'var(--ink2)', 500);
    level -= st.value;
  });
  connector(N - 1, level);
  rect(N, 0, net, 'var(--ink)');
  figure(N, 0, net, fmt(net), 26, 'var(--ink)', 700);
  if (withHold) {
    const dx = (xs[N][0] + xs[N][1] + xs[N + 1][0]) / 2;
    g.append(svg('line', { x1: dx, x2: dx, y1: top - 26, y2: base + negRoom, stroke: 'var(--ink3)', 'stroke-width': 1, 'stroke-dasharray': '1 4', 'stroke-linecap': 'round' }));
    rect(N + 1, 0, hold, 'var(--hold)');
    figure(N + 1, 0, hold, fmt(hold), 17, 'var(--ink2)');
  }

  const names = [labels.gross, ...steps.map((st) => st.label), labels.net, ...(withHold ? [labels.hold] : [])];
  const ly = base + negRoom + 26;
  names.forEach((name, i) => {
    const [x0, w] = xs[i];
    const isNet = i === N;
    const stamp = i > 0 && i < N && steps[i - 1].stamp;
    g.append(svg('text', {
      class: 'lab', x: x0 + w / 2, y: ly, 'text-anchor': 'middle', 'font-size': 13,
      'font-weight': isNet ? 600 : 400, fill: stamp ? 'var(--stamp)' : isNet ? 'var(--ink)' : 'var(--ink3)',
    }, name));
    if (sub && sub[i]) {
      g.append(svg('text', {
        x: x0 + w / 2, y: ly + 18, 'text-anchor': 'middle', 'font-size': 12, fill: 'var(--ink3)',
      }, sub[i]));
    }
  });
  return g;
}

/** The same statement as rows, for a phone: one line per step, read top to bottom. */
function waterfallRows({ gross, steps, net, hold, labels, fmt, sub }) {
  const W = 360;
  const R = sub ? 42 : 30;
  const SEP = 22;
  const N = steps.length + 1;
  const withHold = hold != null;
  const names = [labels.gross, ...steps.map((st) => st.label), labels.net, ...(withHold ? [labels.hold] : [])];
  const labelW = Math.ceil(Math.max(...names.map((n) => textWidth(n, 13)))) + 14;
  const shown = [gross, ...steps.map((st) => -st.value), net, ...(withHold ? [hold] : [])];
  const valueW = Math.max(74, ...shown.map((v, i) => Math.ceil(textWidth(fmt(v), i === N ? 17 : 14) * 0.9) + 10));
  const bx0 = labelW;
  const bx1 = W - valueW - 8;
  const levels = [0, gross];
  let level = gross;
  for (const st of steps) { level -= st.value; levels.push(level); }
  const lo = Math.min(0, net, hold ?? 0, ...levels);
  const hi = Math.max(0, net, hold ?? 0, ...levels);
  const x = (v) => bx0 + ((v - lo) / (hi - lo || 1)) * (bx1 - bx0);
  const rowTop = (i) => 6 + i * R + (i === N + 1 ? SEP : 0);
  const H = rowTop(withHold ? N + 1 : N) + R + 2;
  const g = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': labels.aria || '', class: 'rows' });
  g.append(svg('line', { x1: x(0), x2: x(0), y1: 2, y2: rowTop(N) + 22, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));
  if (withHold) {
    g.append(svg('line', { x1: x(0), x2: x(0), y1: rowTop(N + 1) - 2, y2: rowTop(N + 1) + 22, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));
    const sy = rowTop(N + 1) - SEP / 2 - 4;
    g.append(svg('line', { x1: 0, x2: W, y1: sy, y2: sy, stroke: 'var(--ink3)', 'stroke-width': 1, 'stroke-dasharray': '1 4', 'stroke-linecap': 'round' }));
  }

  const spans = [[0, gross]];
  level = gross;
  for (const st of steps) { spans.push([level, level - st.value]); level -= st.value; }
  spans.push([0, net]);
  if (withHold) spans.push([0, hold]);
  const fills = ['var(--ghost)', ...steps.map((st) => (st.stamp ? 'var(--stamp)' : 'var(--taken)')), 'var(--ink)', 'var(--hold)'];
  const values = [gross, ...steps.map((st) => -st.value), net, hold];
  spans.forEach(([a, b], i) => {
    const t = rowTop(i);
    const isNet = i === N;
    const stamp = i > 0 && i < N && steps[i - 1].stamp;
    const bh = isNet ? 16 : 12;
    const by = t + 9 - bh / 2;
    g.append(svg('rect', { x: Math.min(x(a), x(b)), y: by, width: Math.max(Math.abs(x(b) - x(a)), 1.5), height: bh, fill: fills[i] }));
    if (i > 0 && i < N) {
      g.append(svg('line', { x1: x(a), x2: x(a), y1: rowTop(i - 1) + 15, y2: by, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.7 }));
    }
    if (i === N) {
      g.append(svg('line', { x1: x(level), x2: x(level), y1: rowTop(N - 1) + 15, y2: by, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.7 }));
    }
    g.append(svg('text', {
      class: 'lab', x: 0, y: t + 14, 'font-size': 13, 'font-weight': isNet ? 600 : 400,
      fill: stamp ? 'var(--stamp)' : isNet ? 'var(--ink)' : 'var(--ink3)',
    }, names[i]));
    g.append(svg('text', {
      x: W, y: t + 14 + (isNet ? 1 : 0), 'text-anchor': 'end', 'font-size': isNet ? 17 : 14,
      'font-weight': isNet ? 700 : i === 0 || i === N + 1 ? 600 : 500,
      fill: stamp ? 'var(--stamp)' : isNet ? 'var(--ink)' : 'var(--ink2)',
    }, fmt(values[i])));
    if (sub && sub[i]) {
      g.append(svg('text', { x: W, y: t + 31, 'text-anchor': 'end', 'font-size': 11, fill: 'var(--ink3)' }, sub[i]));
    }
  });
  return g;
}

/** Weekly account: after costs, before costs and just holding, with the gap costs took. */
export function curves({ dates, net, gross, hold }, labels, readout, { small = false } = {}) {
  const W = small ? 360 : 840;
  const H = small ? 220 : 300;
  const right = small ? 4 : 132;
  const left = small ? 40 : 52;
  const fs = small ? 11 : 12;
  const pw = W - right - left;
  const all = [...net, ...gross, ...hold];
  let lo = Math.min(0, ...all);
  let hi = Math.max(0, ...all);
  const step = niceStep(hi - lo || 1, 4);
  lo = Math.floor(lo / step) * step;
  hi = Math.ceil(hi / step) * step;
  const n = dates.length;
  const x = (i) => left + (n > 1 ? (i / (n - 1)) * pw : 0);
  const y = (v) => 12 + ((hi - v) / (hi - lo || 1)) * (H - 44);
  const path = (vals) => vals.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join('');

  const g = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': labels.aria || '' });
  for (let v = lo; v <= hi + step / 2; v += step) {
    const yy = y(v);
    g.append(svg('line', {
      x1: left, x2: left + pw, y1: yy, y2: yy, stroke: 'var(--ghost)', 'stroke-width': 1,
      opacity: Math.abs(v) < step / 2 ? 1 : 0.55,
    }));
    g.append(svg('text', { x: 0, y: yy + 4, 'font-size': fs, fill: 'var(--ink3)' }, pctShort(v)));
  }
  let lastYear = null;
  const years = [];
  dates.forEach((d, i) => {
    const yr = d.slice(0, 4);
    if (yr !== lastYear) { years.push([yr, i]); lastYear = yr; }
  });
  // Every year that has room; a label never crowds the one before it.
  const gap = small ? 44 : 52;
  let lastX = -Infinity;
  years.forEach(([yr, i], k) => {
    if (k === 0 && i > 0) return;
    const xx = x(i);
    if (xx - lastX < gap) return;
    if (k === 0 && years[1] && x(years[1][1]) - xx < gap) return;
    lastX = xx;
    g.append(svg('text', { x: xx, y: H - 6, 'text-anchor': k === 0 ? 'start' : 'middle', 'font-size': fs, fill: 'var(--ink3)' }, yr));
  });

  const band = `${path(gross)}${[...net].reverse().map((v, k) => `L${x(n - 1 - k).toFixed(1)},${y(v).toFixed(1)}`).join('')}Z`;
  g.append(svg('path', { d: band, fill: 'var(--taken)', opacity: 0.22 }));
  g.append(svg('path', { d: path(hold), fill: 'none', stroke: 'var(--hold)', 'stroke-width': 1.6, 'stroke-linejoin': 'round' }));
  g.append(svg('path', { d: path(gross), fill: 'none', stroke: 'var(--taken)', 'stroke-width': 1.2, 'stroke-linejoin': 'round' }));
  g.append(svg('path', { d: path(net), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 2, 'stroke-linejoin': 'round' }));

  const ends = [
    { text: `${labels.net} ${pctShort(net[n - 1])}`, v: net[n - 1], fill: 'var(--ink)', weight: 600 },
    { text: `${labels.gross} ${pctShort(gross[n - 1])}`, v: gross[n - 1], fill: 'var(--ink3)', weight: 400 },
    { text: `${labels.hold} ${pctShort(hold[n - 1])}`, v: hold[n - 1], fill: 'var(--ink3)', weight: 400 },
  ].map((e) => ({ ...e, y: y(e.v) })).sort((a, b) => a.y - b.y);
  for (let k = 1; k < ends.length; k++) ends[k].y = Math.max(ends[k].y, ends[k - 1].y + 18);
  for (const e of small ? [] : ends) {
    g.append(svg('text', { class: 'lab', x: left + pw + 12, y: e.y + 4, 'font-size': 13, 'font-weight': e.weight, fill: e.fill }, e.text));
  }

  // The deepest fall, peak to trough, marked where it happened.
  let peak = 0;
  let worst = { dd: 0, from: 0, to: 0 };
  for (let i = 1; i < n; i++) {
    if (1 + net[i] > 1 + net[peak]) peak = i;
    const dd = (1 + net[i]) / (1 + net[peak]) - 1;
    if (dd < worst.dd) worst = { dd, from: peak, to: i };
  }
  if (worst.dd < -0.02) {
    const yPeak = y(net[worst.from]);
    const yLow = y(net[worst.to]);
    const dotted = { stroke: 'var(--ink3)', 'stroke-width': 1, 'stroke-dasharray': '1 3', 'stroke-linecap': 'round' };
    g.append(svg('line', { x1: x(worst.from), x2: x(worst.to), y1: yPeak, y2: yPeak, ...dotted }));
    g.append(svg('line', { x1: x(worst.to), x2: x(worst.to), y1: yPeak, y2: yLow, ...dotted }));
    g.append(svg('circle', { cx: x(worst.from), cy: yPeak, r: 3, fill: 'var(--ground)', stroke: 'var(--ink)', 'stroke-width': 1.5 }));
    g.append(svg('circle', { cx: x(worst.to), cy: yLow, r: 3, fill: 'var(--ink)' }));
  }

  const rule = svg('line', { y1: 12, y2: H - 32, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0 });
  const dot = svg('circle', { r: 3.5, fill: 'var(--ink)', opacity: 0 });
  g.append(rule, dot);
  const hit = svg('rect', { x: left, y: 0, width: pw, height: H - 30, fill: 'transparent' });
  const show = (ev) => {
    const box = g.getBoundingClientRect();
    const px = ((ev.clientX - box.left) / box.width) * W - left;
    const i = Math.max(0, Math.min(n - 1, Math.round((px / pw) * (n - 1))));
    rule.setAttribute('x1', x(i)); rule.setAttribute('x2', x(i)); rule.setAttribute('opacity', 0.6);
    dot.setAttribute('cx', x(i)); dot.setAttribute('cy', y(net[i])); dot.setAttribute('opacity', 1);
    readout(dates[i], net[i], gross[i], hold[i]);
  };
  hit.addEventListener('pointermove', show);
  hit.addEventListener('pointerleave', () => { rule.setAttribute('opacity', 0); dot.setAttribute('opacity', 0); readout(null); });
  g.append(hit);
  return g;
}

/** Each calendar year: the strategy after costs beside just holding. */
export function years(rows, partial, { small = false } = {}) {
  const W = small ? 360 : 840;
  const H = small ? 190 : 210;
  const fs = small ? 10 : 12;
  const lo = Math.min(0, ...rows.flatMap((r) => [r.strategy, r.hold]));
  const hi = Math.max(0, ...rows.flatMap((r) => [r.strategy, r.hold]));
  const top = 22;
  const plot = H - 64;
  const y = (v) => top + ((hi - v) / (hi - lo || 1)) * plot;
  const slot = W / rows.length;
  const bw = Math.min(16, slot * (small ? 0.3 : 0.26));
  const g = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img' });
  g.append(svg('line', { x1: 0, x2: W, y1: y(0), y2: y(0), stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));
  rows.forEach((r, i) => {
    const cx = slot * i + slot / 2;
    const part = partial.includes(r.year);
    const bar = (v, x0, fill) => {
      const y0 = Math.min(y(0), y(v));
      g.append(svg('rect', { x: x0, y: y0, width: bw, height: Math.max(Math.abs(y(v) - y(0)), 1), fill, opacity: part ? 0.42 : 1 }));
    };
    bar(r.strategy, cx - bw - 1.5, 'var(--ink)');
    bar(r.hold, cx + 1.5, 'var(--hold)');
    const up = r.strategy >= 0;
    g.append(svg('text', {
      x: cx - bw / 2 - 1.5, y: up ? y(r.strategy) - 6 : y(r.strategy) + 15, 'text-anchor': 'middle',
      'font-size': fs, fill: part ? 'var(--ink3)' : 'var(--ink2)',
    }, pctShort(r.strategy)));
    const label = small && rows.length > 6 ? `’${String(r.year).slice(2)}` : String(r.year);
    g.append(svg('text', { x: cx, y: H - 8, 'text-anchor': 'middle', 'font-size': fs + (small ? 1 : 0), fill: 'var(--ink3)' }, label));
  });
  return g;
}

/** One row's marks in the multi-stock ranking, on a scale shared by every row. */
export function minibar(row, lo, hi) {
  const W = 300;
  const x = (v) => ((v - lo) / (hi - lo || 1)) * W;
  const g = svg('svg', { viewBox: `0 0 ${W} 14`, preserveAspectRatio: 'none' });
  const span = (a, b, yy, h, fill) => g.append(svg('rect', { x: Math.min(x(a), x(b)), y: yy, width: Math.max(Math.abs(x(b) - x(a)), 1), height: h, fill }));
  g.append(svg('line', { x1: x(0), x2: x(0), y1: -3, y2: 17, stroke: 'var(--ink3)', 'stroke-width': 1, opacity: 0.6 }));
  span(0, row.gross, 0, 14, 'var(--ghost)');
  span(0, row.net, 4, 6, 'var(--ink)');
  g.append(svg('rect', { x: x(row.hold) - 1, y: -2, width: 2, height: 18, fill: 'var(--ink3)' }));
  return g;
}

export function costSteps(costs, L) {
  const other = Math.max((costs.statutory || 0) - (costs.stamp_duty || 0), 0);
  return [
    { key: 'stamp', label: L.stamp, value: costs.stamp_duty || 0, stamp: true },
    { key: 'other', label: L.other, value: other },
    { key: 'broker', label: L.broker, value: costs.broker || 0 },
    { key: 'slippage', label: L.slippage, value: costs.slippage || 0 },
  ];
}

export const holdNote = () => s('v.partial');
