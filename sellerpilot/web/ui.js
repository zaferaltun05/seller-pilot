// Small helpers. Text from files is only ever set as text, never as HTML.
export const state = { lang: 'en', words: {}, data: null };

export const t = (key, values = {}) => (state.words[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '');

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value == null || value === false) continue;
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'class') node.className = value;
    else if (key === 'value') node.value = value;
    else node.setAttribute(key, value === true ? '' : value);
  }
  node.append(...children.flat(3).filter((c) => c != null && c !== false));
  return node;
}

// Amounts arrive as text and stay text, so no digit is lost on the way.
export const num = (value, digits = 2) => new Intl.NumberFormat(state.lang, { minimumFractionDigits: digits, maximumFractionDigits: digits || 6, signDisplay: 'negative' }).format(value);
export const count = (value) => new Intl.NumberFormat(state.lang).format(value);
export const cash = (value, code) => `${num(value)}\u00a0${code}`;
export const percent = (value) => (state.lang === 'tr' ? `%${num(value, 0)}` : `${num(value, 0)}%`);
export const day = (iso) => new Intl.DateTimeFormat(state.lang, { dateStyle: 'medium', timeZone: 'UTC' }).format(new Date(`${iso}T00:00:00Z`));
export const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
export const field = (value) => (value == null ? '' : state.lang === 'tr' ? String(value).replace('.', ',') : String(value));

export function profit(value, code) {
  return h('span', { class: Number(value) < 0 ? 'loss' : 'profit' }, code ? cash(value, code) : num(value));
}

export class Problem extends Error {
  constructor(key, detail) {
    super(key);
    this.text = problem(key, detail);
  }
}
export function problem(key, detail = '') {
  const name = state.words[`field.${detail}`] ?? detail;
  return t(`error.${key}`, { detail: name });
}

async function call(url, options) {
  let answer;
  try {
    answer = await fetch(url, options);
  } catch {
    throw new Problem('offline');
  }
  const body = await answer.json().catch(() => ({ error: 'database' }));
  if (!answer.ok) throw new Problem(body.error, body.detail);
  return body;
}
export const query = (values) => new URLSearchParams(Object.entries(values).filter(([, v]) => v !== '' && v != null)).toString();
export const get = (path, values = {}) => call(`/api/${path}?${query(values)}`);
export const post = (path, data = {}) => call(`/api/${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
export const upload = (path, values, file) => call(`/api/${path}?${query(values)}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });

let toastTimer;
export function toast(text, bad = false) {
  const box = document.getElementById('toast');
  box.textContent = text;
  box.className = bad ? 'bad' : '';
  // As a popover it stays above an open dialog.
  box.hidePopover();
  box.showPopover();
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.hidePopover(), bad ? 9000 : 4000);
}
/** Runs an action of a button and shows what went wrong. */
export const run = (action) => async (event) => {
  const button = event?.currentTarget;
  if (button?.tagName === 'BUTTON') button.disabled = true;
  try {
    await action(event);
  } catch (error) {
    if (!(error instanceof Problem)) console.error(error);
    toast(error.text ?? t('error.unknown'), true);
  } finally {
    if (button?.tagName === 'BUTTON') button.disabled = false;
  }
};

export const button = (label, action, kind = '') => h('button', { type: 'button', class: `btn ${kind}`, onclick: run(action) }, label);

let ids = 0;
/** One labelled input. `type` is text, money, date, number, check, area or select. */
export function input({ name, label, type = 'text', value = '', options, hint, list, required, on }) {
  const id = `f${++ids}`;
  const common = { id, name, required, 'aria-describedby': hint ? `${id}h` : null, oninput: on };
  let control;
  if (type === 'select') {
    control = h('select', common, options.map(([v, text]) => h('option', { value: v, selected: String(v) === String(value) }, text)));
  } else if (type === 'area') control = h('textarea', { ...common, rows: 2, value });
  else if (type === 'check') control = h('input', { ...common, type: 'checkbox', checked: Boolean(value) });
  else control = h('input', { ...common, type: type === 'date' ? 'date' : 'text', inputmode: type === 'money' || type === 'number' ? 'decimal' : null, list, value: type === 'money' || type === 'number' ? field(value) : value, autocomplete: 'off' });
  const note = hint && h('small', { id: `${id}h` }, hint);
  return type === 'check' ? h('div', { class: 'field check' }, control, h('label', { for: id }, label), note) : h('div', { class: 'field' }, h('label', { for: id }, label), control, note);
}

export function values(form) {
  const out = {};
  for (const e of form.elements) if (e.name) out[e.name] = e.type === 'checkbox' ? e.checked : e.value;
  return out;
}

/** A dialog that closes with Escape and gives the focus back. */
export function dialog(title, body, { wide = false } = {}) {
  const box = h('dialog', { class: wide ? 'wide' : '', 'aria-label': title }, h('div', { class: 'dialog-head' }, h('h2', {}, title), h('button', { type: 'button', class: 'btn small', 'aria-label': t('close'), onclick: () => box.close() }, '✕')), body);
  box.addEventListener('close', () => box.remove());
  document.body.append(box);
  box.showModal();
  return box;
}

export function form(title, fields, save, { wide = false, extra } = {}) {
  const alert = h('p', { class: 'alert', role: 'alert', hidden: true });
  const submit = h('button', { class: 'btn primary' }, t('save'));
  const body = h('form', { novalidate: true, onsubmit: async (event) => {
    event.preventDefault();
    alert.hidden = true;
    submit.disabled = true;
    try {
      await save(values(body));
      box.close();
    } catch (error) {
      if (!(error instanceof Problem)) console.error(error);
      alert.textContent = error.text ?? t('error.unknown');
      alert.hidden = false;
    } finally {
      submit.disabled = false;
    }
  } }, h('div', { class: 'fields' }, fields.map((f) => (f instanceof Node ? f : input(f)))), extra, alert, h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn', onclick: () => box.close() }, t('cancel')), submit));
  const box = dialog(title, body, { wide });
  body.querySelector('input, select, textarea')?.focus();
  return box;
}

export function ask(text, yes) {
  return new Promise((resolve) => {
    let answer = false;
    const box = dialog(t('confirm.title'), h('div', {}, h('p', {}, text), h('div', { class: 'actions' }, h('button', { type: 'button', class: 'btn', onclick: () => box.close() }, t('cancel')), h('button', { type: 'button', class: 'btn danger', onclick: () => { answer = true; box.close(); } }, yes))));
    box.addEventListener('close', () => resolve(answer));
  });
}

/** Columns: [label, row => content, 'num' for numbers]. */
export function table(columns, rows, { empty = t('nothing'), foot, caption } = {}) {
  if (!rows.length) return h('p', { class: 'muted' }, empty);
  const line = (tag, cells) => h('tr', {}, cells.map((c, i) => h(tag, { class: columns[i][2] }, c)));
  return h('div', { class: 'table-wrap', tabindex: 0, role: 'region', 'aria-label': caption ?? columns[0][0] }, h('table', {}, h('thead', {}, line('th', columns.map((c) => c[0]))), h('tbody', {}, rows.map((r) => line('td', columns.map((c) => c[1](r))))), foot && h('tfoot', {}, line('td', foot))));
}
export const panel = (title, tools, ...body) => h('section', { class: 'panel' }, h('div', { class: 'panel-head' }, h('h2', {}, title), h('div', { class: 'toolbar' }, tools)), ...body);
