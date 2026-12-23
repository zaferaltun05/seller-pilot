// Uses the interface like a person in Google Chrome, then checks layout, contrast and language of every page.
// Usage: npm install --no-save playwright-core, then node scripts/ui-check.mjs [--screenshots] (writes docs/screenshots)
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const root = path.join(import.meta.dirname, '..');
// PLAYWRIGHT_CORE may point to a copy that is installed somewhere else.
const custom = process.env.PLAYWRIGHT_CORE;
const { chromium } = await import(custom ? pathToFileURL(path.join(custom, 'index.mjs')).href : 'playwright-core');
const shots = process.argv.includes('--screenshots') ? path.join(root, 'docs/screenshots') : null;
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'sellerpilot-ui-'));
const file = (name, content) => {
  fs.writeFileSync(path.join(work, name), content);
  return path.join(work, name);
};

const start = () => new Promise((resolve, reject) => {
  const child = spawn(process.env.PYTHON ?? 'python', ['-m', 'sellerpilot.server'], { cwd: root, env: { ...process.env, SELLERPILOT_DB: path.join(work, 'data', 'ledger.db'), SELLERPILOT_PORT: '0', SELLERPILOT_NO_BROWSER: '1' } });
  child.stderr.pipe(process.stderr);
  child.stdout.on('data', (chunk) => {
    const match = /(http:\S+)/.exec(String(chunk));
    if (match) resolve({ child, url: match[1] });
  });
  child.once('exit', () => reject(new Error('The server stopped.')));
});
const stop = ({ child }) => new Promise((resolve) => {
  child.once('exit', resolve);
  child.kill();
});
let server = await start();
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL ?? 'chrome' });
const problems = [];
let steps = 0;
const step = async (name, action) => {
  await action();
  steps += 1;
  console.log(`ok   ${name}`);
};

/** Finds text that is hard to read, cut off, outside the window or not translated, and controls without a name. */
const inspect = (page) => page.evaluate(() => {
  const found = [];
  const canvas = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgba = (color) => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = color;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = (top, below) => [0, 1, 2].map((i) => top[i] * top[3] + below[i] * (1 - top[3]));
  const background = (element) => {
    const layers = [];
    for (let e = element; e; e = e.parentElement) {
      layers.push(rgba(getComputedStyle(e).backgroundColor));
      if (layers.at(-1)[3] === 1) break;
    }
    return layers.reverse().reduce((below, top) => over(top, below), [255, 255, 255]);
  };
  const luminance = (rgb) => {
    const [r, g, b] = rgb.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const scope = document.querySelector('dialog[open]') ?? document.body;
  for (const element of scope.querySelectorAll('*')) {
    const box = element.getBoundingClientRect();
    if (box.width === 0 || element.closest('datalist') || element.tagName === 'OPTION') continue;
    if (/^(BUTTON|INPUT|SELECT|TEXTAREA)$/.test(element.tagName) && !(element.getAttribute('aria-label') || element.labels?.[0]?.textContent || element.textContent).trim()) found.push(`no name: ${element.outerHTML.slice(0, 80)}`);
    if (box.right > innerWidth + 1 && !element.closest('.table-wrap')) found.push(`outside: ${element.className || element.tagName}`);
    const text = [...element.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join('');
    if (!text || element.matches(':disabled')) continue;
    if (/^[a-z]+(\.\w+)+$/i.test(text) || /undefined|NaN|\[object|\{\w+\}/.test(text)) found.push(`not translated: ${text}`);
    const below = background(element);
    const style = getComputedStyle(element);
    const [a, b] = [luminance(over(rgba(element instanceof SVGElement ? style.fill : style.color), below)), luminance(below)];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < 4.5) found.push(`contrast ${ratio.toFixed(2)}: ${text.slice(0, 40)}`);
    if (element.scrollWidth > element.clientWidth + 1 && element.clientWidth && style.overflowX !== 'visible' && !element.closest('.table-wrap')) found.push(`cut off: ${text.slice(0, 40)}`);
    if (element.tagName === 'BUTTON' && element.scrollWidth > element.clientWidth + 1) found.push(`cut off: ${text}`);
  }
  if (document.documentElement.scrollWidth > innerWidth) found.push('page scrolls sideways');
  return found;
});

try {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true, locale: 'en-US', colorScheme: 'light' });
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
  page.on('console', (message) => message.type() === 'error' && !/status of 400/.test(message.text()) && problems.push(message.text()));
  page.on('request', (request) => !request.url().startsWith(server.url) && problems.push(`foreign address: ${request.url()}`));

  const main = page.locator('#main');
  const top = page.locator('dialog[open]').last();
  const click = (name, where = main) => where.getByRole('button', { name, exact: true }).first().click();
  const fill = (name, value, where = top) => where.getByLabel(name, { exact: true }).fill(value);
  const go = async (view) => {
    await page.locator(`nav [data-view=${view}]`).click();
    await page.locator(`nav [data-view=${view}][aria-current=page]`).waitFor();
    await page.waitForFunction((title) => document.querySelector('h1')?.textContent === title, await page.locator(`nav [data-view=${view}]`).innerText());
  };
  const toast = async (text) => {
    await page.locator('#toast:popover-open', { hasText: text }).waitFor();
    await page.evaluate(() => document.getElementById('toast').hidePopover());
  };
  const save = async (text = 'Saved.') => {
    await click('Save', top);
    await toast(text);
    await page.locator('dialog[open]').waitFor({ state: 'detached' });
  };
  const alert = (text) => top.locator('.alert:visible', { hasText: text }).waitFor();
  const confirm = (name) => page.locator('dialog[open]').last().getByRole('button', { name, exact: true }).last().click();
  const kpi = (label) => main.locator('.kpi', { hasText: label }).first().locator('strong').innerText().then((s) => s.replace(/\u00a0/g, ' '));
  const download = async (action) => {
    const [found] = await Promise.all([page.waitForEvent('download'), action()]);
    return { name: found.suggestedFilename(), data: fs.readFileSync(await found.path()) };
  };

  await page.goto(server.url);
  await step('the guide leads to the first shop; the same name twice is explained', async () => {
    await main.getByText('Three steps').waitFor();
    problems.push(...(await inspect(page)).map((p) => `guide: ${p}`));
    await click('Add shop');
    await fill('Shop name', 'Clay Corner');
    await save();
    await go('rules');
    await click('Add shop');
    await fill('Shop name', 'clay corner');
    await click('Save', top);
    await alert('exists already');
    await page.keyboard.press('Escape');
    await page.locator('dialog[open]').waitFor({ state: 'detached' });
  });

  await step('products, fees and an order with three lines give the expected profit', async () => {
    await click('Add fees');
    await fill('Fee %', '6.5');
    await fill('Fixed fee per order', '0,25');
    await fill('Source or note', 'price list, 1 January');
    await save();
    await go('products');
    for (const [sku, name, price, cost] of [['MUG', 'Mug', '20', '5'], ['BOWL', 'Bowl', '30', '8'], ['<b>X</b>', '<img src=x onerror=alert(1)>', '10', '1']]) {
      await click('Add product');
      await fill('SKU', sku);
      await fill('Product', name);
      await fill('Selling price', price);
      await fill('Cost per piece', cost);
      await fill('Shipping cost per order', '4');
      await fill('Pieces in stock now', '10');
      await save();
    }
    await go('orders');
    await click('Add order');
    await fill('Order number', 'A-1');
    await fill('Discount', '1,234');
    for (const [i, sku, quantity] of [[0, 'mug', '2'], [1, 'BOWL', '1'], [2, '<b>X</b>', '1']]) {
      if (i) await click('Add line', top);
      const line = top.locator('.line').nth(i);
      await line.getByLabel('SKU').fill(sku);
      await line.getByLabel('Quantity').fill(quantity);
    }
    assert.equal(await top.locator('.line').first().getByLabel('Line amount').inputValue(), '40.00');
    await click('Save', top);
    await alert('two ways');
    await fill('Discount', '5');
    await fill('Shipping paid by buyer', '5');
    await save();
    // 80 − 5 + 5 = 80; fee 5.45; goods 10 + 8 + 1; shipping 4
    await go('overview');
    assert.equal(await kpi('Net profit'), '51.55 USD');
    assert.equal(await main.locator('.statement tfoot').innerText().then((s) => s.trim().split(/\s+/).at(-1)), '51.55');
  });

  await step('an order can be explained, edited, partly refunded and cancelled; stock follows', async () => {
    const stock = async () => {
      await go('products');
      return main.locator('tbody tr', { hasText: 'Mug' }).locator('td').nth(2).innerText();
    };
    assert.equal(await stock(), '8');
    await go('orders');
    await click('A-1');
    await top.getByText('80.00 × 6.5% + 0.25').waitFor();
    problems.push(...(await inspect(page)).map((p) => `order: ${p}`));
    await click('Edit', top);
    await top.locator('.line').first().getByLabel('Back in stock').fill('1');
    await fill('Money refunded', '20');
    await fill('Fees returned to you', '1.3');
    problems.push(...(await inspect(page)).map((p) => `edit order: ${p}`));
    await save();
    await go('overview');
    assert.equal(await kpi('Net profit'), '37.85 USD'); // 51.55 − 20 + 5 + 1.30
    assert.equal(await stock(), '9');
    await go('orders');
    await click('A-1');
    await click('Edit', top);
    await top.getByLabel('Cancelled (does not count)').check();
    await save();
    assert.equal(await stock(), '10');
    await go('orders');
    await click('A-1');
    await click('Edit', top);
    await top.getByLabel('Cancelled (does not count)').uncheck();
    await save();
  });

  await step('a new cost leaves the old order alone, stock cannot go below zero by hand', async () => {
    await go('products');
    const row = main.locator('tbody tr', { hasText: 'Mug' });
    await click('Costs', row);
    await fill('Valid from', '2099-01-01');
    await fill('Cost per piece', '9');
    await save();
    await go('overview');
    assert.equal(await kpi('Net profit'), '37.85 USD');
    await go('products');
    await click('Stock', row);
    await fill('Change', '-50');
    await click('Save', top);
    await alert('Only 9 pieces');
    await fill('Change', '-1');
    await fill('Reason', 'broken');
    await save();
    assert.equal(await row.locator('td').nth(2).innerText(), '8');
  });

  await step('a Shopify file is shown first, then saved once; the import can be undone', async () => {
    const shopify = file('shopify.csv', 'Name,Financial Status,Currency,Shipping,Discount Amount,Created at,Lineitem quantity,Lineitem name,Lineitem price,Lineitem sku,Refunded Amount,Cancelled at\n#1,paid,USD,5.00,0.00,2026-01-15 10:00:00 -0500,2,Mug,24.00,MUG,0.00,\n#1,,,,,2026-01-15 10:00:00 -0500,1,"Vase, tall",100.00,VASE,,\n#2,paid,USD,0,0,2026-01-16 10:00:00 -0500,x,Mug,24.00,MUG,0,\n');
    await go('import');
    await page.locator('#file').setInputFiles(shopify);
    await main.getByText('This adds 1 orders and 1 new products. 0 orders are already').waitFor();
    await main.getByText('Row 4: "x" is not a number.').waitFor();
    await main.getByText('2 × Mug = 48.00, 1 × Vase, tall = 100.00').waitFor();
    problems.push(...(await inspect(page)).map((p) => `import: ${p}`));
    await go('orders');
    assert.equal(await main.locator('tbody tr').count(), 1);
    await go('import');
    await page.locator('#file').setInputFiles(shopify);
    await page.locator('#import-save').click();
    await toast('1 orders added');
    await page.locator('#file').setInputFiles(shopify);
    await main.getByText('This adds 0 orders').waitFor();
    assert.ok(await page.locator('#import-save').isDisabled());
    await click('Undo import');
    await confirm('Undo import');
    await toast('undone');
    await go('orders');
    assert.equal(await main.locator('tbody tr').count(), 1);
  });

  await step('own columns, Windows-1254 and an unclear date are handled', async () => {
    const text = 'Kod;Gün;Mal;Para\r\nT-1;03/04/2026;Çaydanlık ş;1.234,50\r\n';
    const cp1254 = Buffer.from([...text].map((c) => ({ ş: 0xfe, ı: 0xfd })[c] ?? c.charCodeAt(0)));
    await go('import');
    await page.locator('#file').setInputFiles(file('tablo.csv', cp1254));
    await main.getByText('Please assign these columns: Order number, Date, SKU, Price per piece').waitFor();
    for (const [name, column] of [['Order number', 'Kod'], ['Date', 'Gün'], ['Product name', 'Mal'], ['Line amount', 'Para']]) {
      await main.getByLabel(name, { exact: true }).selectOption(column);
      await page.waitForFunction(([n, c]) => { const e = [...document.querySelectorAll('#main label')].find((l) => l.textContent === n)?.control; return e?.selectedOptions[0].textContent === c && !document.querySelector('#main')?.textContent.includes('Reading'); }, [name, column]);
    }
    await main.getByText('1 × Çaydanlık ş = 1,234.50').waitFor();
    await main.getByText('does not show for certain').waitFor();
    await main.getByText('Apr 3, 2026').waitFor();
    await main.getByLabel('Dates are written like').selectOption('mdy');
    await main.getByText('Mar 4, 2026').waitFor();
    await page.locator('#file').setInputFiles(file('broken.xlsx', 'PK\u0003\u0004nothing'));
    await main.getByText('damaged').waitFor();
  });

  await step('money without a rate is left out and named; with a rate it is added', async () => {
    await go('rules');
    await click('Add shop');
    await fill('Shop name', 'Pazar');
    await fill('Currency', 'try');
    await save();
    await go('orders');
    await click('Add order');
    await top.getByLabel('Shop', { exact: true }).selectOption('Pazar');
    await fill('Order number', 'P-1');
    await top.locator('.line').first().getByLabel('SKU').fill('MUG');
    await top.locator('.line').first().getByLabel('Line amount').fill('800');
    await save();
    await go('overview');
    assert.equal(await kpi('Net profit'), '37.85 USD');
    await main.getByText('Exchange rate missing').first().waitFor();
    await main.getByText('1 orders without an exchange rate').waitFor();
    await go('rules');
    await click('Add rate');
    await fill('1 unit of', 'USD');
    await fill('is worth in', 'TRY');
    await fill('Rate', '40');
    await save();
    await go('overview');
    assert.equal(await kpi('Net profit'), '48.85 USD'); // + 800 / 40 − 5 − 4
    await main.getByLabel('Shop', { exact: true }).selectOption('Pazar');
    await page.waitForFunction(() => document.querySelector('.kpis').textContent.includes('11.00'));
    await click('Clear filter');
    await page.waitForFunction(() => document.querySelector('.kpis').textContent.includes('48.85'));
  });

  await step('the calculator finds the break-even price and the desi and saves nothing', async () => {
    const before = await page.evaluate(async () => JSON.stringify(await (await fetch('/api/overview')).json()));
    await go('simulator');
    await main.getByLabel('Fees of').selectOption('Own numbers');
    await main.getByLabel('Take numbers from product').selectOption('Mug');
    for (const [name, value] of [['Fee %', '10'], ['Lowest fee', '3'], ['Discount %', '0']]) await fill(name, value, main);
    await main.locator('.kpi', { hasText: 'Break-even' }).getByText('12.00').waitFor(); // 5 + 4 + 3
    await fill('Price', '12', main);
    await main.locator('tfoot', { hasText: 'Net profit' }).getByText('0.00').first().waitFor();
    await fill('Wanted margin %', '95', main);
    await main.getByText('Not possible: fee, tax').waitFor();
    await fill('Divisor', '3000', main);
    await page.waitForFunction(() => document.getElementById('desi').textContent === '8.00');
    assert.equal(await page.evaluate(async () => JSON.stringify(await (await fetch('/api/overview')).json())), before);
  });

  await step('reports are downloaded, a backup brings the same totals back', async () => {
    await go('reports');
    for (const [kind, magic] of [['pdf', '%PDF-1.4'], ['xlsx', 'PK'], ['csv', '\u00ef\u00bb\u00bf']]) {
      const found = await download(() => page.locator(`#report-${kind}`).click());
      assert.match(found.name, new RegExp(`^sellerpilot-[\\d-]+\\.${kind}$`));
      assert.ok(found.data.toString('latin1').startsWith(magic));
    }
    await click('Back up now');
    await toast('Backup made');
    const copy = await download(() => main.locator('a[href*="/api/backup"]').first().click());
    await click('Clear everything');
    await confirm('Clear');
    await toast('empty');
    await page.locator('#restore').setInputFiles(file('wrong.db', 'no ledger'));
    await click('Restore', main.locator('.field', { has: page.locator('#restore') }));
    await confirm('Restore');
    await toast('not a SellerPilot ledger');
    await page.locator('#restore').setInputFiles(file('copy.db', copy.data));
    await click('Restore', main.locator('.field', { has: page.locator('#restore') }));
    await confirm('Restore');
    await toast('restored');
    await go('overview');
    assert.equal(await kpi('Net profit'), '48.85 USD');
  });

  await step('ledger, language and theme are there after a restart', async () => {
    await page.locator('#language').click();
    await page.waitForFunction(() => document.documentElement.lang === 'tr' && document.querySelector('h1').textContent === 'Genel bakış');
    for (const theme of ['light', 'dark']) {
      await page.locator('#theme').click();
      await page.waitForFunction((x) => document.documentElement.dataset.theme === x, theme);
    }
    await stop(server);
    server = await start();
    await page.goto(server.url);
    await main.locator('.kpis').waitFor();
    assert.deepEqual(await page.evaluate(() => [document.documentElement.lang, document.documentElement.dataset.theme]), ['tr', 'dark']);
    assert.match(await kpi('Net kâr'), /^48,85 USD$/);
  });

  const api = (name, data) => page.evaluate(async ([n, d]) => { const r = await fetch(`/api/${n}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(d) }); if (!r.ok) throw new Error(await r.text()); }, [name, data]);
  const views = ['overview', 'orders', 'products', 'import', 'rules', 'simulator', 'reports'];
  await step('nothing is unreadable, cut off or untranslated on 7 pages × 2 languages × 2 themes × 3 sizes', async () => {
    await api('clear', {});
    await api('sample', {});
    for (const language of ['en', 'tr']) {
      for (const theme of ['light', 'dark']) {
        await api('settings', { language, theme });
        for (const [width, height] of [[1366, 900], [1000, 640], [390, 800]]) {
          await page.setViewportSize({ width, height });
          await page.goto(server.url);
          await main.locator('.chart svg').waitFor();
          for (const view of views) {
            await go(view);
            await page.evaluate(() => document.querySelectorAll('details').forEach((d) => (d.open = true)));
            if (view === 'simulator') await page.locator('#desi').waitFor();
            problems.push(...(await inspect(page)).map((p) => `${view} ${width} ${language} ${theme}: ${p}`));
          }
        }
      }
    }
  });

  await step('the chart shows its numbers with mouse and keyboard, and they equal the table', async () => {
    await api('settings', { language: 'en', theme: 'light' });
    await page.setViewportSize({ width: 1366, height: 900 });
    await page.goto(server.url);
    const bands = main.locator('.band');
    const rows = main.locator('details tbody tr');
    await main.locator('.chart svg').waitFor();
    assert.equal(await bands.count(), await rows.count());
    await main.locator('details summary').click();
    for (let i = 0; i < await bands.count(); i += 1) {
      await (i % 2 ? bands.nth(i).focus() : bands.nth(i).hover());
      const cells = await rows.nth(i).locator('td').allInnerTexts();
      const tip = await main.locator('.tip').innerText();
      assert.ok(tip.includes(cells[2]) && tip.includes(cells.at(-1)), `${tip} / ${cells}`);
    }
  });

  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    await page.setViewportSize({ width: 1366, height: 900 });
    for (const [name, view, language, theme] of [['overview-light-en', 'overview', 'en', 'light'], ['overview-dark-tr', 'overview', 'tr', 'dark'], ['order-light-en', 'orders', 'en', 'light'], ['rates-light-tr', 'rules', 'tr', 'light'], ['calculator-dark-en', 'simulator', 'en', 'dark'], ['import-light-en', 'import', 'en', 'light']]) {
      await api('settings', { language, theme });
      await page.goto(server.url);
      await go(view);
      if (name.startsWith('order')) await main.locator('tbody tr', { hasText: 'E-1028' }).getByRole('button').click();
      if (view === 'simulator') await main.locator('select[name=product]').selectOption('MUG-01');
      if (view === 'import') await page.locator('#file').setInputFiles(file('etsy.csv', 'Sale Date,Item Name,Quantity,Price,Discount Amount,Order Shipping,Currency,Transaction ID,Order ID,SKU\n01/15/26,Speckled mug,2,28.00,0.00,4.50,USD,1,3001,MUG-01\n01/15/26,Bud vase,1,42.00,0.00,4.50,USD,2,3001,VASE-03\n01/18/26,Butter dish,1,38.00,4.00,4.50,USD,3,3002,DISH-07\n'));
      await page.mouse.move(0, 0);
      await page.waitForTimeout(500);
      await page.screenshot({ path: path.join(shots, `${name}.png`) });
    }
  }
  assert.deepEqual([...new Set(problems)], []);
  console.log(`All ${steps} interface checks passed.`);
} finally {
  if (problems.length) console.log([...new Set(problems)].slice(0, 60).join('\n'));
  await browser.close();
  await stop(server);
  fs.rmSync(work, { recursive: true, force: true });
}
