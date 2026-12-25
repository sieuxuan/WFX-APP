"use strict";
// Tạo Sample Order hàng loạt từ Excel: lấy form, kiểm tra file, chạy từng Sample.
// Một phần của panel UI — các file trong thư mục này chia chung global
// scope và chạy theo đúng thứ tự index.html khai báo.

// Lượt đang mở: {review, index, awaitingSave, failure, outcomes, run}.
let sampleBulk = null;

function showSampleView(view, { focus = true } = {}) {
  const selected = view === "bulk" ? "bulk" : "lookup";
  $$("[data-sample-view]").forEach((button) => {
    const active = button.dataset.sampleView === selected;
    button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
  });
  $$("[data-sample-pane]").forEach((pane) => {
    pane.hidden = pane.dataset.samplePane !== selected;
  });
  if (focus) {
    const target = selected === "bulk" ? ".sample-bulk-buyer" : ".sample-no-query";
    setTimeout(() => $(target)?.focus(), 0);
  }
}

function currentSampleOrder() {
  return sampleBulk?.review.orders[sampleBulk.index] || null;
}

function sampleBulkAutoSave() {
  return $(".sample-bulk-autosave-input").checked === true;
}

function renderSampleBulk() {
  $(".sample-bulk-setup").hidden = Boolean(sampleBulk);
  $(".sample-bulk-review").hidden = !sampleBulk;
  $(".sample-bulk-autosave").hidden = Boolean(sampleBulk) && !currentSampleOrder();
  if (!sampleBulk) return;
  const { review, index, awaitingSave, failure, outcomes } = sampleBulk;
  const order = currentSampleOrder();
  const count = review.orders.length;
  const file = $(".sample-bulk-file");
  file.textContent = review.file_name || "";
  file.dataset.tooltip = file.textContent;
  $(".sample-bulk-progress").textContent = order
    ? `Sample ${index + 1}/${count} · Dòng Excel ${order.source_row}`
    : `Đã xử lý ${outcomes.length}/${count} Sample`;
  const saved = outcomes.filter((item) => item.status === "auto").length;
  const confirmed = outcomes.filter((item) => item.status === "manual").length;
  const summary = $(".sample-bulk-summary");
  if (order) {
    const division = document.createElement("strong");
    division.className = "sample-bulk-division";
    division.textContent = order.division_label;
    summary.replaceChildren(
      division,
      ` ${order.style_code} · ${order.sample_type} · ${order.colors.join(", ")}`
        + ` · Size ${order.sizes.join(", ")} · ${order.total_qty} pcs`,
    );
  } else {
    summary.textContent = [
      saved ? `App đã lưu nháp ${saved} Sample` : "",
      confirmed ? `Bạn đã xác nhận lưu ${confirmed} Sample` : "",
    ].filter(Boolean).join(" · ");
  }
  summary.hidden = !order && !summary.textContent;
  const instruction = $(".sample-bulk-instruction");
  instruction.textContent = failure?.message
    || (awaitingSave ? "Kiểm tra form rồi bấm Save Draft trên WFX." : "");
  instruction.hidden = !instruction.textContent;
  instruction.classList.toggle("has-error", Boolean(failure));
  const skipped = outcomes.filter((item) => item.status === "skipped");
  const report = $(".sample-bulk-skipped");
  report.hidden = !skipped.length || Boolean(order && !failure?.saveUncertain);
  if (!report.hidden) {
    report.querySelector("summary").textContent = `Bỏ qua ${skipped.length} Sample`;
    report.querySelector("ul").replaceChildren(...skipped.map((item) => {
      const entry = document.createElement("li");
      entry.textContent = `Dòng Excel ${item.sourceRow} · ${item.reason}`;
      return entry;
    }));
  }
  const run = $('[data-module-action="sample-bulk-run"]');
  run.hidden = !order || Boolean(failure?.saveUncertain);
  if (awaitingSave) {
    run.textContent = index + 1 < count ? "Đã lưu, điền Sample kế" : "Đã lưu, kết thúc";
  } else if (failure) {
    run.textContent = "Thử lại";
  } else {
    run.textContent = sampleBulkAutoSave() ? "Điền và lưu nháp tất cả" : "Điền Sample này";
  }
  const skip = $('[data-module-action="sample-bulk-skip"]');
  skip.hidden = !order || Boolean(failure?.saveUncertain) || (!awaitingSave && !failure);
  skip.textContent = awaitingSave ? "Bỏ qua, chưa lưu" : "Bỏ qua";
}

async function downloadSampleForm(fromOldSamples) {
  const values = fromOldSamples
    ? [$(".sample-bulk-buyer").value.trim(), $(".sample-bulk-style").value.trim()]
    : [];
  return call("download_sample_template", ...values);
}

async function importSampleOrders() {
  const selected = await callQuiet("choose_sample_import_file");
  if (!selected?.ok) {
    if (selected?.code !== "SAMPLE_FILE_DIALOG_CANCELLED") handleResult(selected);
    return selected;
  }
  const review = await call("review_sample_import", selected.file_path);
  if (review?.code === "SAMPLE_IMPORT_REVIEW_READY") {
    sampleBulk = {
      review, index: 0, awaitingSave: false, failure: null, outcomes: [], run: 0,
    };
    renderSampleBulk();
  }
  return review;
}

async function closeSampleBulk() {
  const token = sampleBulk?.review.review_token;
  sampleBulk = null;
  renderSampleBulk();
  if (token) await callQuiet("clear_sample_import", token);
}

function finishSampleOrder(status, reason = "") {
  sampleBulk.outcomes.push({
    sourceRow: currentSampleOrder().source_row, status, reason,
  });
  sampleBulk.index += 1;
  sampleBulk.awaitingSave = false;
  sampleBulk.failure = null;
  renderSampleBulk();
}

function skipSampleOrder() {
  if (!currentSampleOrder() || sampleBulk.failure?.saveUncertain) return;
  finishSampleOrder(
    "skipped", sampleBulk.failure?.message || "Bạn xác nhận Sample này chưa lưu.",
  );
}

// Tự lưu nháp thì chạy liền tới hết danh sách; tắt thì dừng sau mỗi form để
// người dùng kiểm tra. Lỗi nào cũng dừng ngay tại Sample đó.
async function runSampleBulk() {
  if (!currentSampleOrder() || sampleBulk.failure?.saveUncertain) return null;
  if (sampleBulk.awaitingSave) finishSampleOrder("manual");
  const bulk = sampleBulk;
  // Lượt bấm sau thay lượt trước: Promise của pywebview có thể về rất muộn.
  const run = bulk.run += 1;
  let result = null;
  while (currentSampleOrder()) {
    bulk.failure = null;
    renderSampleBulk();
    result = await call(
      "prepare_sample_order",
      bulk.review.review_token, bulk.index, sampleBulkAutoSave(),
    );
    if (sampleBulk !== bulk || bulk.run !== run) return result;
    if (result?.ok && result.saved) {
      finishSampleOrder("auto");
      continue;
    }
    bulk.awaitingSave = result?.ok === true;
    if (!bulk.awaitingSave) {
      bulk.failure = {
        saveUncertain: result?.save_uncertain === true,
        message: result?.message
          || "Chưa nhận được kết quả. Bấm Thử lại; Sample đã lưu sẽ không bị tạo thêm.",
      };
    }
    break;
  }
  renderSampleBulk();
  return result;
}
