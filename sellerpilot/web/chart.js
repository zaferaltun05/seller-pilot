import { cash, h, num, state, t } from './ui.js';

const svg = (tag, props = {}, ...children) => {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(props)) node.setAttribute(k, v);
  node.append(...children);
  return node;
};

export function periodName(key, unit, long = false) {
  if (unit === 'year') return key;
  const date = new Date(`${unit === 'month' ? `${key}-01` : key}T00:00:00Z`);
  const shape = unit === 'month' ? { month: long ? 'long' : 'short', year: long ? 'numeric' : '2-digit' } : { day: 'numeric', month: 'short', ...(long && { year: 'numeric' }) };
  return new Intl.DateTimeFormat(state.lang, { ...shape, timeZone: 'UTC' }).format(date);
}

function ticks(low, high) {
  const rough = (high - low) / 4 || 1;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough);
  const out = [];
  for (let v = Math.floor(low / step) * step; v < high + step * 0.999; v += step) out.push(Math.round(v / step) * step);
  return out;
}

/** A bar whose free end is round and whose foot stands on the zero line. */
function bar(x, width, zero, end) {
  const r = Math.min(4, width / 2, Math.abs(end - zero));
  const s = end < zero ? 1 : -1;
  return `M${x} ${zero}V${end + s * r}Q${x} ${end} ${x + r} ${end}H${x + width - r}Q${x + width} ${end} ${x + width} ${end + s * r}V${zero}Z`;
}

const SERIES = ['revenue', 'profit'];

export function chart(periods, unit, code) {
  const box = h('div', { class: 'chart' });
  const tip = h('div', { class: 'tip', hidden: true });
  const legend = h('div', { class: 'legend' }, SERIES.map((s) => h('span', {}, h('i', { class: s }), t(`col.${s}`))));

  function draw() {
    const width = Math.max(320, box.clientWidth);
    const height = 260;
    const left = 58;
    const bottom = 26;
    const all = periods.flatMap((p) => SERIES.map((s) => Number(p[s])));
    const marks = ticks(Math.min(0, ...all), Math.max(0, ...all));
    const [low, high] = [marks[0], marks.at(-1)];
    const y = (v) => 10 + ((high - v) / (high - low || 1)) * (height - bottom - 14);
    const band = (width - left - 6) / periods.length;
    const thick = Math.max(1.5, Math.min(24, (band * 0.72 - 2) / 2));
    const short = new Intl.NumberFormat(state.lang, { notation: 'compact', maximumFractionDigits: 1 });
    const plot = svg('svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': t('chart.label') });
    for (const m of marks) plot.append(svg('line', { x1: left, x2: width, y1: y(m), y2: y(m), class: m === 0 ? 'zero' : 'grid' }), svg('text', { x: left - 8, y: y(m) + 4, 'text-anchor': 'end' }, short.format(m)));
    const every = Math.ceil(52 / band);
    periods.forEach((p, i) => {
      const middle = left + band * (i + 0.5);
      const group = svg('g', { class: 'band', tabindex: 0, role: 'img', 'aria-label': `${periodName(p.name, unit, true)}: ${SERIES.map((s) => `${t(`col.${s}`)} ${cash(p[s], code)}`).join(', ')}` });
      group.append(svg('rect', { x: left + band * i, y: 4, width: band, height: height - bottom - 4, class: 'hit' }));
      SERIES.forEach((s, n) => Number(p[s]) && group.append(svg('path', { d: bar(middle + (n ? 1 : -1 - thick), thick, y(0), y(Number(p[s]))), class: s })));
      if (i % every === 0) plot.append(svg('text', { x: middle, y: height - 6, 'text-anchor': 'middle' }, periodName(p.name, unit)));
      const show = () => {
        tip.replaceChildren(h('b', {}, periodName(p.name, unit, true)), ...SERIES.map((s) => h('div', {}, h('i', { class: s }), t(`col.${s}`), h('span', {}, num(p[s])))));
        tip.hidden = false;
        tip.style.left = `${Math.max(0, Math.min(width - tip.offsetWidth, middle - tip.offsetWidth / 2))}px`;
        tip.style.top = `${Math.max(0, y(Math.max(0, ...SERIES.map((s) => Number(p[s])))) - tip.offsetHeight - 8)}px`;
      };
      const hide = () => (tip.hidden = true);
      for (const [name, action] of [['pointerenter', show], ['focus', show], ['pointerleave', hide], ['blur', hide]]) group.addEventListener(name, action);
      plot.append(group);
    });
    box.replaceChildren(plot, tip);
  }
  let last = 0;
  new ResizeObserver(() => {
    if (box.clientWidth && box.clientWidth !== last) {
      last = box.clientWidth;
      draw();
    }
  }).observe(box);
  return h('div', {}, legend, box);
}
