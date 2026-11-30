/* Автономный клиентский контроллер SmartZakup KZ (Vanilla JS, без внешних зависимостей) */

(function () {
  "use strict";

  const REQUIRED_FILES = [
    "products.csv",
    "sales.csv",
    "stocks.csv",
    "suppliers.csv",
    "supplier_offers.csv",
  ];
  const OPTIONAL_FILES = [
    "daily_stocks.csv",
    "baseline_prices.csv",
    "purchase_invoices.csv",
  ];

  const state = {
    presets: [],
    sessionId: null,
    overview: null,
    activeTab: "planning",
    planning: {
      page: 1,
      pageSize: 50,
      search: "",
      category: "",
      supplier: "",
      status: "",
      sortBy: "priority_rank",
      sortDir: "asc",
      items: [],
      total: 0,
      totalPages: 1,
    },
    prices: {
      page: 1,
      pageSize: 50,
      search: "",
      filter: "all",
      supplier: "",
      onlySelected: false,
      sortBy: "sku_code",
      sortDir: "asc",
      loaded: false,
    },
    ordersLoaded: false,
    warningsLoaded: false,
    warningsLimit: 40,
    selectedFiles: new Map(),
  };

  // ------------------------------------------------------------------
  // Вспомогательные функции форматирования и DOM
  // ------------------------------------------------------------------

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtMoney(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return (
      Number(val).toLocaleString("ru-RU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }) + " ₸"
    );
  }

  function fmtInt(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return Number(val).toLocaleString("ru-RU");
  }

  function fmtNum(val, digits = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) {
      return "—";
    }
    return Number(val).toLocaleString("ru-RU", {
      minimumFractionDigits: 0,
      maximumFractionDigits: digits,
    });
  }

  function fmtDeltaBadge(delta, label) {
    if (!delta) {
      return "";
    }
    const amt = Number(delta.delta_amount);
    const pct = Number(delta.delta_pct);
    const sign = amt > 0 ? "+" : "";
    let cls = "badge-neutral";
    if (amt > 0.005) {
      cls = "badge-danger";
    } else if (amt < -0.005) {
      cls = "badge-success";
    }
    return `<span class="badge ${cls}" title="${escapeHtml(label)}">${escapeHtml(label)}: ${sign}${fmtMoney(amt)} (${sign}${fmtNum(pct, 1)}%)</span>`;
  }

  function showBanner(kind, htmlMessage) {
    const el = $("alert-banner");
    el.className = `alert-banner ${kind}`;
    el.innerHTML = htmlMessage;
    el.classList.remove("hidden");
  }

  function hideBanner() {
    $("alert-banner").classList.add("hidden");
  }

  async function apiJson(url, options) {
    const resp = await fetch(url, options);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.error || `Ошибка HTTP ${resp.status}`);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  // ------------------------------------------------------------------
  // Инициализация и обновление общей сводки
  // ------------------------------------------------------------------

  async function init() {
    bindEvents();
    renderUploadChecklist();

    try {
      const data = await apiJson("/api/presets");
      state.presets = data.presets || [];
      const select = $("preset-select");
      select.innerHTML = state.presets
        .map(
          (p) =>
            `<option value="${escapeHtml(p.name)}">${escapeHtml(p.title)} (${fmtInt(p.sku_count)} SKU)</option>`
        )
        .join("");

      const defaultPreset = state.presets.some((p) => p.name === "demo_300")
        ? "demo_300"
        : (state.presets[0] && state.presets[0].name) || "control_3";
      select.value = defaultPreset;
      await loadPresetSession(defaultPreset);
    } catch (err) {
      showBanner("danger", `Не удалось инициализировать приложение: ${escapeHtml(err.message)}`);
    }
  }

  async function loadPresetSession(presetName) {
    hideBanner();
    $("btn-load-preset").disabled = true;
    try {
      const data = await apiJson("/api/sessions/preset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: presetName }),
      });
      applySessionOverview(data, { resetFilters: true });
      await refreshActiveTab(true);
    } catch (err) {
      showBanner("danger", `Ошибка загрузки пресета: ${escapeHtml(err.message)}`);
    } finally {
      $("btn-load-preset").disabled = false;
    }
  }

  function applySessionOverview(overview, { resetFilters = false } = {}) {
    state.sessionId = overview.session_id;
    state.overview = overview;
    state.prices.loaded = false;
    state.ordersLoaded = false;
    state.warningsLoaded = false;

    const params = overview.params;
    $("param-calc-date").value = params.calc_date;
    $("param-history-days").value = params.history_days;
    $("param-coverage-period").value = params.coverage_period;
    $("param-budget").value = params.budget;
    $("param-overstock").value = params.overstock_days_threshold;
    $("param-preserve-manual").checked = Boolean(params.preserve_manual_edits);

    const summary = overview.summary;
    $("manual-count-hint").textContent = `Правок: ${fmtInt(summary.manual_edited_skus)}`;

    // Бейджи набора и тайминги
    const badges = [
      `<span class="badge badge-primary">Набор: ${escapeHtml(overview.dataset_name)}</span>`,
      `<span class="badge badge-neutral">Снимок: ${escapeHtml(overview.snapshot_date)}</span>`,
      overview.has_daily_stocks
        ? `<span class="badge badge-success">daily_stocks.csv ✓</span>`
        : `<span class="badge badge-warning">Без daily_stocks.csv</span>`,
      overview.has_baseline_prices
        ? `<span class="badge badge-success">baseline_prices.csv ✓</span>`
        : `<span class="badge badge-neutral">Без baseline_prices</span>`,
      overview.has_purchase_invoices
        ? `<span class="badge badge-success">purchase_invoices.csv ✓</span>`
        : `<span class="badge badge-neutral">Без накладных</span>`,
    ];
    $("dataset-badges").innerHTML = badges.join("");

    const t = overview.timings;
    $("timings-bar").innerHTML = [
      `<span>Загрузка: <strong>${fmtNum(t.load_ms, 1)} мс</strong></span>`,
      `<span>Расчёт: <strong>${fmtNum(t.calc_ms, 1)} мс</strong></span>`,
      `<span>Пересчёт: <strong>${t.recalc_ms > 0 ? fmtNum(t.recalc_ms, 1) + " мс" : "—"}</strong></span>`,
      `<span>Экспорт: <strong>${t.export_ms > 0 ? fmtNum(t.export_ms, 1) + " мс" : "—"}</strong></span>`,
    ].join("");

    // Допущения MVP
    $("assumptions-list").innerHTML = (summary.assumptions || [])
      .map((a) => `<li>${escapeHtml(a)}</li>`)
      .join("");

    // Фасеты для фильтров
    populateFacetSelects(overview.facets, resetFilters);

    // KPI и предупреждение о бюджете
    renderKpiSummary(summary);

    // Кнопка скачивания ZIP
    $("btn-download-zip").href = `/api/sessions/${encodeURIComponent(state.sessionId)}/export/all.zip`;
  }

  function populateFacetSelects(facets, resetFilters) {
    const categories = (facets && facets.categories) || [];
    const suppliers = (facets && facets.suppliers) || [];

    const catSel = $("plan-filter-category");
    const prevCat = resetFilters ? "" : catSel.value;
    catSel.innerHTML =
      `<option value="">Все категории</option>` +
      categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    catSel.value = categories.includes(prevCat) ? prevCat : "";

    const supOptions =
      `<option value="">Все поставщики</option>` +
      suppliers
        .map(
          (s) =>
            `<option value="${escapeHtml(s.supplier_code)}">${escapeHtml(s.name)} (${escapeHtml(s.supplier_code)}, L=${s.lead_time_days} дн.)</option>`
        )
        .join("");

    const planSup = $("plan-filter-supplier");
    const prevPlanSup = resetFilters ? "" : planSup.value;
    planSup.innerHTML = supOptions;
    planSup.value = suppliers.some((s) => s.supplier_code === prevPlanSup) ? prevPlanSup : "";

    const priceSup = $("price-filter-supplier");
    const prevPriceSup = resetFilters ? "" : priceSup.value;
    priceSup.innerHTML = supOptions;
    priceSup.value = suppliers.some((s) => s.supplier_code === prevPriceSup) ? prevPriceSup : "";

    if (resetFilters) {
      state.planning.page = 1;
      state.planning.search = "";
      state.planning.category = "";
      state.planning.supplier = "";
      state.planning.status = "";
      $("plan-search").value = "";
      $("plan-filter-status").value = "";
    }
  }

  function renderKpiSummary(summary) {
    $("kpi-active-skus").textContent = fmtInt(summary.active_skus);
    $("kpi-total-skus").textContent = `Всего SKU: ${fmtInt(summary.total_skus)} · Неактивных: ${fmtInt(summary.inactive_skus)}`;
    $("kpi-deficit-skus").textContent = fmtInt(summary.deficit_risk_skus);
    $("kpi-overstock-skus").textContent = fmtInt(summary.overstock_skus);
    $("kpi-no-sales-sub").textContent = `Без продаж в окне: ${fmtInt(summary.no_sales_skus)}`;

    $("kpi-need-cost").textContent = fmtMoney(summary.total_need_cost);
    $("kpi-budget").textContent = fmtMoney(summary.budget);
    $("kpi-ordered-skus").textContent = `Позиций в плане: ${fmtInt(summary.ordered_skus)} · Ручных правок: ${fmtInt(summary.manual_edited_skus)}`;
    $("kpi-planned-cost").textContent = fmtMoney(summary.total_planned_cost);

    if (summary.budget_exceeded) {
      $("kpi-remaining-budget").innerHTML = `<span style="color:var(--danger);font-weight:700;">Превышение бюджета на ${fmtMoney(summary.budget_overrun_amount)}</span>`;
      showBanner(
        "danger",
        `Внимание: утверждённый план (${fmtMoney(summary.total_planned_cost)}) превышает бюджет (${fmtMoney(summary.budget)}) на <strong>${fmtMoney(summary.budget_overrun_amount)}</strong>. Ручные правки сохранены.`
      );
    } else {
      $("kpi-remaining-budget").textContent = `Свободный бюджет: ${fmtMoney(summary.remaining_budget)}`;
      hideBanner();
    }

    $("kpi-unmet-cost").textContent = fmtMoney(summary.total_unmet_cost);
    $("kpi-unmet-details").textContent =
      `Штук: ${fmtInt(summary.total_unmet_qty)} · Бюджетных ограничений: ${fmtInt(summary.unmet_budget_skus)} · Без поставщика: ${fmtInt(summary.no_supplier_skus)}`;

    if (summary.basket_diff !== null && summary.basket_diff !== undefined) {
      const sign = summary.basket_diff > 0 ? "+" : "";
      $("kpi-basket-diff").textContent = `${sign}${fmtMoney(summary.basket_diff)}`;
      $("kpi-basket-sub").textContent =
        `База ${fmtMoney(summary.baseline_basket_cost)} vs план ${fmtMoney(summary.matched_planned_cost)} ` +
        `(покрытие ${fmtInt(summary.baseline_matched_skus)} из ${fmtInt(summary.baseline_total_ordered_skus)} SKU; не является подтверждённой экономией)`;
    } else {
      $("kpi-basket-diff").textContent = "—";
      $("kpi-basket-sub").textContent = "Нет базовых цен для заказанных позиций";
    }

    $("warnings-tab-badge").textContent = fmtInt((summary.warnings || []).length);
    $("manual-count-hint").textContent = `Правок: ${fmtInt(summary.manual_edited_skus)}`;
  }

  // ------------------------------------------------------------------
  // Вкладка 1: Таблица планирования закупок
  // ------------------------------------------------------------------

  async function loadPlanningTable() {
    if (!state.sessionId) {
      return;
    }
    const p = state.planning;
    const qs = new URLSearchParams({
      page: String(p.page),
      page_size: String(p.pageSize),
      search: p.search,
      category: p.category,
      supplier: p.supplier,
      status: p.status,
      sort_by: p.sortBy,
      sort_dir: p.sortDir,
    });
    const data = await apiJson(`/api/sessions/${encodeURIComponent(state.sessionId)}/items?${qs.toString()}`);
    p.items = data.items;
    p.total = data.total;
    p.page = data.page;
    p.totalPages = data.total_pages;

    renderPlanningTable();
    updateSortHeaders();
  }

  function rowHighlightClass(item) {
    if (!item.is_active) return "row-inactive";
    if (item.is_no_supplier) return "row-no-supplier";
    if (item.has_deficit_risk) return "row-deficit";
    if (item.unmet_qty > 0) return "row-unmet";
    if (item.is_overstock) return "row-overstock";
    return "";
  }

  function statusBadgeHtml(item) {
    const map = {
      ordered: "badge-success",
      deficit_risk: "badge-danger",
      unmet_budget: "badge-warning",
      partial_budget: "badge-warning",
      no_supplier: "badge-orange",
      overstock: "badge-purple",
      no_sales_overstock: "badge-purple",
      no_sales: "badge-neutral",
      no_order_needed: "badge-neutral",
      inactive: "badge-neutral",
    };
    const cls = map[item.status] || "badge-neutral";
    let html = `<span class="badge ${cls}">${escapeHtml(item.status_label)}</span>`;
    if (item.is_manual) {
      html += ` <span class="badge badge-primary">Вручную</span>`;
    }
    if (item.has_deficit_risk && item.status !== "deficit_risk") {
      html += ` <span class="badge badge-danger">Дефицит ${fmtNum(item.deficit_days)} дн.</span>`;
    }
    return html;
  }

  function renderPlanningRowCells(item) {
    const covTxt = item.coverage_days !== null ? `${fmtNum(item.coverage_days)} дн.` : "—";
    const postCovTxt = item.post_delivery_coverage !== null ? `после: ${fmtNum(item.post_delivery_coverage)} дн.` : "";
    const marginTxt = item.gross_margin_pct !== null ? `${fmtNum(item.gross_margin_pct, 1)}%` : "—";

    let supplierControl = `<span class="sku-meta">Нет предложений</span>`;
    if (item.is_active && item.active_offers && item.active_offers.length > 0) {
      const options = item.active_offers
        .map((off) => {
          const sel = off.supplier_code === item.supplier_code ? "selected" : "";
          const timelyMark = off.is_timely ? "" : " ⚠";
          return `<option value="${escapeHtml(off.supplier_code)}" ${sel}>${escapeHtml(off.supplier_name)} (${fmtNum(off.unit_price)} ₸, L=${off.lead_time_days}д, ×${off.pack_multiple}${timelyMark})</option>`;
        })
        .join("");
      const prevDelta = item.price_analysis ? fmtDeltaBadge(item.price_analysis.vs_prev_offer, "Прайс") : "";
      supplierControl = `
        <select class="supplier-select" data-action="change-supplier" data-sku="${escapeHtml(item.sku_code)}">
          ${options}
        </select>
        <div class="price-delta-line">${prevDelta}</div>
      `;
    }

    let qtyControl = `<span class="sku-meta">—</span>`;
    if (item.is_active && item.supplier_code) {
      const pack = item.pack_multiple || 1;
      qtyControl = `
        <div class="qty-editor">
          <div class="qty-input-row">
            <input type="number" class="qty-input" min="0" step="${pack}"
              value="${item.planned_qty}"
              data-sku="${escapeHtml(item.sku_code)}"
              data-pack="${pack}"
              data-orig="${item.planned_qty}"
              title="Кратно упаковке ${pack} ${escapeHtml(item.unit)}">
            <button type="button" class="btn btn-secondary btn-sm" data-action="apply-qty" data-sku="${escapeHtml(item.sku_code)}" title="Применить количество">✓</button>
          </div>
          <span class="hint-text">рек: ${fmtInt(item.order_qty)} · шаг ×${pack}</span>
          <span class="inline-error hidden" data-error-for="${escapeHtml(item.sku_code)}"></span>
        </div>
      `;
    }

    const unmetLine =
      item.unmet_qty > 0
        ? `<div class="sku-meta" style="color:var(--warning);font-weight:600;">Необесп.: ${fmtInt(item.unmet_qty)} (${fmtMoney(item.unmet_cost)})</div>`
        : "";

    return `
      <td>${item.priority_rank !== null ? `#${item.priority_rank}` : "—"}</td>
      <td>
        <div class="sku-title">${escapeHtml(item.name)}</div>
        <div class="sku-meta">${escapeHtml(item.sku_code)} · ${escapeHtml(item.category)}</div>
      </td>
      <td class="num">${fmtNum(item.available_qty)} ${escapeHtml(item.unit)}</td>
      <td class="num">${fmtNum(item.avg_daily_sales, 2)}</td>
      <td class="num">
        <div>${covTxt}</div>
        <div class="sku-meta">${postCovTxt}</div>
      </td>
      <td class="num">
        <div><strong>${fmtInt(item.order_qty)}</strong> ${escapeHtml(item.unit)}</div>
        <div class="sku-meta">расч.: ${fmtNum(item.raw_need, 1)}</div>
      </td>
      <td>${supplierControl}</td>
      <td class="num">
        <div>${item.unit_price !== null ? fmtMoney(item.unit_price) : "—"}</div>
        <div class="sku-meta">розн: ${fmtMoney(item.retail_price)} · маржа ${marginTxt}</div>
      </td>
      <td class="num">${qtyControl}</td>
      <td class="num">
        <div><strong>${fmtMoney(item.planned_cost)}</strong></div>
        ${unmetLine}
      </td>
      <td class="reason-cell">
        <div>${statusBadgeHtml(item)}</div>
        <div style="margin-top:4px;">${escapeHtml(item.recommendation_reason)}</div>
      </td>
      <td>
        <button type="button" class="btn btn-secondary btn-sm" data-action="open-details" data-sku="${escapeHtml(item.sku_code)}">Детали</button>
      </td>
    `;
  }

  function renderPlanningTable() {
    const p = state.planning;
    const tbody = $("planning-tbody");
    if (!p.items.length) {
      tbody.innerHTML = `<tr><td colspan="12" style="text-align:center;padding:24px;color:var(--text-muted);">По заданным фильтрам позиции не найдены.</td></tr>`;
    } else {
      tbody.innerHTML = p.items
        .map(
          (item) =>
            `<tr data-sku-row="${escapeHtml(item.sku_code)}" class="${rowHighlightClass(item)}">${renderPlanningRowCells(item)}</tr>`
        )
        .join("");
    }

    const fromIdx = p.total === 0 ? 0 : (p.page - 1) * p.pageSize + 1;
    const toIdx = Math.min(p.total, p.page * p.pageSize);
    $("plan-total-info").textContent = `Показано ${fmtInt(fromIdx)}–${fmtInt(toIdx)} из ${fmtInt(p.total)} SKU`;

    $("plan-pagination").innerHTML = `
      <div class="hint-text">Страница ${p.page} из ${p.totalPages} (по ${p.pageSize} строк)</div>
      <div class="pagination-buttons">
        <button type="button" class="btn btn-secondary btn-sm" id="plan-prev-page" ${p.page <= 1 ? "disabled" : ""}>← Назад</button>
        <button type="button" class="btn btn-secondary btn-sm" id="plan-next-page" ${p.page >= p.totalPages ? "disabled" : ""}>Вперёд →</button>
      </div>
    `;

    $("plan-prev-page").addEventListener("click", () => {
      if (state.planning.page > 1) {
        state.planning.page -= 1;
        loadPlanningTable();
      }
    });
    $("plan-next-page").addEventListener("click", () => {
      if (state.planning.page < state.planning.totalPages) {
        state.planning.page += 1;
        loadPlanningTable();
      }
    });
  }

  function updateSortHeaders() {
    document.querySelectorAll("#planning-table th[data-sort]").forEach((th) => {
      th.classList.remove("sort-asc", "sort-desc");
      if (th.dataset.sort === state.planning.sortBy) {
        th.classList.add(state.planning.sortDir === "desc" ? "sort-desc" : "sort-asc");
      }
    });
  }

  async function submitManualPatch(skuCode, payload, rowEl) {
    if (!state.sessionId) return;
    try {
      const resp = await apiJson(
        `/api/sessions/${encodeURIComponent(state.sessionId)}/items/${encodeURIComponent(skuCode)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      // Локально обновляем только затронутую строку и KPI-сводку (не трогаем остальные строки)
      const updatedItem = resp.item;
      const idx = state.planning.items.findIndex((x) => x.sku_code === skuCode);
      if (idx !== -1) {
        state.planning.items[idx] = updatedItem;
      }
      if (rowEl) {
        rowEl.className = rowHighlightClass(updatedItem);
        rowEl.innerHTML = renderPlanningRowCells(updatedItem);
      }

      state.overview = resp;
      state.ordersLoaded = false;
      state.warningsLoaded = false;
      state.prices.loaded = false;
      renderKpiSummary(resp.summary);
    } catch (err) {
      const errEl = rowEl ? rowEl.querySelector(`[data-error-for="${CSS.escape(skuCode)}"]`) : null;
      const packHint = err.data && err.data.pack_multiple ? ` (кратность ×${err.data.pack_multiple})` : "";
      const msg = `${err.message}${packHint}`;
      if (errEl) {
        errEl.textContent = msg;
        errEl.classList.remove("hidden");
      } else {
        showBanner("danger", escapeHtml(msg));
      }
      if (rowEl) {
        const input = rowEl.querySelector(".qty-input");
        if (input) {
          input.classList.add("is-invalid");
        }
      }
    }
  }

  // ------------------------------------------------------------------
  // Карточка деталей SKU (Drawer)
  // ------------------------------------------------------------------

  async function openSkuDrawer(skuCode) {
    if (!state.sessionId) return;
    $("drawer-sku-code").textContent = skuCode;
    $("drawer-sku-name").textContent = "Загрузка...";
    $("drawer-body").innerHTML = `<p class="hint-text">Загружаем расшифровку формул и историю цен...</p>`;
    $("drawer-backdrop").classList.remove("hidden");
    $("sku-drawer").classList.remove("hidden");

    try {
      const data = await apiJson(
        `/api/sessions/${encodeURIComponent(state.sessionId)}/items/${encodeURIComponent(skuCode)}`
      );
      renderSkuDrawer(data);
    } catch (err) {
      $("drawer-body").innerHTML = `<div class="alert-banner danger">${escapeHtml(err.message)}</div>`;
    }
  }

  function closeSkuDrawer() {
    $("drawer-backdrop").classList.add("hidden");
    $("sku-drawer").classList.add("hidden");
  }

  function renderSkuDrawer(data) {
    const item = data.item;
    $("drawer-sku-code").textContent = `${item.sku_code} · ${item.category}`;
    $("drawer-sku-name").textContent = item.name;

    const stepsHtml = (data.formula_steps || [])
      .map(
        (s) => `
        <div class="formula-step">
          <div class="formula-step-title">${escapeHtml(s.title)}</div>
          <div class="formula-step-expr">${escapeHtml(s.formula)}</div>
          <div class="sku-meta">${escapeHtml(s.calculation)}</div>
          <div class="formula-step-res">${escapeHtml(s.result)}</div>
        </div>`
      )
      .join("");

    const activeOffersHtml =
      data.active_offers && data.active_offers.length
        ? `<table class="data-table">
            <thead>
              <tr>
                <th>Поставщик</th>
                <th class="num">Срок</th>
                <th class="num">Цена</th>
                <th class="num">Кратн.</th>
                <th class="num">Рек. заказ</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              ${data.active_offers
                .map((off) => {
                  const selected = off.supplier_code === item.supplier_code;
                  const badges = [
                    fmtDeltaBadge(off.price_analysis.vs_prev_offer, "Прайс"),
                    fmtDeltaBadge(off.price_analysis.vs_last_invoice, "Накл."),
                    fmtDeltaBadge(off.price_analysis.vs_best_other_supplier, "Рынок"),
                  ]
                    .filter(Boolean)
                    .join(" ");
                  return `
                    <tr>
                      <td>
                        <div><strong>${escapeHtml(off.supplier_name)}</strong> (${escapeHtml(off.supplier_code)})</div>
                        <div class="price-delta-line">${badges || '<span class="sku-meta">Сравнений нет</span>'}</div>
                      </td>
                      <td class="num">${off.lead_time_days} дн. ${off.is_timely ? "" : '<span class="badge badge-danger">Опозд.</span>'}</td>
                      <td class="num">${fmtMoney(off.unit_price)}</td>
                      <td class="num">×${off.pack_multiple}</td>
                      <td class="num">${fmtInt(off.order_qty)} (${fmtMoney(off.order_cost)})</td>
                      <td>
                        ${
                          selected
                            ? `<span class="badge badge-primary">Выбран</span>`
                            : `<button type="button" class="btn btn-secondary btn-sm" data-drawer-select-sup="${escapeHtml(off.supplier_code)}" data-drawer-sku="${escapeHtml(item.sku_code)}">Выбрать</button>`
                        }
                      </td>
                    </tr>`;
                })
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">Актуальных предложений на дату расчёта нет.</p>`;

    const excludedHtml =
      data.excluded_offers && data.excluded_offers.length
        ? `<ul class="assumptions-list" style="margin-left:16px;">
            ${data.excluded_offers
              .map(
                (eo) =>
                  `<li><strong>${escapeHtml(eo.supplier_name)}</strong> (${fmtMoney(eo.unit_price)}, прайс ${escapeHtml(eo.price_date)}): ${escapeHtml(eo.exclusion_reason)}</li>`
              )
              .join("")}
          </ul>`
        : `<p class="hint-text">Исключённых предложений нет.</p>`;

    const priceHistHtml =
      data.price_history && data.price_history.length
        ? `<table class="data-table">
            <thead>
              <tr><th>Дата прайса</th><th>Поставщик</th><th class="num">Цена</th><th>Действует до</th><th>Источник</th></tr>
            </thead>
            <tbody>
              ${data.price_history
                .map(
                  (h) => `
                  <tr>
                    <td>${escapeHtml(h.price_date)}</td>
                    <td>${escapeHtml(h.supplier_name)}</td>
                    <td class="num">${fmtMoney(h.unit_price)}</td>
                    <td>${escapeHtml(h.valid_to)} ${h.in_stock ? "" : '<span class="badge badge-danger">Нет в нал.</span>'}</td>
                    <td>${escapeHtml(h.source)}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">История прайсов пуста.</p>`;

    const invHistHtml =
      data.invoice_history && data.invoice_history.length
        ? `<table class="data-table">
            <thead>
              <tr><th>Дата</th><th>Поставщик</th><th class="num">Цена</th><th class="num">Кол-во</th><th>Документ</th></tr>
            </thead>
            <tbody>
              ${data.invoice_history
                .map(
                  (inv) => `
                  <tr>
                    <td>${escapeHtml(inv.invoice_date)}</td>
                    <td>${escapeHtml(inv.supplier_name)}</td>
                    <td class="num">${fmtMoney(inv.unit_price)}</td>
                    <td class="num">${inv.qty !== null ? fmtNum(inv.qty) : "—"}</td>
                    <td>${escapeHtml(inv.invoice_no || "—")} ${inv.used_in_calc ? "" : '<span class="badge badge-neutral">После расчёта</span>'}</td>
                  </tr>`
                )
                .join("")}
            </tbody>
          </table>`
        : `<p class="hint-text">Приходных накладных по этому товару не загружено.</p>`;

    $("drawer-body").innerHTML = `
      <div class="drawer-section">
        <div style="margin-bottom:8px;">${statusBadgeHtml(item)}</div>
        <p style="margin:0;color:var(--text-muted);">${escapeHtml(item.recommendation_reason)}</p>
      </div>
      <div class="drawer-section">
        <h3>Пошаговый расчёт и формулы</h3>
        ${stepsHtml}
      </div>
      <div class="drawer-section">
        <h3>Актуальные предложения поставщиков (${(data.active_offers || []).length})</h3>
        ${activeOffersHtml}
      </div>
      <div class="drawer-section">
        <h3>Отклонённые предложения (${(data.excluded_offers || []).length})</h3>
        ${excludedHtml}
      </div>
      <div class="drawer-section">
        <h3>История прайс-листов</h3>
        ${priceHistHtml}
      </div>
      <div class="drawer-section">
        <h3>История закупок по накладным</h3>
        ${invHistHtml}
      </div>
    `;

    $("drawer-body").querySelectorAll("[data-drawer-select-sup]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sup = btn.dataset.drawerSelectSup;
        const sku = btn.dataset.drawerSku;
        const rowEl = document.querySelector(`tr[data-sku-row="${CSS.escape(sku)}"]`);
        await submitManualPatch(sku, { supplier_code: sup }, rowEl);
        await openSkuDrawer(sku);
      });
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 2: Анализ закупочных цен
  // ------------------------------------------------------------------

  async function loadPriceAnalysis() {
    if (!state.sessionId) return;
    const p = state.prices;
    const qs = new URLSearchParams({
      page: String(p.page),
      page_size: String(p.pageSize),
      search: p.search,
      filter: p.filter,
      supplier: p.supplier,
      only_selected: p.onlySelected ? "1" : "0",
      sort_by: p.sortBy,
      sort_dir: p.sortDir,
    });
    const data = await apiJson(
      `/api/sessions/${encodeURIComponent(state.sessionId)}/price-analysis?${qs.toString()}`
    );
    p.loaded = true;
    renderPriceAnalysis(data);
  }

  function renderPriceCell(basePrice, delta, pct, subtitle) {
    if (basePrice === null || basePrice === undefined || delta === null || delta === undefined) {
      return `<span class="sku-meta">—</span>`;
    }
    const sign = delta > 0 ? "+" : "";
    let cls = "badge-neutral";
    if (delta > 0.005) cls = "badge-danger";
    else if (delta < -0.005) cls = "badge-success";

    return `
      <div><span class="badge ${cls}">${sign}${fmtMoney(delta)} (${sign}${fmtNum(pct, 1)}%)</span></div>
      <div class="sku-meta">база: ${fmtMoney(basePrice)}${subtitle ? " · " + escapeHtml(subtitle) : ""}</div>
    `;
  }

  function renderPriceAnalysis(data) {
    const st = data.stats || {};
    $("price-stats-info").textContent =
      `Строк: ${fmtInt(data.total)} (всего ${fmtInt(st.total_rows)}) · Рост: ${fmtInt(st.price_up_count)} · Снижение: ${fmtInt(st.price_down_count)} · С накладной: ${fmtInt(st.with_invoice_count)}`;

    const tbody = $("price-tbody");
    if (!data.items || !data.items.length) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:24px;color:var(--text-muted);">Нет записей, подходящих под выбранные фильтры.</td></tr>`;
    } else {
      tbody.innerHTML = data.items
        .map(
          (r) => `
          <tr>
            <td>
              <div class="sku-title">${escapeHtml(r.sku_name)}</div>
              <div class="sku-meta">${escapeHtml(r.sku_code)} · ${escapeHtml(r.category)}</div>
            </td>
            <td>
              <div>${escapeHtml(r.supplier_name)} ${r.is_selected ? '<span class="badge badge-primary">Выбран</span>' : ""}</div>
              <div class="sku-meta">${escapeHtml(r.supplier_code)}</div>
            </td>
            <td class="num">
              <div><strong>${fmtMoney(r.unit_price)}</strong></div>
              <div class="sku-meta">прайс ${escapeHtml(r.price_date)}</div>
            </td>
            <td class="num">${renderPriceCell(r.prev_offer_price, r.prev_offer_delta, r.prev_offer_delta_pct, "")}</td>
            <td class="num">${renderPriceCell(r.last_invoice_price, r.last_invoice_delta, r.last_invoice_delta_pct, "")}</td>
            <td class="num">${renderPriceCell(r.best_other_price, r.best_other_delta, r.best_other_delta_pct, r.best_other_supplier)}</td>
          </tr>`
        )
        .join("");
    }

    $("price-pagination").innerHTML = `
      <div class="hint-text">Страница ${data.page} из ${data.total_pages}</div>
      <div class="pagination-buttons">
        <button type="button" class="btn btn-secondary btn-sm" id="price-prev-page" ${data.page <= 1 ? "disabled" : ""}>← Назад</button>
        <button type="button" class="btn btn-secondary btn-sm" id="price-next-page" ${data.page >= data.total_pages ? "disabled" : ""}>Вперёд →</button>
      </div>
    `;
    $("price-prev-page").addEventListener("click", () => {
      if (state.prices.page > 1) {
        state.prices.page -= 1;
        loadPriceAnalysis();
      }
    });
    $("price-next-page").addEventListener("click", () => {
      if (state.prices.page < data.total_pages) {
        state.prices.page += 1;
        loadPriceAnalysis();
      }
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 3: Черновики заказов
  // ------------------------------------------------------------------

  async function loadOrdersTab() {
    if (!state.sessionId) return;
    const data = await apiJson(`/api/sessions/${encodeURIComponent(state.sessionId)}/orders`);
    state.ordersLoaded = true;

    $("btn-download-zip").href = data.zip_url;
    $("orders-summary-text").textContent =
      `Поставщиков к заказу: ${fmtInt(data.total_suppliers)} · Позиций: ${fmtInt(data.total_items)} · Штук: ${fmtInt(data.total_qty)} · Итого: ${fmtMoney(data.total_cost)}`;

    const container = $("orders-list");
    if (!data.orders || !data.orders.length) {
      container.innerHTML = `<p class="hint-text">Нет позиций с утверждённым количеством > 0. Увеличьте бюджет или выберите товары вручную.</p>`;
      return;
    }

    container.innerHTML = data.orders
      .map(
        (ord, idx) => `
        <div class="order-card">
          <div class="order-card-head">
            <div>
              <strong>${escapeHtml(ord.supplier_name)}</strong>
              <span class="sku-meta">(${escapeHtml(ord.supplier_code)} · доставка ${ord.lead_time_days} дн.)</span>
              <div class="sku-meta">Позиций: ${fmtInt(ord.items_count)} · Штук: ${fmtInt(ord.total_qty)} · Сумма: <strong>${fmtMoney(ord.total_cost)}</strong></div>
            </div>
            <div class="order-card-actions">
              <button type="button" class="btn btn-secondary btn-sm" data-toggle-order="${idx}">Состав заказа</button>
              <a class="btn btn-primary btn-sm" href="${escapeHtml(ord.csv_url)}" download>Скачать CSV</a>
            </div>
          </div>
          <div class="order-card-body ${idx === 0 ? "" : "hidden"}" id="order-body-${idx}">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Код товара</th>
                  <th>Товар</th>
                  <th class="num">Кол-во</th>
                  <th class="num">Цена</th>
                  <th class="num">Сумма</th>
                </tr>
              </thead>
              <tbody>
                ${ord.items
                  .map(
                    (it) => `
                    <tr>
                      <td>${escapeHtml(it.sku_code)}</td>
                      <td>${escapeHtml(it.name)} ${it.is_manual ? '<span class="badge badge-primary">Вручную</span>' : ""}</td>
                      <td class="num">${fmtInt(it.planned_qty)} ${escapeHtml(it.unit)}</td>
                      <td class="num">${fmtMoney(it.unit_price)}</td>
                      <td class="num"><strong>${fmtMoney(it.planned_cost)}</strong></td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>`
      )
      .join("");

    container.querySelectorAll("[data-toggle-order]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = btn.dataset.toggleOrder;
        const body = $(`order-body-${idx}`);
        if (body) body.classList.toggle("hidden");
      });
    });
  }

  // ------------------------------------------------------------------
  // Вкладка 4: Предупреждения и качество данных
  // ------------------------------------------------------------------

  async function loadWarningsTab() {
    if (!state.sessionId || !state.overview) return;
    state.warningsLoaded = true;
    renderWarningsList();

    const sid = encodeURIComponent(state.sessionId);
    const [noSup, deficit, noSales] = await Promise.all([
      apiJson(`/api/sessions/${sid}/items?status=no_supplier&page=1&page_size=25`),
      apiJson(`/api/sessions/${sid}/items?status=deficit_risk&page=1&page_size=25`),
      apiJson(`/api/sessions/${sid}/items?status=no_sales&page=1&page_size=25`),
    ]);

    renderQualityList("quality-no-supplier", noSup.items, noSup.total);
    renderQualityList("quality-deficit", deficit.items, deficit.total);
    renderQualityList("quality-no-sales", noSales.items, noSales.total);
  }

  function renderWarningsList() {
    const warnings = (state.overview && state.overview.summary.warnings) || [];
    const container = $("warnings-list");
    if (!warnings.length) {
      container.innerHTML = `<p class="hint-text">Предупреждений нет.</p>`;
      $("warnings-more-wrap").classList.add("hidden");
      return;
    }

    const slice = warnings.slice(0, state.warningsLimit);
    container.innerHTML = slice
      .map(
        (w) => `
        <div class="warning-item level-${escapeHtml(w.level)}">
          <div>
            <span class="badge badge-neutral">${escapeHtml(w.level)}</span>
            ${w.sku_code ? `<button type="button" class="btn btn-ghost btn-sm" data-open-sku="${escapeHtml(w.sku_code)}">${escapeHtml(w.sku_code)}</button>` : ""}
          </div>
          <div style="margin-top:4px;">${escapeHtml(w.message)}</div>
        </div>`
      )
      .join("");

    container.querySelectorAll("[data-open-sku]").forEach((btn) => {
      btn.addEventListener("click", () => openSkuDrawer(btn.dataset.openSku));
    });

    if (warnings.length > state.warningsLimit) {
      $("warnings-more-wrap").classList.remove("hidden");
      $("btn-warnings-more").textContent = `Показать больше (показано ${slice.length} из ${warnings.length})`;
    } else {
      $("warnings-more-wrap").classList.add("hidden");
    }
  }

  function renderQualityList(containerId, items, total) {
    const el = $(containerId);
    if (!items || !items.length) {
      el.innerHTML = `<div class="hint-text">Позиций не обнаружено.</div>`;
      return;
    }
    const rowsHtml = items
      .map(
        (it) => `
        <div class="quality-row">
          <div>
            <strong>${escapeHtml(it.name)}</strong>
            <div class="sku-meta">${escapeHtml(it.sku_code)} · ${escapeHtml(it.status_label)}</div>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-quality-sku="${escapeHtml(it.sku_code)}">Детали</button>
        </div>`
      )
      .join("");
    const extra = total > items.length ? `<div class="hint-text">Показаны первые ${items.length} из ${total}</div>` : "";
    el.innerHTML = rowsHtml + extra;
    el.querySelectorAll("[data-quality-sku]").forEach((btn) => {
      btn.addEventListener("click", () => openSkuDrawer(btn.dataset.qualitySku));
    });
  }

  // ------------------------------------------------------------------
  // Загрузка пользовательских CSV
  // ------------------------------------------------------------------

  function openUploadModal() {
    $("upload-errors").classList.add("hidden");
    $("upload-errors").innerHTML = "";
    $("upload-modal").classList.remove("hidden");
  }

  function closeUploadModal() {
    $("upload-modal").classList.add("hidden");
  }

  function addSelectedFiles(fileList) {
    for (const file of fileList) {
      state.selectedFiles.set(file.name.toLowerCase(), file);
    }
    renderUploadChecklist();
  }

  function renderUploadChecklist() {
    const el = $("upload-checklist");
    const items = [...REQUIRED_FILES, ...OPTIONAL_FILES].map((fname) => {
      const loaded = state.selectedFiles.has(fname);
      const isReq = REQUIRED_FILES.includes(fname);
      return `
        <div class="file-check-item ${loaded ? "loaded" : ""}">
          <span>${escapeHtml(fname)}</span>
          <span>${loaded ? "✓" : isReq ? "обяз." : "опц."}</span>
        </div>`;
    });
    const extraOffers = Array.from(state.selectedFiles.keys()).filter(
      (n) => n.startsWith("supplier_offers") && n !== "supplier_offers.csv"
    );
    for (const extra of extraOffers) {
      items.push(`<div class="file-check-item loaded"><span>${escapeHtml(extra)}</span><span>доп. прайс</span></div>`);
    }
    el.innerHTML = items.join("");
  }

  async function submitUploadForm(ev) {
    ev.preventDefault();
    if (state.selectedFiles.size === 0) {
      $("upload-errors").classList.remove("hidden");
      $("upload-errors").textContent = "Выберите хотя бы 5 обязательных CSV-файлов.";
      return;
    }

    const formData = new FormData();
    for (const [, file] of state.selectedFiles.entries()) {
      formData.append(file.name, file, file.name);
    }
    if ($("upload-strict-date").checked && $("param-calc-date").value) {
      formData.append("calc_date", $("param-calc-date").value);
    }
    formData.append("history_days", $("param-history-days").value || "30");
    formData.append("coverage_period", $("param-coverage-period").value || "4");
    formData.append("budget", $("param-budget").value || "0");
    formData.append("overstock_days_threshold", $("param-overstock").value || "30");

    $("btn-submit-upload").disabled = true;
    $("upload-errors").classList.add("hidden");

    try {
      const data = await apiJson("/api/sessions/upload", {
        method: "POST",
        body: formData,
      });
      closeUploadModal();
      applySessionOverview(data, { resetFilters: true });
      await refreshActiveTab(true);
      showBanner("success", `Набор CSV успешно загружен и рассчитан (${fmtInt(data.summary.total_skus)} SKU).`);
    } catch (err) {
      const box = $("upload-errors");
      box.classList.remove("hidden");
      if (err.data && Array.isArray(err.data.issues) && err.data.issues.length) {
        const rows = err.data.issues
          .slice(0, 50)
          .map(
            (iss) =>
              `<tr>
                <td>${escapeHtml(iss.file)}</td>
                <td>${iss.row !== null && iss.row !== undefined ? iss.row : "—"}</td>
                <td>${escapeHtml(iss.column || "—")}</td>
                <td>${escapeHtml(iss.message)}</td>
              </tr>`
          )
          .join("");
        const more =
          err.data.issues.length > 50
            ? `<div style="margin-top:6px;">Показаны первые 50 ошибок из ${err.data.issues.length}.</div>`
            : "";
        box.innerHTML = `
          <div><strong>Обнаружены ошибки валидации CSV (${err.data.issues.length}):</strong></div>
          <table class="data-table" style="margin-top:6px;background:#fff;">
            <thead><tr><th>Файл</th><th>Строка</th><th>Столбец</th><th>Причина</th></tr></thead>
            <tbody>${rows}</tbody>
          </table>
          ${more}
        `;
      } else {
        box.textContent = err.message;
      }
    } finally {
      $("btn-submit-upload").disabled = false;
    }
  }

  // ------------------------------------------------------------------
  // Переключение вкладок и обработчики событий
  // ------------------------------------------------------------------

  async function refreshActiveTab(force = false) {
    if (state.activeTab === "planning") {
      await loadPlanningTable();
    } else if (state.activeTab === "prices" && (force || !state.prices.loaded)) {
      await loadPriceAnalysis();
    } else if (state.activeTab === "orders" && (force || !state.ordersLoaded)) {
      await loadOrdersTab();
    } else if (state.activeTab === "warnings" && (force || !state.warningsLoaded)) {
      await loadWarningsTab();
    }
  }

  function bindEvents() {
    $("btn-load-preset").addEventListener("click", () => {
      loadPresetSession($("preset-select").value);
    });
    $("preset-select").addEventListener("change", () => {
      loadPresetSession($("preset-select").value);
    });

    $("params-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (!state.sessionId) return;
      $("btn-recalculate").disabled = true;
      try {
        const data = await apiJson(
          `/api/sessions/${encodeURIComponent(state.sessionId)}/recalculate`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              calc_date: $("param-calc-date").value,
              history_days: Number($("param-history-days").value),
              coverage_period: Number($("param-coverage-period").value),
              budget: Number($("param-budget").value),
              overstock_days_threshold: Number($("param-overstock").value),
              preserve_manual_edits: $("param-preserve-manual").checked,
            }),
          }
        );
        applySessionOverview(data, { resetFilters: false });
        await refreshActiveTab(true);
      } catch (err) {
        showBanner("danger", `Ошибка пересчёта: ${escapeHtml(err.message)}`);
      } finally {
        $("btn-recalculate").disabled = false;
      }
    });

    // Вкладки
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tab = btn.dataset.tab;
        state.activeTab = tab;
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".tab-panel").forEach((panel) => {
          panel.classList.toggle("active", panel.id === `tab-${tab}`);
        });
        await refreshActiveTab(false);
      });
    });

    // Фильтры планирования
    let searchTimer = null;
    $("plan-search").addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.planning.search = $("plan-search").value.trim();
        state.planning.page = 1;
        loadPlanningTable();
      }, 220);
    });

    $("plan-filter-category").addEventListener("change", () => {
      state.planning.category = $("plan-filter-category").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-filter-supplier").addEventListener("change", () => {
      state.planning.supplier = $("plan-filter-supplier").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-filter-status").addEventListener("change", () => {
      state.planning.status = $("plan-filter-status").value;
      state.planning.page = 1;
      loadPlanningTable();
    });
    $("plan-reset-filters").addEventListener("click", () => {
      state.planning.search = "";
      state.planning.category = "";
      state.planning.supplier = "";
      state.planning.status = "";
      state.planning.page = 1;
      $("plan-search").value = "";
      $("plan-filter-category").value = "";
      $("plan-filter-supplier").value = "";
      $("plan-filter-status").value = "";
      loadPlanningTable();
    });

    // Сортировка таблицы планирования
    document.querySelectorAll("#planning-table th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (state.planning.sortBy === col) {
          state.planning.sortDir = state.planning.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.planning.sortBy = col;
          state.planning.sortDir = "asc";
        }
        state.planning.page = 1;
        loadPlanningTable();
      });
    });

    // Делегирование событий таблицы планирования
    const tbody = $("planning-tbody");
    tbody.addEventListener("change", (ev) => {
      const sel = ev.target.closest('select[data-action="change-supplier"]');
      if (sel) {
        const rowEl = sel.closest("tr");
        submitManualPatch(sel.dataset.sku, { supplier_code: sel.value }, rowEl);
      }
    });

    tbody.addEventListener("click", (ev) => {
      const detailBtn = ev.target.closest('button[data-action="open-details"]');
      if (detailBtn) {
        openSkuDrawer(detailBtn.dataset.sku);
        return;
      }
      const applyBtn = ev.target.closest('button[data-action="apply-qty"]');
      if (applyBtn) {
        const rowEl = applyBtn.closest("tr");
        const input = rowEl.querySelector(".qty-input");
        handleQtySubmit(input, rowEl);
      }
    });

    tbody.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" && ev.target.classList.contains("qty-input")) {
        ev.preventDefault();
        const rowEl = ev.target.closest("tr");
        handleQtySubmit(ev.target, rowEl);
      }
    });

    // Фильтры анализа цен
    let priceSearchTimer = null;
    $("price-search").addEventListener("input", () => {
      clearTimeout(priceSearchTimer);
      priceSearchTimer = setTimeout(() => {
        state.prices.search = $("price-search").value.trim();
        state.prices.page = 1;
        loadPriceAnalysis();
      }, 220);
    });
    $("price-filter-mode").addEventListener("change", () => {
      state.prices.filter = $("price-filter-mode").value;
      state.prices.page = 1;
      loadPriceAnalysis();
    });
    $("price-filter-supplier").addEventListener("change", () => {
      state.prices.supplier = $("price-filter-supplier").value;
      state.prices.page = 1;
      loadPriceAnalysis();
    });
    $("price-only-selected").addEventListener("change", () => {
      state.prices.onlySelected = $("price-only-selected").checked;
      state.prices.page = 1;
      loadPriceAnalysis();
    });

    document.querySelectorAll("#price-table th[data-price-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.priceSort;
        if (state.prices.sortBy === col) {
          state.prices.sortDir = state.prices.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.prices.sortBy = col;
          state.prices.sortDir = "asc";
        }
        state.prices.page = 1;
        loadPriceAnalysis();
      });
    });

    // Кнопка расширения списка предупреждений
    $("btn-warnings-more").addEventListener("click", () => {
      state.warningsLimit += 50;
      renderWarningsList();
    });

    // Drawer
    $("btn-close-drawer").addEventListener("click", closeSkuDrawer);
    $("drawer-backdrop").addEventListener("click", closeSkuDrawer);
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        closeSkuDrawer();
        closeUploadModal();
      }
    });

    // Модальное окно загрузки CSV
    $("btn-open-upload").addEventListener("click", openUploadModal);
    $("btn-close-upload").addEventListener("click", closeUploadModal);
    $("btn-cancel-upload").addEventListener("click", closeUploadModal);
    $("upload-modal-backdrop").addEventListener("click", closeUploadModal);
    $("upload-file-input").addEventListener("change", (ev) => {
      addSelectedFiles(ev.target.files);
    });
    const dropZone = $("drop-zone");
    dropZone.addEventListener("dragover", (ev) => {
      ev.preventDefault();
      dropZone.classList.add("drag-over");
    });
    dropZone.addEventListener("dragleave", () => {
      dropZone.classList.remove("drag-over");
    });
    dropZone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      dropZone.classList.remove("drag-over");
      if (ev.dataTransfer && ev.dataTransfer.files) {
        addSelectedFiles(ev.dataTransfer.files);
      }
    });
    $("upload-form").addEventListener("submit", submitUploadForm);
  }

  function handleQtySubmit(input, rowEl) {
    if (!input || !rowEl) return;
    const sku = input.dataset.sku;
    const pack = Number(input.dataset.pack || 1);
    const errEl = rowEl.querySelector(`[data-error-for="${CSS.escape(sku)}"]`);
    const raw = input.value.trim();
    const parsed = Number(raw);

    if (raw === "" || !Number.isInteger(parsed) || parsed < 0) {
      input.classList.add("is-invalid");
      if (errEl) {
        errEl.textContent = "Введите целое число >= 0.";
        errEl.classList.remove("hidden");
      }
      return;
    }
    if (parsed % pack !== 0) {
      input.classList.add("is-invalid");
      if (errEl) {
        errEl.textContent = `Должно быть кратно упаковке ×${pack}.`;
        errEl.classList.remove("hidden");
      }
      return;
    }

    input.classList.remove("is-invalid");
    if (errEl) errEl.classList.add("hidden");
    submitManualPatch(sku, { planned_qty: parsed }, rowEl);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
