const state = {
  lang: "en",
  theme: "light",
  catalogs: {},
  dashboard: null
};

function notify(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(notify._t);
  notify._t = setTimeout(() => (el.hidden = true), 3000);
}

function t(key) {
  return state.catalogs[state.lang]?.[key] ?? state.catalogs.en?.[key] ?? key;
}

function applyTranslations() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.getAttribute("data-i18n"));
  });
  document.getElementById("btn-lang").textContent = state.lang === "en" ? "TR" : "EN";
  document.getElementById("btn-theme").textContent = state.theme === "light" ? t("theme.dark") : t("theme.light");
}

function renderDashboard(data) {
  state.dashboard = data;
  const k = data.kpis;
  document.getElementById("k-rev").textContent = `$${k.total_revenue}`;
  document.getElementById("k-fees").textContent = `$${k.total_fees}`;
  document.getElementById("k-costs").textContent = `$${k.total_costs}`;
  const netEl = document.getElementById("k-net");
  netEl.textContent = `$${k.net_profit}`;
  netEl.className = `num ${Number(k.net_profit) < 0 ? "loss" : "profit"}`;
  document.getElementById("k-margin").textContent = `${k.margin_pct}%`;
  document.getElementById("k-alerts").textContent = `${k.loss_orders} / ${k.low_stock_count}`;

  const tbody = document.getElementById("orders-tbody");
  tbody.innerHTML = "";
  for (const o of data.orders) {
    const b = o.breakdown;
    const totalCost = (Number(b.cogs) + Number(b.shipping_cost) + Number(b.ad_cost) + Number(b.refund_amount)).toFixed(2);
    const totalFee = (Number(b.commission_fee) + Number(b.tax_amount)).toFixed(2);
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${o.order_id}</strong><div class="panel-sub">${o.order_date}</div></td>
      <td>${o.shop}</td>
      <td>${o.sku} × ${o.qty}</td>
      <td class="num">$${b.revenue}</td>
      <td class="num">-$${totalCost}</td>
      <td class="num">-$${totalFee}</td>
      <td class="num ${b.is_loss ? "loss" : "profit"}">${b.is_loss ? "-" : "+"}$${Math.abs(Number(b.net_profit)).toFixed(2)}</td>
      <td class="num ${b.is_loss ? "loss" : ""}">${b.margin_pct}%</td>
    `;
    tr.onclick = () => {
      const box = document.getElementById("order-detail");
      box.hidden = false;
      box.textContent = `${o.order_id} (${o.shop}) · Revenue $${b.revenue} − COGS $${b.cogs} − Shipping $${b.shipping_cost} − Commission $${b.commission_fee} − Tax $${b.tax_amount} − Ads $${b.ad_cost} − Refunds $${b.refund_amount} = Net $${b.net_profit} (${b.margin_pct}%)`;
    };
    tbody.appendChild(tr);
  }

  const plist = document.getElementById("products-list");
  plist.innerHTML = "";
  for (const p of data.products) {
    const row = document.createElement("div");
    row.className = "list-row";
    row.innerHTML = `
      <div>
        <strong>${p.sku}</strong> — ${p.title}
        <div class="panel-sub">${p.shop} · Price $${p.price} · Cost $${p.unit_cost} · Ship $${p.shipping_cost}</div>
      </div>
      <div class="toolbar">
        ${p.low_stock ? `<span class="badge-loss">${t("products.lowStock")}</span>` : ""}
        <strong class="num">${p.stock_qty}</strong>
        <button type="button" class="btn btn-sm" data-delta="-1">-1</button>
        <button type="button" class="btn btn-sm" data-delta="5">+5</button>
      </div>
    `;
    row.querySelectorAll("[data-delta]").forEach((btn) => {
      btn.onclick = async () => {
        const res = await fetch("/api/products/stock", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ sku: p.sku, delta: Number(btn.getAttribute("data-delta")), reason: "quick_adjust" })
        });
        if (res.ok) loadDashboard();
        else notify((await res.json()).error || "Stock update failed");
      };
    });
    plist.appendChild(row);
  }

  const rlist = document.getElementById("rules-list");
  rlist.innerHTML = "";
  for (const r of data.fee_rules) {
    const row = document.createElement("div");
    row.className = "list-row";
    row.innerHTML = `<div><strong>${r.name}</strong> (${r.shop})<div class="panel-sub">${r.note}</div></div><strong class="num">${r.percent_rate}% + $${r.fixed_fee}</strong>`;
    rlist.appendChild(row);
  }
}

async function loadDashboard() {
  const res = await fetch("/api/dashboard");
  renderDashboard(await res.json());
}

async function init() {
  const [en, tr] = await Promise.all([
    fetch("/locales/en.json").then((r) => r.json()),
    fetch("/locales/tr.json").then((r) => r.json())
  ]);
  state.catalogs = { en, tr };

  const params = new URLSearchParams(window.location.search);
  if (params.get("theme") === "dark") {
    state.theme = "dark";
    document.documentElement.setAttribute("data-theme", "dark");
  }
  if (params.get("lang") === "tr") state.lang = "tr";

  applyTranslations();
  await loadDashboard();
}

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.onclick = () => {
    const target = btn.getAttribute("data-tab");
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b === btn));
    document.getElementById("view-ledger").style.display = target === "ledger" ? "block" : "none";
    document.getElementById("view-products").style.display = target === "products" ? "grid" : "none";
    document.getElementById("view-import").style.display = target === "import" ? "block" : "none";
    document.getElementById("view-simulator").style.display = target === "simulator" ? "grid" : "none";
  };
});

document.getElementById("btn-lang").onclick = () => { state.lang = state.lang === "en" ? "tr" : "en"; applyTranslations(); if (state.dashboard) renderDashboard(state.dashboard); };
document.getElementById("btn-theme").onclick = () => {
  state.theme = state.theme === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", state.theme);
  applyTranslations();
};

document.getElementById("btn-save-prod").onclick = async () => {
  const res = await fetch("/api/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      sku: document.getElementById("p-sku").value,
      title: document.getElementById("p-title").value,
      shop: document.getElementById("p-shop").value,
      price: document.getElementById("p-price").value,
      unit_cost: document.getElementById("p-cost").value,
      shipping_cost: document.getElementById("p-ship").value,
      stock_qty: Number(document.getElementById("p-stock").value),
      low_stock_threshold: Number(document.getElementById("p-low").value)
    })
  });
  const data = await res.json();
  if (res.ok) { notify("Product saved."); loadDashboard(); } else notify(data.error || "Failed");
};

document.getElementById("btn-import-csv").onclick = () => document.getElementById("in-csv").click();
document.getElementById("in-csv").onchange = async (e) => {
  const f = e.target.files?.[0];
  if (!f) return;
  const csv_text = await f.text();
  const res = await fetch("/api/import/csv", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ csv_text })
  });
  const data = await res.json();
  const box = document.getElementById("import-result");
  box.hidden = false;
  box.textContent = `Format: ${data.detected_format} · Imported: ${data.imported} · Duplicates skipped: ${data.duplicates} · Errors: ${(data.errors || []).length}`;
  loadDashboard();
};

document.getElementById("btn-sim").onclick = async () => {
  const res = await fetch("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      shop: document.getElementById("s-shop").value,
      base_price: document.getElementById("s-price").value,
      discount_pct: document.getElementById("s-disc").value,
      unit_cost: document.getElementById("s-cost").value,
      shipping_cost: document.getElementById("s-ship").value,
      ad_cost: document.getElementById("s-ad").value,
      free_shipping: document.getElementById("s-freeship").checked
    })
  });
  const data = await res.json();
  const s = data.simulation;
  const box = document.getElementById("sim-out");
  box.hidden = false;
  box.textContent = `Discounted Price: $${s.discounted_price} · Net Profit: $${s.net_profit} (${s.margin_pct}%) · Break-Even Price: $${s.break_even_price} · 25% Margin Price: $${s.suggested_25pct_price}`;
};

init();
