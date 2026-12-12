(() => {
  "use strict";

  const MAX_FILE_BYTES = 50 * 1024 * 1024;
  const MAX_RECORDS = 250000;
  const PAGE_SIZE = 300;
  const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
  const modelConfig = JSON.parse(
    document.getElementById("archive-model-config").textContent
  );
  const elements = {
    file: document.getElementById("archive-file"),
    fileName: document.getElementById("archive-file-name"),
    message: document.getElementById("archive-message"),
    search: document.getElementById("archive-search"),
    model: document.getElementById("archive-model"),
    startDate: document.getElementById("archive-start-date"),
    endDate: document.getElementById("archive-end-date"),
    print: document.getElementById("archive-print"),
    export: document.getElementById("archive-export"),
    summary: document.getElementById("archive-summary"),
    results: document.getElementById("archive-results"),
    showMore: document.getElementById("archive-show-more"),
  };
  const state = {
    file: null,
    records: [],
    filtered: [],
    renderedCount: PAGE_SIZE,
    orderDates: new Map(),
  };

  function showMessage(text, isError) {
    clearMessage();
    elements.message.textContent = text;
    elements.message.classList.remove("hidden");
    elements.message.classList.add(
      isError ? "border-red-300" : "border-green-300",
      isError ? "bg-red-50" : "bg-green-50",
      isError ? "text-red-800" : "text-green-800"
    );
  }

  function clearMessage() {
    elements.message.textContent = "";
    elements.message.classList.add("hidden");
    elements.message.classList.remove(
      "border-red-300",
      "bg-red-50",
      "text-red-800",
      "border-green-300",
      "bg-green-50",
      "text-green-800"
    );
  }

  function formatValue(value) {
    if (value === null || value === undefined) return "";
    return typeof value === "object" ? JSON.stringify(value) : String(value);
  }

  function getDateValue(record) {
    const spec = modelConfig[record.model];
    let value = null;
    if (spec.date_field) {
      value = record.fields[spec.date_field];
    } else if (spec.date_relation) {
      const relatedPk = record.fields[spec.date_relation.field];
      value = state.orderDates.get(String(relatedPk));
    }
    if (typeof value !== "string") return "";
    const match = value.match(/^(\d{4}-\d{2}-\d{2})/);
    return match ? match[1] : "";
  }

  function getDateBounds() {
    const start = elements.startDate.value.trim();
    const end = elements.endDate.value.trim();
    if ((start && !DATE_PATTERN.test(start)) || (end && !DATE_PATTERN.test(end))) {
      return { valid: false, message: "تاریخ را با قالب YYYY-MM-DD وارد کنید." };
    }
    if (start && end && start > end) {
      return { valid: false, message: "تاریخ شروع نباید پس از تاریخ پایان باشد." };
    }
    return { valid: true, start, end };
  }

  function recordSearchText(record) {
    const spec = modelConfig[record.model];
    const values = [record.pk];
    spec.fields.forEach((field) => values.push(formatValue(record.fields[field.name])));
    return values.join(" ").normalize("NFKC").toLocaleLowerCase();
  }

  function getFilteredRecords(bounds) {
    const modelFilter = elements.model.value;
    const query = elements.search.value.trim().normalize("NFKC").toLocaleLowerCase();
    return state.records.filter((record) => {
      if (modelFilter && record.model !== modelFilter) return false;

      const spec = modelConfig[record.model];
      if ((bounds.start || bounds.end) && (spec.date_field || spec.date_relation)) {
        const recordDate = getDateValue(record);
        if (!recordDate) return false;
        if (bounds.start && recordDate < bounds.start) return false;
        if (bounds.end && recordDate > bounds.end) return false;
      }

      return !query || recordSearchText(record).includes(query);
    });
  }

  function appendCell(row, value, isHeader) {
    const cell = document.createElement(isHeader ? "th" : "td");
    cell.className = isHeader
      ? "border border-gray-300 bg-gray-100 p-2 text-right text-xs font-bold"
      : "border border-gray-200 p-2 text-right text-xs align-top";
    cell.textContent = value;
    row.appendChild(cell);
  }

  function buildTable(model, records) {
    const spec = modelConfig[model];
    const wrapper = document.createElement("section");
    wrapper.className = "overflow-x-auto rounded-lg border border-gray-200 bg-white/80 p-3";

    const heading = document.createElement("h2");
    heading.className = "mb-2 text-sm font-bold text-gray-800";
    heading.textContent = `${spec.title} (${records.length})`;
    wrapper.appendChild(heading);

    const table = document.createElement("table");
    table.className = "min-w-full border-collapse";
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");
    appendCell(headerRow, spec.primary_key_label, true);
    spec.fields.forEach((field) => appendCell(headerRow, field.label, true));
    head.appendChild(headerRow);
    table.appendChild(head);

    const body = document.createElement("tbody");
    records.forEach((record) => {
      const row = document.createElement("tr");
      appendCell(row, formatValue(record.pk), false);
      spec.fields.forEach((field) => {
        appendCell(row, formatValue(record.fields[field.name]), false);
      });
      body.appendChild(row);
    });
    table.appendChild(body);
    wrapper.appendChild(table);
    return wrapper;
  }

  function renderResults(resetLimit) {
    const bounds = getDateBounds();
    if (!bounds.valid) {
      showMessage(bounds.message, true);
      elements.print.disabled = true;
      elements.export.disabled = true;
      elements.summary.textContent = "";
      elements.results.replaceChildren();
      elements.showMore.hidden = true;
      return;
    }
    clearMessage();
    if (resetLimit) state.renderedCount = PAGE_SIZE;

    state.filtered = getFilteredRecords(bounds);
    const shown = state.filtered.slice(0, state.renderedCount);
    const groups = new Map();
    shown.forEach((record) => {
      if (!groups.has(record.model)) groups.set(record.model, []);
      groups.get(record.model).push(record);
    });

    elements.results.replaceChildren();
    Object.keys(modelConfig).forEach((model) => {
      if (groups.has(model)) {
        elements.results.appendChild(buildTable(model, groups.get(model)));
      }
    });

    const total = state.filtered.length;
    elements.summary.textContent = `یافت‌شده: ${total} رکورد | نمایش‌داده‌شده: ${shown.length}`;
    elements.showMore.hidden = shown.length >= total;
    elements.print.disabled = total === 0;
    elements.export.disabled = total === 0 || !state.file;
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[character]);
  }

  function buildPrintTable(model, records) {
    const spec = modelConfig[model];
    const headers = [spec.primary_key_label, ...spec.fields.map((field) => field.label)];
    const headerHtml = headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("");
    const rowsHtml = records.map((record) => {
      const values = [formatValue(record.pk)];
      spec.fields.forEach((field) => values.push(formatValue(record.fields[field.name])));
      return `<tr>${values.map((value) => `<td>${escapeHtml(value)}</td>`).join("")}</tr>`;
    }).join("");
    return `<section><h2>${escapeHtml(spec.title)} (${records.length})</h2><table><thead><tr>${headerHtml}</tr></thead><tbody>${rowsHtml}</tbody></table></section>`;
  }

  function printResults() {
    const printWindow = window.open("", "_blank");
    if (!printWindow) {
      showMessage("پنجرهٔ چاپ باز نشد؛ اجازهٔ بازشدن پنجره را در مرورگر فعال کنید.", true);
      return;
    }
    const groups = new Map();
    state.filtered.forEach((record) => {
      if (!groups.has(record.model)) groups.set(record.model, []);
      groups.get(record.model).push(record);
    });
    const sections = Object.keys(modelConfig)
      .filter((model) => groups.has(model))
      .map((model) => buildPrintTable(model, groups.get(model)))
      .join("");
    const title = "بررسی فایل پشتیبان آرشیوی";
    printWindow.document.open();
    printWindow.document.write(
      `<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><title>${title}</title>` +
      "<style>body{font-family:Tahoma,sans-serif;margin:20px;color:#111}h1{font-size:18px}h2{font-size:14px;margin-top:24px}table{border-collapse:collapse;width:100%;margin-bottom:20px}th,td{border:1px solid #999;padding:5px;text-align:right;font-size:10px;overflow-wrap:anywhere}thead{display:table-header-group}@media print{body{margin:8mm}section{break-inside:avoid-page}}</style>" +
      `</head><body><h1>${title}</h1><p>تعداد نتایج چاپ‌شده: ${state.filtered.length}</p>${sections}</body></html>`
    );
    printWindow.document.close();
    printWindow.focus();
    printWindow.print();
  }

  function loadModelOptions(records) {
    const models = [...new Set(records.map((record) => record.model))];
    elements.model.replaceChildren(new Option("همهٔ فهرست‌ها", ""));
    models.forEach((model) => {
      elements.model.add(new Option(modelConfig[model].title, model));
    });
  }

  function indexOrderDates(records) {
    state.orderDates.clear();
    records.forEach((record) => {
      if (record.model === "orders.order" && record.pk !== undefined) {
        const date = record.fields.order_date;
        if (typeof date === "string") {
          const match = date.match(/^(\d{4}-\d{2}-\d{2})/);
          if (match) state.orderDates.set(String(record.pk), match[1]);
        }
      }
    });
  }

  function setLoadedState(enabled) {
    [elements.search, elements.model, elements.startDate, elements.endDate].forEach((field) => {
      field.disabled = !enabled;
    });
    elements.print.disabled = !enabled || state.records.length === 0;
    elements.export.disabled = !enabled || state.records.length === 0;
  }

  async function readPostgresDump(file) {
    const formData = new FormData();
    formData.append("backup_file", file, file.name);
    const csrfInput = document.querySelector("[name=csrfmiddlewaretoken]");
    const response = await fetch(elements.file.dataset.readUrl, {
      method: "POST",
      body: formData,
      credentials: "same-origin",
      headers: csrfInput ? { "X-CSRFToken": csrfInput.value } : {},
    });
    const result = await response.json();
    if (!response.ok) {
      throw new Error(result.error || "خواندن فایل .dump با خطا مواجه شد.");
    }
    return result.records;
  }

  async function loadArchive(file) {
    clearMessage();
    state.file = null;
    state.records = [];
    state.filtered = [];
    state.orderDates.clear();
    elements.search.value = "";
    elements.model.replaceChildren(new Option("همهٔ فهرست‌ها", ""));
    elements.startDate.value = "";
    elements.endDate.value = "";
    elements.results.replaceChildren();
    elements.summary.textContent = "";
    setLoadedState(false);
    if (!file) return;

    const filename = file.name.toLowerCase();
    const isJson = filename.endsWith(".json");
    const isPostgresDump = filename.endsWith(".dump");
    if (!isJson && !isPostgresDump) {
      showMessage("فقط فایل JSON تفکیکی یا فایل PostgreSQL با پسوند .dump پشتیبانی می‌شود.", true);
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      showMessage("حجم فایل از سقف ۵۰ مگابایت بیشتر است.", true);
      return;
    }

    try {
      if (isPostgresDump) {
        elements.fileName.textContent = `${file.name} — در حال استخراج داده‌ها...`;
      }
      const records = isPostgresDump
        ? await readPostgresDump(file)
        : JSON.parse(await file.text());
      if (!Array.isArray(records)) {
        throw new Error("ساختار فایل پشتیبان باید فهرست استاندارد Django باشد.");
      }
      if (records.length > MAX_RECORDS) {
        throw new Error("تعداد رکوردهای فایل از حد مجاز بیشتر است.");
      }
      records.forEach((record) => {
        if (!record || typeof record !== "object" || Array.isArray(record) ||
            typeof record.model !== "string" ||
            !Object.prototype.hasOwnProperty.call(modelConfig, record.model) ||
            !record.fields || typeof record.fields !== "object" ||
            Array.isArray(record.fields)) {
          throw new Error("فایل معتبر نیست یا شامل مدلی است که پشتیبانی نمی‌شود.");
        }
      });

      state.file = file;
      state.records = records;
      indexOrderDates(records);
      loadModelOptions(records);
      elements.fileName.textContent = `${file.name} — ${records.length} رکورد`;
      setLoadedState(true);
      renderResults(true);
      if (records.length === 0) {
        showMessage("فایل JSON معتبر است، اما هیچ رکوردی ندارد.", false);
      }
    } catch (error) {
      state.file = null;
      state.records = [];
      state.filtered = [];
      setLoadedState(false);
      elements.fileName.textContent = file.name;
      showMessage(error.message || "خواندن فایل با خطا مواجه شد.", true);
    }
  }

  async function exportExcel() {
    if (!state.file) return;
    const bounds = getDateBounds();
    if (!bounds.valid) {
      showMessage(bounds.message, true);
      return;
    }

    const formData = new FormData();
    formData.append("backup_file", state.file, state.file.name);
    formData.append("model", elements.model.value);
    formData.append("search", elements.search.value.trim());
    formData.append("start_date", bounds.start);
    formData.append("end_date", bounds.end);

    const csrfInput = document.querySelector("[name=csrfmiddlewaretoken]");
    const buttonText = elements.export.textContent;
    elements.export.disabled = true;
    elements.export.textContent = "در حال ساخت فایل...";
    clearMessage();
    try {
      const response = await fetch(
        elements.export.dataset.exportUrl,
        {
          method: "POST",
          body: formData,
          credentials: "same-origin",
          headers: csrfInput ? { "X-CSRFToken": csrfInput.value } : {},
        }
      );
      if (!response.ok) {
        const contentType = response.headers.get("content-type") || "";
        let errorMessage = "ساخت فایل Excel با خطا مواجه شد.";
        if (contentType.includes("application/json")) {
          const result = await response.json();
          errorMessage = result.error || errorMessage;
        }
        throw new Error(errorMessage);
      }

      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = "archive-backup-report.xlsx";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      showMessage("فایل Excel آماده و دریافت شد.", false);
    } catch (error) {
      showMessage(error.message || "ساخت فایل Excel با خطا مواجه شد.", true);
    } finally {
      elements.export.textContent = buttonText;
      elements.export.disabled = state.filtered.length === 0;
    }
  }

  elements.file.addEventListener("change", () => {
    const file = elements.file.files && elements.file.files[0];
    elements.fileName.textContent = file ? file.name : "فایلی انتخاب نشده است.";
    loadArchive(file);
  });
  [elements.search, elements.model, elements.startDate, elements.endDate].forEach((field) => {
    field.addEventListener("input", () => renderResults(true));
    field.addEventListener("change", () => renderResults(true));
  });
  elements.showMore.addEventListener("click", () => {
    state.renderedCount += PAGE_SIZE;
    renderResults(false);
  });
  elements.print.addEventListener("click", printResults);
  elements.export.addEventListener("click", exportExcel);
  window.addEventListener("pagehide", () => {
    state.file = null;
    state.records = [];
    state.filtered = [];
    state.orderDates.clear();
    elements.file.value = "";
  });
})();
