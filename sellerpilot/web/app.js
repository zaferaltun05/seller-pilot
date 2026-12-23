import { Problem, ask, button, cash, count, day, dialog, field, form, get, h, input, num, panel, percent, post, problem, profit, query, run, state, t, table, toast, today, upload, values } from './ui.js';
import { chart, periodName } from './chart.js';

const COSTS = ['goods', 'shipping', 'fee', 'tax', 'customs', 'ads'];
const PROBLEMS = ['missingCost', 'missingRate', 'missingRule'];
const VIEWS = { overview, orders, products, import: importing, rules, simulator, reports };
const filter = { shop: '', from: '', to: '' };
const list = { q: '', problem: '', page: 0 };
let view = 'overview';
let turn = 0;
const main = document.getElementById('main');

// ---- frame -------------------------------------------------------------------------------------------

async function load() {
  state.data = await get('state');
}
/** Reads the ledger again and draws the page. An older, slower answer never replaces a newer one. */
async function refresh({ keep = false } = {}) {
  const mine = ++turn;
  await load();
  const page = await VIEWS[view]();
  if (mine !== turn) return;
  const place = scrollY;
  main.replaceChildren(...page);
  if (keep) scrollTo(0, place);
}
async function go(name) {
  view = name;
  frame();
  await refresh();
  scrollTo(0, 0);
  main.focus({ preventScroll: true });
}
const saved = async (text = t('saved')) => {
  await refresh({ keep: true });
  toast(text);
};

function frame() {
  const { theme } = state.data.settings;
  document.documentElement.lang = state.lang;
  document.documentElement.dataset.theme = theme === 'auto' ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : theme;
  document.title = `${t(`nav.${view}`)} – SellerPilot`;
  document.getElementById('tagline').textContent = t('tagline');
  const nav = document.getElementById('nav');
  nav.setAttribute('aria-label', t('nav'));
  nav.replaceChildren(...Object.keys(VIEWS).map((name) => h('button', { type: 'button', 'aria-current': name === view ? 'page' : null, 'data-view': name, onclick: run(() => go(name)) }, t(`nav.${name}`))));
  document.getElementById('language').textContent = state.lang === 'tr' ? 'English' : 'Türkçe';
  document.getElementById('theme').textContent = `${t('theme')}: ${t(`theme.${theme}`)}`;
}
async function speak(lang) {
  state.lang = lang;
  state.words = await (await fetch(`/locales/${lang}.json`)).json();
}
document.getElementById('language').onclick = run(async () => {
  await speak(state.lang === 'tr' ? 'en' : 'tr');
  await post('settings', { language: state.lang });
  await refresh();
  frame();
});
document.getElementById('theme').onclick = run(async () => {
  const order = ['auto', 'light', 'dark'];
  const theme = order[(order.indexOf(state.data.settings.theme) + 1) % 3];
  await post('settings', { theme });
  state.data.settings.theme = theme;
  frame();
});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => state.data && frame());

const shopOptions = (all) => [...(all ? [['', t('filter.allShops')]] : []), ...state.data.shops.map((s) => [s.name, s.name])];

function filters() {
  if (filter.shop && !state.data.shops.some((s) => s.name === filter.shop)) filter.shop = '';
  const change = (name) => run(async (event) => {
    // While a year is being typed, the date is not ready yet.
    if (name !== 'shop' && event.target.value && !(event.target.value >= '1990' && event.target.value < '2101')) return;
    filter[name] = event.target.value;
    list.page = 0;
    await refresh({ keep: true });
  });
  const one = (props, name) => {
    const box = input(props);
    box.querySelector('input, select').addEventListener('change', change(name));
    return box;
  };
  return h('div', { class: 'filters' },
    one({ name: 'shop', label: t('col.shop'), type: 'select', options: shopOptions(true), value: filter.shop }, 'shop'),
    one({ name: 'from', label: t('filter.from'), type: 'date', value: filter.from }, 'from'),
    one({ name: 'to', label: t('filter.to'), type: 'date', value: filter.to }, 'to'),
    (filter.shop || filter.from || filter.to) && button(t('filter.clear'), async () => {
      Object.assign(filter, { shop: '', from: '', to: '' });
      await refresh();
    }));
}
const heading = (tools) => h('div', { class: 'head' }, h('h1', {}, t(`nav.${view}`)), tools);

function guide() {
  const step = (key, action) => h('li', {}, h('p', {}, h('b', {}, t(`guide.${key}`)), h('br'), t(`guide.${key}Text`)), action);
  return h('section', { class: 'panel' }, h('h2', {}, t('guide.title')), h('p', {}, t('guide.text')),
    h('ol', { class: 'steps' },
      step('shop', button(t('shop.add'), () => editShop(), 'primary')),
      step('orders', button(t('nav.import'), () => go('import'))),
      step('costs', button(t('nav.rules'), () => go('rules')))),
    h('div', { class: 'note' }, t('sample.offer'), button(t('sample.load'), async () => {
      await post('sample');
      await saved(t('sample.done'));
    })));
}

// ---- overview ----------------------------------------------------------------------------------------

async function overview() {
  const { empty, settings, products: items } = state.data;
  if (empty) return [heading(), guide()];
  const data = await get('overview', filter);
  const { total, currency: code } = data;
  const costs = COSTS.map((c) => [c, total[c]]);
  const kpi = (label, value) => h('div', { class: 'kpi' }, label, h('strong', {}, value));
  const spent = ['revenue', 'refund', 'profit'].map((k) => Number(total[k]));
  const out = [
    heading(filters()),
    settings.sample && h('div', { class: 'note' }, t('sample.banner'), button(t('sample.clear'), clearAll)),
    ...PROBLEMS.filter((p) => data.problems[p]).map((p) => h('div', { class: 'note warn' }, h('span', {}, h('b', {}, t(`problem.${p}`)), ` (${count(data.problems[p])}) – `, t(`problem.${p}Text`)), button(t('problem.show'), () => {
      Object.assign(list, { problem: p, q: '', page: 0 });
      return go('orders');
    }))),
    h('div', { class: 'kpis' },
      kpi(t('col.revenue'), cash(total.revenue, code)),
      kpi(t('kpi.costs'), cash((spent[0] - spent[1] - spent[2]).toFixed(2), code)),
      kpi(t('col.profit'), profit(total.profit, code)),
      kpi(t('kpi.margin'), percent(total.margin)),
      kpi(t('col.orders'), count(total.orders))),
  ];
  if (!total.orders) return [...out, h('section', { class: 'panel' }, h('p', {}, t('overview.none')), h('div', { class: 'toolbar' }, button(t('order.add'), () => editOrder()), button(t('nav.import'), () => go('import'))))];

  const money = (name) => [t(`col.${name}`), (r) => num(r[name]), 'num'];
  const gain = [t('col.profit'), (r) => profit(r.profit), 'num'];
  const low = items.filter((p) => p.low);
  out.push(
    panel(t('chart.title', { currency: code }), null, chart(data.periods, data.unit, code),
      h('details', {}, h('summary', {}, t('chart.table')), table([[t('report.period'), (r) => periodName(r.name, data.unit, true)], [t('col.orders'), (r) => count(r.orders), 'num'], money('revenue'), money('refund'), ...COSTS.map(money), gain], data.periods,
        { caption: t('chart.table'), foot: [t('report.total'), count(total.orders), num(total.revenue), num(total.refund), ...COSTS.map((c) => num(total[c])), profit(total.profit)] }))),
    h('div', { class: 'two' },
      panel(t('overview.statement', { currency: code }), null, h('table', { class: 'statement' }, h('tbody', {},
        h('tr', {}, h('td', {}, t('col.revenue')), h('td', {}, num(total.revenue))),
        h('tr', {}, h('td', {}, t('col.refund')), h('td', {}, num(-total.refund))),
        costs.map(([c, v]) => h('tr', {}, h('td', {}, t(`col.${c}`)), h('td', {}, num(-v))))),
      h('tfoot', {}, h('tr', {}, h('td', {}, t('col.profit')), h('td', {}, profit(total.profit))))),
      h('p', { class: 'muted' }, t('overview.counted', { cancelled: count(data.cancelled), excluded: count(data.excluded) }))),
      panel(t('overview.products'), null, table([[t('col.title'), (r) => r.title, 'wrap'], [t('col.quantity'), (r) => count(r.quantity), 'num'], money('revenue'), gain], best(data.products), { caption: t('overview.products') }),
        data.products.length > 10 && h('p', { class: 'muted' }, t('overview.some', { n: count(data.products.length) }))),
      data.shops.length > 1 && panel(t('report.byShop'), null, table([[t('col.shop'), (r) => r.name, 'wrap'], [t('col.orders'), (r) => count(r.orders), 'num'], money('revenue'), gain], data.shops, { caption: t('report.byShop') })),
      low.length > 0 && panel(t('overview.low'), button(t('nav.products'), () => go('products')), table([[t('col.title'), (p) => p.title, 'wrap'], [t('col.stock'), (p) => count(p.stock), 'num']], low.slice(0, 10), { caption: t('overview.low') })),
      data.rates.length > 0 && panel(t('report.rates'), null, rateTable(data.rates))));
  return out.filter(Boolean);
}
// With many products: the five best and the five worst.
const best = (rows) => (rows.length > 10 ? [...rows.slice(0, 5), ...rows.slice(-5)] : rows);
const rateTable = (rates) => table([[t('report.pair'), (r) => r.pair], [t('col.date'), (r) => day(r.date)], [t('col.rate'), (r) => num(r.rate, 0), 'num'], [t('col.orders'), (r) => count(r.orders), 'num']], rates, { caption: t('report.rates') });

// ---- orders ------------------------------------------------------------------------------------------

async function orders() {
  if (!state.data.shops.length) return [heading(), guide()];
  const data = await get('orders', { ...filter, ...list });
  let wait;
  const search = input({ name: 'q', label: t('orders.search'), value: list.q, on: (event) => {
    clearTimeout(wait);
    const text = event.target.value;
    wait = setTimeout(run(async () => {
      Object.assign(list, { q: text, page: 0 });
      await refresh({ keep: true });
      const box = main.querySelector('[name=q]');
      box?.focus();
      box?.setSelectionRange(text.length, text.length);
    }), 350);
  } });
  const kind = input({ name: 'problem', label: t('orders.show'), type: 'select', value: list.problem, options: [['', t('orders.all')], ['loss', t('orders.loss')], ['cancelled', t('state.cancelled')], ...PROBLEMS.map((p) => [p, t(`problem.${p}`)])] });
  kind.querySelector('select').addEventListener('change', run(async (event) => {
    Object.assign(list, { problem: event.target.value, page: 0 });
    await refresh({ keep: true });
  }));
  const page = (step) => run(async () => {
    list.page = data.page + step;
    await refresh();
  });
  const bar = filters();
  bar.prepend(search, kind);
  return [
    h('div', { class: 'head' }, h('h1', {}, t('nav.orders')), h('div', { class: 'toolbar' }, button(t('order.add'), () => editOrder(), 'primary'))),
    bar,
    h('section', { class: 'panel' },
      table([
        [t('col.number'), (o) => h('button', { type: 'button', class: 'link', onclick: () => showOrder(o) }, o.number), 'wrap'],
        [t('col.date'), (o) => day(o.date)],
        [t('col.shop'), (o) => o.shop, 'wrap'],
        [t('col.products'), (o) => o.lines.map((l) => `${l.quantity} × ${l.title}`).join(', '), 'wrap'],
        [t('col.revenue'), (o) => cash(o.figures.revenue, o.currency), 'num'],
        [t('col.profit'), (o) => (o.cancelled ? '–' : profit(o.figures.profit, o.currency)), 'num'],
        [t('col.state'), badges],
      ], data.orders, { empty: t('orders.none'), caption: t('nav.orders') }),
      h('div', { class: 'actions' }, h('span', { class: 'muted' }, t('orders.count', { n: count(data.count), page: count(data.page + 1), pages: count(Math.max(1, data.pages)) })),
        h('button', { type: 'button', class: 'btn small', disabled: data.page === 0, onclick: page(-1) }, t('previous')),
        h('button', { type: 'button', class: 'btn small', disabled: data.page + 1 >= data.pages, onclick: page(1) }, t('next')))),
  ];
}
const badges = (o) => [o.cancelled && h('span', { class: 'badge calm' }, t('state.cancelled')), Number(o.refund) > 0 && h('span', { class: 'badge calm' }, t('state.refunded')), ...o.problems.map((p) => h('span', { class: 'badge' }, t(`problem.${p}`)))];

/** Every number of the profit with the way it was found. */
function showOrder(o) {
  const f = o.figures;
  const items = o.lines.reduce((sum, l) => sum + Number(l.amount), 0).toFixed(2);
  const base = (Number(f.revenue) - Number(f.refund)).toFixed(2);
  const row = (name, value, how) => h('tr', {}, h('td', {}, t(`col.${name}`), how && h('small', {}, how)), h('td', {}, value));
  const minus = (v) => num(-v);
  const fee = t('how.fee', { revenue: num(f.revenue), percent: percent(o.rule.percent), fixed: num(o.rule.fixed) }) + (Number(o.rule.minimum) ? t('how.minimum', { minimum: num(o.rule.minimum) }) : '') + (Number(o.fee_returned) ? t('how.returned', { returned: num(o.fee_returned) }) : '');
  const box = dialog(`${o.shop} · ${o.number}`, h('div', {},
    h('p', { class: 'muted' }, `${day(o.date)} · ${o.currency} `, badges(o)),
    table([[t('col.title'), (l) => l.title, 'wrap'], [t('col.sku'), (l) => l.sku, 'wrap'], [t('col.quantity'), (l) => count(l.quantity), 'num'], [t('col.returned'), (l) => count(l.returned), 'num'], [t('col.amount'), (l) => num(l.amount), 'num'], [t('col.goods'), (l) => num(l.goods), 'num']], o.lines, { caption: t('col.products') }),
    o.cancelled ? h('p', {}, t('order.cancelledText')) : h('table', { class: 'statement' }, h('tbody', {},
      row('revenue', num(f.revenue), t('how.revenue', { items: num(items), discount: num(o.discount), shipping: num(o.shipping_charged) })),
      row('refund', minus(f.refund)),
      row('goods', minus(f.goods), t('how.goods')),
      row('shipping', minus(f.shipping), o.shipping_cost == null ? t('how.shipping') : t('how.shippingOwn')),
      row('fee', minus(f.fee), fee),
      row('tax', minus(f.tax), t('how.percent', { amount: num(base), percent: percent(o.rule.tax_percent) })),
      row('customs', minus(f.customs), t('how.percent', { amount: num(f.goods), percent: percent(o.rule.customs_percent) })),
      row('ads', minus(f.ads), t('how.ads', { own: num(o.ads), shared: num(o.shared_ads) }))),
    h('tfoot', {}, h('tr', {}, h('td', {}, t('col.profit')), h('td', {}, profit(f.profit, o.currency))),
      o.base && o.currency !== state.data.settings.currency && h('tr', {}, h('td', {}, t('how.base', { rates: o.rates.map((r) => `${r[0]} ${num(r[2], 0)} (${day(r[1])})`).join(', ') })), h('td', {}, profit(o.base.profit, state.data.settings.currency))))),
    o.problems.map((p) => h('p', { class: 'alert' }, t(`problem.${p}Text`))),
    o.note && h('p', {}, h('b', {}, `${t('col.note')}: `), o.note),
    h('div', { class: 'actions' },
      button(t('delete'), async () => {
        if (!(await ask(t('order.deleteAsk', { number: o.number }), t('delete')))) return;
        await post('order/delete', { id: o.id });
        box.close();
        await saved(t('deleted'));
      }, 'danger'),
      button(t('edit'), () => { box.close(); editOrder(o); }, 'primary'))), { wide: true });
}

function editOrder(o) {
  const { shops, products: items } = state.data;
  if (!shops.length) return editShop();
  if (!items.length) {
    toast(t('order.needProduct'), true);
    return editProduct();
  }
  const lines = h('div', { class: 'lines' });
  const options = h('datalist', { id: 'skus' }, items.slice(0, 2000).map((p) => h('option', { value: p.sku }, p.title)));
  const addLine = (line = { sku: '', quantity: 1, amount: '', returned: 0 }) => {
    let typed = Boolean(line.amount);
    const suggest = () => {
      const [sku, quantity, amount] = row.querySelectorAll('input');
      const product = items.find((p) => p.sku.toLowerCase() === sku.value.trim().toLowerCase());
      const same = product?.currency === (box.querySelector('[name=currency]').value.trim().toUpperCase() || shops.find((s) => s.name === box.querySelector('[name=shop]').value).currency);
      if (!typed && same && /^\d+$/.test(quantity.value)) amount.value = field((Number(product.price) * quantity.value).toFixed(2));
    };
    const row = h('div', { class: 'line' },
      input({ label: t('col.sku'), value: line.sku, list: 'skus', on: suggest }),
      input({ label: t('col.quantity'), type: 'number', value: line.quantity, on: suggest }),
      input({ label: t('col.amount'), type: 'money', value: line.amount, on: () => (typed = true) }),
      input({ label: t('col.returned'), type: 'number', value: line.returned }),
      h('button', { type: 'button', class: 'btn', 'aria-label': t('order.removeLine'), title: t('order.removeLine'), onclick: () => { row.remove(); if (!lines.children.length) addLine(); } }, '✕'));
    lines.append(row);
    return row;
  };
  const next = o ?? { shop: filter.shop || shops[0].name, date: today(), currency: '' };
  const money = (name, hint) => ({ name, label: t(`order.${name}`), type: 'money', value: next[name] ?? '', hint });
  const box = form(t(o ? 'order.edit' : 'order.add'), [
    { name: 'shop', label: t('col.shop'), type: 'select', options: shopOptions(), value: next.shop },
    { name: 'number', label: t('col.number'), value: next.number ?? '' },
    { name: 'date', label: t('col.date'), type: 'date', value: next.date },
    { name: 'currency', label: t('col.currency'), value: next.currency, hint: t('order.currencyHint') },
  ], async (data) => {
    data.lines = [...lines.children].map((row) => {
      const [sku, quantity, amount, returned] = [...row.querySelectorAll('input')].map((e) => e.value);
      return { sku, quantity, amount, returned };
    }).filter((l, i, all) => l.sku.trim() || all.length === 1);
    await post('order', { ...data, id: o?.id });
    await saved();
  }, { wide: true, extra: h('div', {}, options, h('h3', {}, t('col.products')), lines, button(t('order.addLine'), () => addLine().querySelector('input').focus(), 'small'),
    h('div', { class: 'fields' }, [money('discount'), money('shipping_charged'), money('shipping_cost', t('order.shippingHint')), money('ads', t('order.adsHint')), money('refund'), money('fee_returned', t('order.feeHint'))].map(input),
      input({ name: 'note', label: t('col.note'), type: 'area', value: next.note ?? '' }), input({ name: 'cancelled', label: t('order.cancelled'), type: 'check', value: next.cancelled }))) });
  (o?.lines ?? [undefined]).forEach((l) => addLine(l));
}

// ---- products ----------------------------------------------------------------------------------------

let productSearch = '';
async function products() {
  const body = h('div');
  const draw = () => {
    const word = productSearch.trim().toLowerCase();
    const found = state.data.products.filter((p) => p.sku.toLowerCase().includes(word) || p.title.toLowerCase().includes(word));
    body.replaceChildren(table([
      [t('col.sku'), (p) => p.sku, 'wrap'],
      [t('col.title'), (p) => p.title, 'wrap'],
      [t('col.stock'), (p) => (p.track_stock ? [p.low && h('span', { class: 'badge' }, t(p.stock < 0 ? 'stock.negative' : 'stock.low')), count(p.stock)] : h('span', { class: 'muted' }, t('stock.off'))), 'num'],
      [t('product.price'), (p) => cash(p.price, p.currency), 'num'],
      [t('product.goods'), (p) => (p.cost ? cash(p.cost.goods, p.currency) : h('span', { class: 'badge' }, t('problem.missingCost'))), 'num'],
      [t('product.shipping'), (p) => (p.cost ? cash(p.cost.shipping, p.currency) : '–'), 'num'],
      [t('actions'), (p) => h('div', { class: 'toolbar' }, button(t('edit'), () => editProduct(p), 'small'), button(t('product.costs'), () => showCosts(p), 'small'), button(t('col.stock'), () => showStock(p), 'small'))],
    ], found.slice(0, 200), { empty: t('products.none'), caption: t('nav.products') }), found.length > 200 ? h('p', { class: 'muted' }, t('products.some', { n: count(found.length) })) : '');
  };
  draw();
  return [
    h('div', { class: 'head' }, h('h1', {}, t('nav.products')), button(t('product.add'), () => editProduct(), 'primary')),
    h('section', { class: 'panel' }, h('div', { class: 'filters' }, input({ name: 'search', label: t('products.search'), value: productSearch, on: (e) => { productSearch = e.target.value; draw(); } })), h('br'), body),
    h('p', { class: 'muted' }, t('products.stockText')),
  ];
}
function editProduct(p) {
  const box = form(t(p ? 'product.edit' : 'product.add'), [
    { name: 'sku', label: t('col.sku'), value: p?.sku },
    { name: 'title', label: t('col.title'), value: p?.title },
    { name: 'currency', label: t('product.currency'), value: p?.currency ?? state.data.settings.currency },
    { name: 'price', label: t('product.price'), type: 'money', value: p?.price },
    ...(p ? [] : [{ name: 'goods', label: t('product.goods'), type: 'money' }, { name: 'shipping', label: t('product.shipping'), type: 'money' }, { name: 'stock', label: t('product.stock'), type: 'number' }]),
    { name: 'low_stock', label: t('product.low'), type: 'number', value: p?.low_stock ?? 0 },
    { name: 'track_stock', label: t('product.track'), type: 'check', value: p?.track_stock ?? true },
  ], async (data) => {
    await post('product', { ...data, old: p?.sku });
    await saved();
  }, { extra: p && h('p', {}, button(t('product.delete'), async () => {
    if (!(await ask(t('product.deleteAsk', { name: p.title }), t('delete')))) return;
    await post('product/delete', { sku: p.sku });
    box.close();
    await saved(t('deleted'));
  }, 'danger small')) });
}
function showCosts(p) {
  const box = form(`${t('product.costs')}: ${p.title}`, [
    { name: 'valid_from', label: t('col.validFrom'), type: 'date', value: p.costs.length ? today() : '', hint: t('rule.fromHint') },
    { name: 'goods', label: t('product.goods'), type: 'money', value: p.cost?.goods },
    { name: 'shipping', label: t('product.shipping'), type: 'money', value: p.cost?.shipping },
  ], async (data) => {
    if (!data.goods.trim()) throw new Problem('missingField', 'goods');
    await post('product', { ...p, costs: undefined, cost: undefined, stock: undefined, old: p.sku, ...data });
    await saved();
  }, { extra: h('div', {}, h('p', { class: 'muted' }, t('product.costsText')), table([[t('col.validFrom'), (c) => since(c.valid_from)], [t('product.goods'), (c) => cash(c.goods, p.currency), 'num'], [t('product.shipping'), (c) => cash(c.shipping, p.currency), 'num'], [t('actions'), (c) => button(t('delete'), async () => {
    if (!(await ask(t('entry.deleteAsk'), t('delete')))) return;
    await post('cost/delete', { sku: p.sku, valid_from: c.valid_from });
    box.close();
    await saved(t('deleted'));
  }, 'small')]], p.costs, { caption: t('product.costs') })) });
}
const since = (date) => (date === '1990-01-01' ? t('fromStart') : day(date));
async function showStock(p) {
  const history = await get('stock', { sku: p.sku });
  form(`${t('col.stock')}: ${p.title} (${count(p.stock)})`, [
    { name: 'change', label: t('stock.change'), type: 'number', hint: t('stock.changeHint') },
    { name: 'date', label: t('col.date'), type: 'date', value: today() },
    { name: 'reason', label: t('stock.reason') },
  ], async (data) => {
    await post('stock', { ...data, sku: p.sku });
    await saved();
  }, { extra: h('div', {}, h('br'), table([[t('col.date'), (m) => day(m.date)], [t('stock.change'), (m) => (m.change > 0 ? '+' : '') + count(m.change), 'num'], [t('stock.reason'), (m) => (m.reason === 'order' ? `${t('stock.order')} ${m.number}` : m.reason === 'start' ? t('stock.start') : m.reason), 'wrap']], history, { caption: t('col.stock') })) });
}

// ---- import ------------------------------------------------------------------------------------------

const FIELDS = ['number', 'date', 'sku', 'title', 'quantity', 'unit_price', 'amount', 'discount', 'shipping_charged', 'refund', 'currency', 'status'];
async function importing() {
  const { shops, imports, settings } = state.data;
  const result = h('div', { role: 'region', 'aria-label': t('import.preview') });
  const file = h('input', { type: 'file', id: 'file', accept: '.csv,.txt,.tsv,.xlsx,.xlsm' });
  const target = h('div', { class: 'fields' });
  const draw = (chosen) => {
    const known = shops.find((s) => s.name === chosen);
    const select = input({ name: 'shop', label: t('import.shop'), type: 'select', options: [...shopOptions(), ['', t('import.newShop')]], value: known ? chosen : '' });
    select.querySelector('select').addEventListener('change', (e) => { draw(e.target.value); changed(); });
    target.replaceChildren(select, ...(known ? [] : [input({ name: 'name', label: t('shop.name'), value: shops.length ? '' : 'Etsy' }), input({ name: 'currency', label: t('import.currency'), value: settings.currency, hint: t('import.currencyHint') })]));
    if (!known) target.querySelectorAll('input').forEach((e) => e.addEventListener('change', changed));
  };
  let options = {};
  let asked = 0;
  const send = (save) => {
    const name = target.querySelector('[name=shop]').value;
    return upload('import', { name: file.files[0].name, shop: name || target.querySelector('[name=name]').value, currency: name ? shops.find((s) => s.name === name).currency : target.querySelector('[name=currency]').value, options: JSON.stringify(options), save: save ? 1 : '' }, file.files[0]);
  };
  const changed = async () => {
    if (!file.files.length) return;
    const mine = ++asked;
    result.replaceChildren(h('p', {}, t('import.reading')));
    try {
      const data = await send(false);
      if (mine === asked) result.replaceChildren(...preview(data));
    } catch (error) {
      if (mine === asked) result.replaceChildren(h('p', { class: 'alert', role: 'alert' }, error.text ?? t('error.unknown')));
    }
  };
  file.addEventListener('change', () => { options = {}; changed(); });

  const errors = (data) => data.error_count > 0 && h('div', {}, h('p', { class: 'alert' }, t('import.errors', { n: count(data.error_count) })), h('details', { open: data.error_count <= 5 }, h('summary', {}, t('import.errorList')), h('ul', {}, data.errors.map((e) => h('li', {}, t('import.row', { row: e.row }), ' ', problem(e.key, e.detail))))));
  const preview = (data) => {
    const pick = (name, extra) => {
      const box = input(extra);
      box.querySelector('select').addEventListener('change', (e) => {
        if (name === 'decimal' || name === 'date_order') options[name] = e.target.value;
        else options.mapping = { ...data.mapping, ...options.mapping, [name]: e.target.value === '' ? null : Number(e.target.value) };
        changed();
      });
      return box;
    };
    const columns = [['', t('import.noColumn')], ...data.headers.map((x, i) => [i, x || `(${i + 1})`])];
    const out = [
      h('h3', {}, t('import.found', { kind: t(`import.${data.kind}`), rows: count(data.rows) })),
      h('details', { open: data.missing.length > 0 }, h('summary', {}, t('import.columns')), h('div', { class: 'fields' }, FIELDS.map((f) => pick(f, { name: f, label: t(`field.${f}`), type: 'select', options: columns, value: data.mapping[f] ?? '' })))),
      h('div', { class: 'fields' },
        pick('decimal', { name: 'decimal', label: t('import.decimal'), type: 'select', options: [['.', '1,234.50'], [',', '1.234,50']], value: data.decimal }),
        pick('date_order', { name: 'date_order', label: t('import.dateOrder'), type: 'select', options: [['dmy', t('import.dmy')], ['mdy', t('import.mdy')]], value: data.date_order })),
    ];
    if (data.unsure.length) out.push(h('p', { class: 'alert' }, t('import.unsure', { what: data.unsure.map((u) => t(`import.${u}Word`)).join(', ') })));
    if (data.missing.length) return [...out, h('p', { class: 'alert' }, t('import.missing', { fields: data.missing.map((f) => t(`field.${f}`)).join(', ') }))];
    const { added, skipped, products: fresh } = data.result;
    return [...out,
      h('br'),
      table([[t('col.number'), (o) => o.number, 'wrap'], [t('col.date'), (o) => (o.date ? day(o.date) : '')], [t('col.products'), (o) => o.lines.map((l) => `${l.quantity} × ${l.title} = ${num(l.amount)}`).join(', '), 'wrap'], [t('order.discount'), (o) => num(o.discount), 'num'], [t('order.shipping_charged'), (o) => num(o.shipping_charged), 'num'], [t('order.refund'), (o) => num(o.refund), 'num'], [t('col.currency'), (o) => o.currency || '–'], [t('col.state'), (o) => (o.cancelled ? t('state.cancelled') : '')]], data.sample, { caption: t('import.preview') }),
      data.count > data.sample.length && h('p', { class: 'muted' }, t('import.first', { n: data.sample.length, all: count(data.count) })),
      data.currencies.length > 1 && h('p', { class: 'alert' }, t('import.currencies', { list: data.currencies.join(', ') })),
      errors(data),
      h('p', {}, h('b', {}, t('import.will', { added: count(added), skipped: count(skipped), products: count(fresh) }))),
      h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn primary', id: 'import-save', disabled: !added, onclick: run(async () => {
        const done = await send(true);
        await refresh();
        toast(t('import.done', { added: count(done.added), skipped: count(done.skipped) }));
      }) }, t('import.save'))),
    ].filter(Boolean);
  };
  draw(filter.shop || shops[0]?.name);
  return [
    heading(),
    h('section', { class: 'panel' }, h('p', {}, t('import.text')), target, h('div', { class: 'field' }, h('label', { for: 'file' }, t('import.file')), file), h('p', { class: 'muted' }, t('import.formats'), ' ', h('a', { class: 'link', href: '/api/template' }, t('import.template'))), result),
    panel(t('import.past'), null, table([[t('import.file'), (i) => i.file, 'wrap'], [t('import.when'), (i) => i.at.replace('T', ' ')], [t('col.orders'), (i) => count(i.orders), 'num'], [t('actions'), (i) => button(t('import.undo'), async () => {
      if (!(await ask(t('import.undoAsk', { n: count(i.orders), file: i.file }), t('import.undo')))) return;
      await post('import/undo', { id: i.id });
      await saved(t('import.undone'));
    }, 'small')]], imports, { empty: t('import.nonePast'), caption: t('import.past') })),
  ];
}

// ---- shops, fees, ads, rates -------------------------------------------------------------------------

const remove = (path, data) => button(t('delete'), async () => {
  if (!(await ask(t('entry.deleteAsk'), t('delete')))) return;
  await post(path, data);
  await saved(t('deleted'));
}, 'small');

function editShop(s) {
  return form(t(s ? 'shop.edit' : 'shop.add'), [{ name: 'name', label: t('shop.name'), value: s?.name }, { name: 'currency', label: t('col.currency'), value: s?.currency ?? state.data.settings.currency, hint: t('shop.currencyHint') }], async (data) => {
    await post('shop', { ...data, old: s?.name });
    await saved();
  });
}
function editRule(r, copy) {
  const money = (name) => ({ name, label: t(`rule.${name}`), type: 'money', value: r?.[name], hint: state.words[`rule.${name}Hint`] });
  return form(t(copy || !r ? 'rule.add' : 'rule.edit'), [
    { name: 'shop', label: t('col.shop'), type: 'select', options: shopOptions(), value: r?.shop },
    { name: 'valid_from', label: t('col.validFrom'), type: 'date', value: r?.valid_from === '1990-01-01' ? '' : r?.valid_from ?? '', hint: t('rule.fromHint') },
    ...['percent', 'fixed', 'minimum', 'tax_percent', 'customs_percent'].map(money),
    { name: 'note', label: t('rule.source'), value: r?.note, hint: t('rule.sourceHint') },
  ], async (data) => {
    await post('rule', { ...data, id: r?.id });
    await saved();
  }, { wide: true });
}
const editAd = (a) => form(t(a ? 'ad.edit' : 'ad.add'), [
  { name: 'shop', label: t('col.shop'), type: 'select', options: shopOptions(), value: a?.shop },
  { name: 'first', label: t('ad.first'), type: 'date', value: a?.first ?? `${today().slice(0, 8)}01` },
  { name: 'last', label: t('ad.last'), type: 'date', value: a?.last ?? today() },
  { name: 'amount', label: t('ad.amount'), type: 'money', value: a?.amount, hint: t('ad.hint') },
  { name: 'note', label: t('col.note'), value: a?.note },
], async (data) => {
  await post('ad', { ...data, id: a?.id });
  await saved();
});
const editRate = (r) => form(t(r ? 'rate.edit' : 'rate.add'), [
  { name: 'source', label: t('rate.source'), value: r?.source },
  { name: 'target', label: t('rate.target'), value: r?.target ?? state.data.settings.currency },
  { name: 'rate', label: t('rate.rate'), type: 'number', value: r?.rate, hint: t('rate.hint') },
  { name: 'date', label: t('col.validFrom'), type: 'date', value: r?.date ?? today() },
  { name: 'note', label: t('rule.source'), value: r?.note },
], async (data) => {
  await post('rate', { ...data, id: r?.id });
  await saved();
});

async function rules() {
  const { shops, rules: fees, ads, rates } = state.data;
  const money = (shop) => shops.find((s) => s.name.toLowerCase() === shop.toLowerCase())?.currency ?? '';
  const tools = (edit, name) => [t('actions'), (e) => h('div', { class: 'toolbar' }, button(t('edit'), () => edit(e), 'small'), remove('entry/delete', { table: name, id: e.id }))];
  const needShop = (action) => () => (shops.length ? action() : editShop());
  return [
    heading(),
    h('div', { class: 'note' }, t('rules.own')),
    panel(t('shop.title'), button(t('shop.add'), () => editShop(), 'primary'), table([[t('shop.name'), (s) => s.name, 'wrap'], [t('col.currency'), (s) => s.currency], [t('col.orders'), (s) => count(s.orders), 'num'], [t('actions'), (s) => h('div', { class: 'toolbar' }, button(t('edit'), () => editShop(s), 'small'), !s.orders && remove('shop/delete', { name: s.name }))]], shops, { empty: t('shop.none'), caption: t('shop.title') })),
    panel(t('rule.title'), button(t('rule.add'), needShop(() => editRule()), 'primary'), h('p', { class: 'muted' }, t('rule.text')), table([
      [t('col.shop'), (r) => r.shop, 'wrap'], [t('col.validFrom'), (r) => since(r.valid_from)],
      [t('rule.percent'), (r) => percent(r.percent), 'num'], [t('rule.fixed'), (r) => cash(r.fixed, money(r.shop)), 'num'], [t('rule.minimum'), (r) => cash(r.minimum, money(r.shop)), 'num'],
      [t('rule.tax_percent'), (r) => percent(r.tax_percent), 'num'], [t('rule.customs_percent'), (r) => percent(r.customs_percent), 'num'], [t('rule.source'), (r) => r.note, 'wrap'], tools(editRule, 'rules'),
    ], fees, { empty: t('rule.none'), caption: t('rule.title') })),
    panel(t('ad.title'), button(t('ad.add'), needShop(() => editAd()), 'primary'), h('p', { class: 'muted' }, t('ad.text')), table([[t('col.shop'), (a) => a.shop, 'wrap'], [t('ad.first'), (a) => day(a.first)], [t('ad.last'), (a) => day(a.last)], [t('ad.amount'), (a) => cash(a.amount, money(a.shop)), 'num'], [t('col.note'), (a) => a.note, 'wrap'], tools(editAd, 'ads')], ads, { empty: t('ad.none'), caption: t('ad.title') })),
    panel(t('rate.title'), button(t('rate.add'), () => editRate(), 'primary'), h('p', { class: 'muted' }, t('rate.text', { currency: state.data.settings.currency })), table([[t('col.validFrom'), (r) => day(r.date)], [t('col.rate'), (r) => `1 ${r.source} = ${num(r.rate, 0)} ${r.target}`], [t('rule.source'), (r) => r.note, 'wrap'], tools(editRate, 'rates')], rates, { empty: t('rate.none'), caption: t('rate.title') })),
  ];
}

// ---- calculator --------------------------------------------------------------------------------------

const memory = { simulate: { discount: '10', target: '20' }, desi: { length: '40', width: '30', height: '20' } };
/** A form that calculates while typing. Nothing is saved. */
function live(path, fields, show) {
  const result = h('div', { 'aria-live': 'polite' });
  let wait;
  let asked = 0;
  const calculate = async () => {
    const data = values(body);
    memory[path] = data;
    const mine = ++asked;
    try {
      const answer = await post(path, data);
      if (mine === asked) result.replaceChildren(...show(answer, data));
    } catch (error) {
      if (mine === asked) result.replaceChildren(h('p', { class: 'alert' }, error.text ?? t('error.unknown')));
    }
  };
  const body = h('form', { onsubmit: (e) => e.preventDefault(), oninput: () => { clearTimeout(wait); wait = setTimeout(calculate, 200); } }, h('div', { class: 'fields' }, fields.map(input)), h('br'), result);
  calculate();
  return body;
}
async function simulator() {
  const old = memory.simulate;
  const code = state.data.shops.find((s) => s.name === old.shop)?.currency ?? state.data.shops[0]?.currency ?? state.data.settings.currency;
  const priced = state.data.products.filter((p) => p.cost && p.currency === code).slice(0, 500);
  const money = (name, label = `order.${name}`) => ({ name, label: t(label), type: 'money', value: old[name] });
  const own = ['percent', 'fixed', 'minimum', 'tax_percent', 'customs_percent'].map((n) => ({ name: n, label: t(`rule.${n}`), type: 'money', value: old[n] }));
  const useShop = old.shop ?? state.data.shops[0]?.name ?? '';
  const box = live('simulate', [
    { name: 'shop', label: t('sim.rule'), type: 'select', options: [...shopOptions(), ['', t('sim.ownRule')]], value: useShop },
    { name: 'product', label: t('sim.product'), type: 'select', options: [['', t('sim.none')], ...priced.map((p) => [p.sku, p.title])], value: old.product },
    money('price', 'sim.price'), { name: 'discount', label: t('sim.discount'), type: 'number', value: old.discount }, money('shipping_charged'),
    { name: 'free_shipping', label: t('sim.free'), type: 'check', value: old.free_shipping },
    money('goods', 'product.goods'), money('shipping', 'product.shipping'), money('ads', 'sim.ads'), { name: 'target', label: t('sim.target'), type: 'number', value: old.target },
    ...own,
  ], (r) => {
    const kpi = (label, value, small) => h('div', { class: 'kpi' }, label, h('strong', {}, value), small);
    const line = (name, sign = 1) => h('tr', {}, h('td', {}, t(`col.${name}`)), h('td', { class: 'num' }, num(sign * r.before[name])), h('td', { class: 'num' }, num(sign * r.after[name])));
    return [
      h('div', { class: 'results' },
        kpi(t('sim.breakEven'), num(r.break_even), t('sim.breakEvenText')),
        kpi(t('sim.targetPrice', { target: percent(r.target) }), r.target_price ? num(r.target_price) : '–', r.target_price ? t('sim.targetText') : t('sim.impossible'))),
      h('div', { class: 'table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, t('report.item')), h('th', { class: 'num' }, t('sim.before')), h('th', { class: 'num' }, t('sim.after')))),
        h('tbody', {}, h('tr', {}, h('td', {}, t('sim.price')), h('td', { class: 'num' }, num(r.before.price)), h('td', { class: 'num' }, num(r.after.price))), line('revenue'), COSTS.map((c) => line(c, -1))),
        h('tfoot', {}, h('tr', {}, h('td', {}, t('col.profit')), h('td', { class: 'num' }, profit(r.before.profit)), h('td', { class: 'num' }, profit(r.after.profit))), h('tr', {}, h('td', {}, t('kpi.margin')), h('td', { class: 'num' }, percent(r.before.margin)), h('td', { class: 'num' }, percent(r.after.margin)))))),
    ];
  });
  const toggle = () => own.forEach(({ name }) => (box.elements[name].closest('.field').hidden = box.elements.shop.value !== ''));
  box.elements.shop.addEventListener('change', toggle);
  box.elements.product.addEventListener('change', (e) => {
    const p = priced.find((x) => x.sku === e.target.value);
    if (!p) return;
    for (const [name, value] of [['price', p.price], ['goods', p.cost.goods], ['shipping', p.cost.shipping]]) box.elements[name].value = field(value);
    box.dispatchEvent(new Event('input'));
  });
  toggle();
  const size = memory.desi;
  const side = (name) => ({ name, label: t(`desi.${name}`), type: 'number', value: size[name] });
  return [heading(), h('div', { class: 'note' }, t('sim.text')), panel(t('sim.title'), null, box),
    panel(t('desi.title'), null, h('p', { class: 'muted' }, t('desi.text')), live('desi', [side('length'), side('width'), side('height'), { ...side('divisor'), value: size.divisor ?? state.data.settings.divisor, hint: t('desi.divisorHint') }, side('weight')], (r, d) => [
      h('div', { class: 'results' }, h('div', { class: 'kpi' }, t('desi.desi'), h('strong', { id: 'desi' }, num(r.desi)), `${d.length} × ${d.width} × ${d.height} ÷ ${d.divisor}`), h('div', { class: 'kpi' }, t('desi.charged'), h('strong', {}, num(r.charged)), t('desi.chargedText')))]))];
}

// ---- reports, backup, settings -----------------------------------------------------------------------

async function clearAll() {
  if (!(await ask(t('clear.ask'), t('clear.yes')))) return;
  await post('clear');
  await saved(t('clear.done'));
}
async function reports() {
  const { settings, backups, shops } = state.data;
  const link = (kind, label) => h('a', { class: 'btn', id: `report-${kind}`, href: `/api/report?${query({ ...filter, kind, lang: state.lang })}` }, label);
  const file = h('input', { type: 'file', id: 'restore', accept: '.db' });
  const restored = async () => {
    await speak((await get('state')).settings.language || state.lang);
    await refresh();
    frame();
    toast(t('backup.restored'));
  };
  return [
    heading(),
    panel(t('report.title'), null, h('p', {}, t('report.text')), filters(), h('br'), shops.length ? h('div', { class: 'toolbar' }, link('pdf', t('report.pdf')), link('xlsx', t('report.xlsx')), link('csv', t('report.csv'))) : h('p', { class: 'muted' }, t('orders.none'))),
    panel(t('backup.title'), button(t('backup.make'), async () => {
      await post('backup');
      await saved(t('backup.made'));
    }, 'primary'), h('p', {}, t('backup.text')), table([[t('backup.file'), (b) => h('a', { class: 'link', href: `/api/backup?${query({ name: b.name })}` }, b.name), 'wrap'], [t('backup.size'), (b) => `${count(Math.ceil(b.size / 1024))} KB`, 'num'], [t('actions'), (b) => button(t('backup.restore'), async () => {
      if (!(await ask(t('backup.ask', { file: b.name }), t('backup.restore')))) return;
      await post('restore', { name: b.name });
      await restored();
    }, 'small')]], backups, { empty: t('backup.none'), caption: t('backup.title') }),
    h('div', { class: 'field' }, h('label', { for: 'restore' }, t('backup.other')), h('div', { class: 'toolbar' }, file, button(t('backup.restore'), async () => {
      if (!file.files.length) return toast(t('backup.choose'), true);
      if (!(await ask(t('backup.ask', { file: file.files[0].name }), t('backup.restore')))) return;
      await upload('restore/file', {}, file.files[0]);
      await restored();
    })))),
    panel(t('settings.title'), null, h('form', { onsubmit: (e) => { e.preventDefault(); run(async () => { await post('settings', values(e.target)); memory.desi.divisor = undefined; await saved(); })(); } },
      h('div', { class: 'fields' }, input({ name: 'currency', label: t('settings.currency'), value: settings.currency, hint: t('settings.currencyHint') }), input({ name: 'divisor', label: t('settings.divisor'), type: 'number', value: settings.divisor, hint: t('desi.divisorHint') })),
      h('div', { class: 'actions' }, button(t('clear.title'), clearAll, 'danger'), h('button', { class: 'btn primary' }, t('save'))))),
    h('p', { class: 'muted' }, t('about', { version: state.data.version })),
  ];
}

run(async () => {
  await load();
  await speak(state.data.settings.language || (navigator.language.toLowerCase().startsWith('tr') ? 'tr' : 'en'));
  frame();
  await refresh();
})();
