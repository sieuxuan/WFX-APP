"use strict";
// Upload Consumption: một file Excel vào folder CONSUMPTION của nhiều Style.
// Một phần của panel UI — các file trong thư mục này chia chung global
// scope và chạy theo đúng thứ tự index.html khai báo.

const CONSUMPTION_DONE = ["uploaded", "exists"];
const CONSUMPTION_BAD = ["failed", "unconfirmed"];
const CONSUMPTION_LABELS = {
  uploaded: "Đã upload",
  exists: "Đã có sẵn",
  failed: "Lỗi",
  unconfirmed: "Chưa rõ kết quả",
};
let consumptionFile = null;
// Mỗi dòng: code, name, season, selected, status ("" khi chưa chạy), message.
let consumptionStyles = [];
let consumptionErrors = [];
// Progress đi đường khác với kết quả; chỉ nhận khi lượt upload đang chạy.
let consumptionRunning = false;

function setConsumptionStyles(styles, errors = []) {
  consumptionStyles = (Array.isArray(styles) ? styles : []).map((style) => ({
    code: String(style.code || ""),
    name: String(style.name || ""),
    season: String(style.season || ""),
    selected: true,
    status: "",
    message: "",
  }));
  consumptionErrors = Array.isArray(errors) ? errors : [];
  $(".consumption-filter").value = "";
  $(".consumption-progress").textContent = "";
  renderConsumption();
}

function visibleConsumptionStyles() {
  const query = normalizeCatalogSearch($(".consumption-filter")?.value);
  if (!query) return consumptionStyles;
  return consumptionStyles.filter((style) =>
    normalizeCatalogSearch(`${style.code} ${style.name}`).includes(query));
}

function consumptionQueue(retry) {
  return consumptionStyles.filter((style) => (retry
    ? CONSUMPTION_BAD.includes(style.status)
    : style.selected && !style.status));
}

function consumptionSummary() {
  const count = (status) =>
    consumptionStyles.filter((style) => style.status === status).length;
  return Object.entries(CONSUMPTION_LABELS)
    .map(([status, label]) => [count(status), label.toLocaleLowerCase("vi")])
    .filter(([total]) => total)
    .map(([total, label]) => `${total} ${label}`)
    .join(" · ");
}

function renderConsumption() {
  const file = $(".consumption-file-name");
  file.textContent = consumptionFile ? consumptionFile.name : "Chưa chọn file";
  const visible = visibleConsumptionStyles();
  $(".consumption-list").innerHTML = visible.map((style) => `
    <label class="consumption-row" data-status="${escapeHtml(style.status)}">
      <input type="checkbox" data-consumption-code="${escapeHtml(style.code)}"
        ${style.selected ? "checked" : ""} />
      <span>
        <strong>${escapeHtml(style.code)}</strong>
        <small>${escapeHtml(style.name || style.season || "")}</small>
        ${style.message ? `<em>${escapeHtml(style.message)}</em>` : ""}
      </span>
      ${style.status
        ? `<b>${escapeHtml(CONSUMPTION_LABELS[style.status] || style.status)}</b>`
        : ""}
    </label>`).join("")
    || '<p class="consumption-empty">Không có Style khớp nội dung tìm.</p>';
  $(".consumption-styles").hidden = !consumptionStyles.length;
  const errors = $(".consumption-errors");
  errors.hidden = !consumptionErrors.length;
  errors.querySelector("summary").textContent =
    `${consumptionErrors.length} dòng chưa nhận được`;
  errors.querySelector("ul").innerHTML = consumptionErrors
    .map((text) => `<li>${escapeHtml(text)}</li>`).join("");
  $(".consumption-summary").textContent = consumptionSummary();
  syncConsumptionActions();
}

function syncConsumptionActions() {
  if (!$(".consumption-start")) return;
  const pending = consumptionQueue(false).length;
  const bad = consumptionQueue(true).length;
  const started = consumptionStyles.some((style) => style.status);
  $(".consumption-start").textContent = pending
    ? `${started ? "Chạy tiếp" : "Bắt đầu upload"} ${pending} Style`
    : "Bắt đầu upload";
  $(".consumption-start").disabled = busy || !consumptionFile || !pending;
  $(".consumption-retry").hidden = !bad;
  $(".consumption-retry").textContent = `Chạy lại ${bad} dòng lỗi`;
  $(".consumption-retry").disabled = busy || !consumptionFile;
  $('[data-consumption-action="scan"]').disabled =
    busy || $(".consumption-season").value.trim().length < 2;
  const visible = visibleConsumptionStyles();
  const chosen = visible.filter((style) => style.selected).length;
  const all = $(".consumption-all");
  all.checked = Boolean(visible.length) && chosen === visible.length;
  all.indeterminate = chosen > 0 && chosen < visible.length;
  $(".consumption-count").textContent =
    `${consumptionStyles.filter((style) => style.selected).length}`
    + `/${consumptionStyles.length} Style`;
}

function toggleConsumptionStyle(event) {
  const box = event.target.closest("[data-consumption-code]");
  if (!box) return;
  const style = consumptionStyles.find(
    (item) => item.code === box.dataset.consumptionCode,
  );
  if (style) style.selected = box.checked;
  syncConsumptionActions();
}

function toggleAllConsumptionStyles(event) {
  // Chỉ đổi các Style đang hiện, để lọc rồi bỏ chọn cả nhóm.
  visibleConsumptionStyles().forEach((style) => {
    style.selected = event.target.checked;
  });
  renderConsumption();
}

function resetConsumptionStatuses() {
  consumptionStyles.forEach((style) => {
    style.status = "";
    style.message = "";
  });
  $(".consumption-progress").textContent = "";
}

async function chooseConsumptionFile() {
  const selected = await callQuiet("choose_consumption_file");
  if (!selected?.ok) {
    if (selected?.code !== "CONSUMPTION_FILE_DIALOG_CANCELLED") {
      setStatus("error", selected?.message || "Không chọn được file.");
    }
    return selected;
  }
  consumptionFile = { path: selected.file_path, name: selected.file_name };
  // File khác thì kết quả của file trước không còn nghĩa.
  resetConsumptionStatuses();
  renderConsumption();
  return selected;
}

async function scanConsumptionSeason() {
  const season = $(".consumption-season").value.trim();
  if (season.length < 2) return null;
  const result = await call("scan_consumption_season", season);
  if (result?.ok) setConsumptionStyles(result.styles);
  return result;
}

async function importConsumptionStyles() {
  const selected = await callQuiet("choose_consumption_list_file");
  if (!selected?.ok) {
    if (selected?.code !== "CONSUMPTION_FILE_DIALOG_CANCELLED") {
      setStatus("error", selected?.message || "Không chọn được file.");
    }
    return selected;
  }
  const result = await callQuiet("import_consumption_styles", selected.file_path);
  if (!result) return null;
  setStatus(
    result.ok ? (result.errors?.length ? "warning" : "success") : "error",
    result.message || "",
  );
  if (result.ok) {
    setConsumptionStyles(result.styles, result.errors);
  } else {
    // Giữ danh sách đang có; chỉ hiện các dòng hỏng của file vừa chọn.
    consumptionErrors = Array.isArray(result.errors) ? result.errors : [];
    renderConsumption();
  }
  return result;
}

async function downloadConsumptionTemplate() {
  const result = await callQuiet("download_consumption_template");
  if (result && result.code !== "CONSUMPTION_FILE_DIALOG_CANCELLED") {
    setStatus(result.ok ? "success" : "error", result.message || "");
  }
  return result;
}

async function startConsumptionUpload(retry = false) {
  const codes = consumptionQueue(retry).map((style) => style.code);
  if (!consumptionFile || !codes.length) return null;
  consumptionRunning = true;
  try {
    return await call(
      "start_consumption_upload",
      consumptionFile.path,
      $(".consumption-comment").value.trim(),
      codes,
    );
  } finally {
    consumptionRunning = false;
  }
}

function updateConsumptionProgress(progress) {
  if (!consumptionRunning) return;
  $(".consumption-progress").textContent = progress.message || "";
  setStatus("neutral", progress.message || "");
}

// Gọi từ handleResult nên vẫn cập nhật khi Promise pywebview bị kẹt.
function applyConsumptionResult(result) {
  if (!Array.isArray(result?.rows)) return;
  consumptionRunning = false;
  const rows = new Map(
    result.rows.map((row) => [String(row.code).toLocaleLowerCase("vi"), row]),
  );
  consumptionStyles.forEach((style) => {
    const row = rows.get(style.code.toLocaleLowerCase("vi"));
    if (!row) return;
    style.status = String(row.status || "");
    style.message = String(row.message || "");
  });
  $(".consumption-progress").textContent = "";
  renderConsumption();
}

const consumptionActions = {
  file: () => chooseConsumptionFile(),
  scan: () => scanConsumptionSeason(),
  template: () => downloadConsumptionTemplate(),
  import: () => importConsumptionStyles(),
  start: () => startConsumptionUpload(false),
  retry: () => startConsumptionUpload(true),
};
