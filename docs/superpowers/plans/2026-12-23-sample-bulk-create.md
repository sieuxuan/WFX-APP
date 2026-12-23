# Tạo Sample hàng loạt — kế hoạch triển khai

**Mục tiêu:** nhập một file Excel, app tạo lần lượt từng Sample Order (Save Draft), đúng Division.

**Kiến trúc:** `workbooks/sample.py` đọc/xuất form (Python thuần) → `controllers/sample_import.py`
giữ review 30 phút và đổi Division → `automation/bulk_sample/` điền form WFX và đọc lại.

**Đặc tả:** `docs/superpowers/specs/2026-12-23-sample-bulk-create-design.md`

## Ràng buộc chung

- Không bấm Confirm. Save Draft tối đa một lần mỗi Sample, trong `cancellation_deferred()`.
- Chưa rõ đã lưu hay chưa: `SAMPLE_SAVE_UNCONFIRMED`, dừng cả lượt, không tự chạy lại.
- Form phải có `ExecutionDivisionCode` đúng `constants.DIVISIONS[key]["folder_id"]`.
- `ArticleID` sau Copy Style phải > 0 và trùng `StyleID` của Style Code trong file.

## Các trường hợp dễ sai cần có test

1. Excel tự đổi Size `10-12` thành ngày → báo lỗi dòng, không ghi ngày vào Size.
2. Một Buyer Style Ref có hai Style Code → chỉ chọn đúng Style Code trong file.
3. Form đang mở ở Division khác → dừng trước khi điền.
4. Color không có trong Style → dừng dòng, nêu tên Color.
5. Dòng thiếu Sample Type ở đầu file → báo lỗi, không kế thừa từ đâu.

## Việc

1. `workbooks/sample.py`: `write_sample_template(path, rows=(), articles=…)`,
   `read_sample_workbook(path) -> list[dict]` (mỗi dict là một Sample Order có `lines`).
   Test: `tests/test_sample_workbook.py`.
2. `automation/bulk_sample/`: `prepare_sample_order(xpath, order, auto_save, log)`,
   `scan_sample_orders(xpath, values, log)`; sửa `open_sample_new`.
   Test: `tests/test_bulk_sample.py` chạy trên trang giả bằng Chromium thật.
3. `controllers/sample_import.py` + bridge, dialog, nhãn, mã lỗi.
   Test: `tests/test_sample_import_controller.py`.
4. Giao diện: thẻ `Tạo hàng loạt` trong module Sample Order.
5. Manual, CLAUDE.md, `docs/USER_FEATURES.md`.
6. Toàn bộ test, `ruff check .`, thử điền trên WFX thật (không Save khi chưa được đồng ý).
