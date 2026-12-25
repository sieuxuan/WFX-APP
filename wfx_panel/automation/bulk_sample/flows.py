"""Điểm vào: tạo một Sample Order và đọc Sample cũ để điền sẵn form Excel."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from wfx_panel.automation._common import (
    Page,
    Playwright,
    PlaywrightError,
    PlaywrightTimeoutError,
    _browser_boundary_result,
    _first_line,
    _result,
    _write_log,
    sync_playwright,
)
from wfx_panel.automation.bulk_sample.form import (
    FormDialogs,
    SampleForm,
    SampleStepError,
)
from wfx_panel.automation.modules.creation import (
    _open_sample_form,
    _wait_division_page_left,
)
from wfx_panel.automation.modules.menu import _active_wfx_page
from wfx_panel.automation.modules.sample import (
    _apply_sample_filters,
    _sample_filter_values,
)
from wfx_panel.automation.modules.search import (
    _open_list_from_menu,
    _open_list_search_context,
)
from wfx_panel.automation.runtime import AutomationCancelled
from wfx_panel.automation.search_specs import SAMPLE_SEARCH_SPEC

# WFXCommon/GetData trả tối đa chừng này dòng cho một lượt lọc.
SERVER_ROW_LIMIT = 100

_STEPS = {
    "open_new": "Mở New Sample",
    "division": "Kiểm tra Division",
    "copy_style": "Copy Style",
    "header": "Điền thông tin chung",
    "sample_type": "Thêm Sample Type",
    "sizes": "Chọn Size",
    "details": "Điền Color, Qty và ngày",
    "verify": "Đọc lại form",
    "save_draft": "Save Draft",
}


def prepare_sample_order(
    xpath: str,
    order: dict[str, Any],
    auto_save: bool = False,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Điền một Sample Order; chỉ Save Draft khi ``auto_save`` bật.

    Mọi lỗi trước Save giữ ``can_skip=True``. ``save_uncertain`` nghĩa là đã gửi
    lệnh lưu mà không đọc được câu trả lời: caller phải dừng, không chạy lại.
    """
    playwright: Playwright | None = None
    dialogs: FormDialogs | None = None
    step = "open_new"
    saving = False

    def failed(code: str, message: str) -> dict[str, Any]:
        _write_log(log, f"[SAMPLE] Dừng ở bước {step}: {code}.")
        uncertain = code == "SAMPLE_SAVE_UNCONFIRMED"
        return _result(
            False, code, message, failed_stage=step, failure_step=_STEPS[step],
            can_skip=not uncertain, save_uncertain=uncertain,
        )

    try:
        playwright = sync_playwright().start()
        _browser, page = _active_wfx_page(playwright, log)
        dialogs = FormDialogs(page)
        frame = _open_sample_form(page, xpath, log)
        form = SampleForm(page, frame, dialogs, log)
        step = "division"
        form.confirm_division(order["division"])
        step = "copy_style"
        form.copy_style(order["style_code"], order["references"])
        step = "header"
        form.fill_header(order)
        step = "sample_type"
        form.add_sample_type(order)
        step = "sizes"
        form.choose_sizes(order)
        step = "details"
        form.fill_lines(order)
        step = "verify"
        form.verify(order)
        _write_log(log, "[SAMPLE] Form khớp file và WFX cho phép lưu.")
        sample_id = ""
        if auto_save:
            step = "save_draft"
            saving = True
            sample_id = form.save_draft()
            _write_log(log, "[SAMPLE] WFX xác nhận đã lưu nháp.")
        label = f"{order['style_code']} · {order['sample_type']}"
        return _result(
            True,
            "SAMPLE_SAVED" if auto_save else "SAMPLE_FORM_READY",
            f"Đã lưu nháp Sample {label}."
            if auto_save
            else f"Đã điền Sample {label}. Hãy kiểm tra rồi bấm Save Draft trên WFX.",
            saved=auto_save,
            sample_id=sample_id,
        )
    except SampleStepError as exc:
        return failed(exc.code, exc.message)
    except AutomationCancelled:
        raise
    except Exception as exc:
        if saving:
            return failed(
                "SAMPLE_SAVE_UNCONFIRMED",
                "Mất kết nối khi đang lưu nên chưa biết WFX đã lưu hay chưa. Hãy tìm "
                "Style này trong Sample List trước khi chạy tiếp.",
            )
        expired = dialogs is not None and dialogs.login_expired
        boundary = _browser_boundary_result(
            RuntimeError("NOT_LOGGED_IN") if expired else exc, failed_stage=step
        )
        if boundary is not None:
            return boundary
        _write_log(log, f"[SAMPLE] {type(exc).__name__}: {_first_line(exc)}")
        if isinstance(exc, PlaywrightTimeoutError):
            return failed(
                "SAMPLE_NEW_NOT_READY", f"Form Sample chưa sẵn sàng: {_first_line(exc)}"
            )
        return failed(
            "SAMPLE_PREPARE_FAILED",
            f"Không điền được Sample ở bước {_STEPS[step]}. Form còn mở để kiểm tra.",
        )
    finally:
        if dialogs is not None:
            try:
                dialogs.close()
            except (PlaywrightError, KeyError):
                pass
        if playwright is not None:
            playwright.stop()


class _ListAnswers:
    """Dữ liệu Sample List mà chính WFX trả cho trang danh sách."""

    def __init__(self, page: Page) -> None:
        self._page = page
        self._responses: list[Any] = []
        page.on("response", self._keep)

    def _keep(self, response: Any) -> None:
        url = str(response.url or "").casefold()
        try:
            owner = str(response.frame.url or "").casefold()
        except PlaywrightError:
            return
        if "wfxcommon/getdata" in url and "wfxsrlist" in owner:
            self._responses.append(response)

    def latest(self) -> list[dict[str, Any]] | None:
        for response in reversed(self._responses):
            try:
                body = response.json()
            except (PlaywrightError, ValueError):
                continue
            rows = body.get("ResponseData") if isinstance(body, dict) else None
            if isinstance(rows, list) and (not rows or "SWNNo" in rows[0]):
                return rows
        return None

    def clear(self) -> None:
        self._responses.clear()

    def close(self) -> None:
        self._page.remove_listener("response", self._keep)


def scan_sample_orders(
    xpath: str,
    values: Mapping[str, str],
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Lọc Sample List và trả nguyên dữ liệu các dòng, chỉ đọc."""
    cleaned, active = _sample_filter_values(values)
    if not active:
        return _result(
            False, "QUERY_REQUIRED", "Nhập Buyer hoặc Style để lấy Sample cũ."
        )
    playwright: Playwright | None = None
    answers: _ListAnswers | None = None
    try:
        playwright = sync_playwright().start()
        _browser, page = _active_wfx_page(playwright, log)
        # Vừa đổi Division thì List mở sớm sẽ bị trang cũ mở lại đè lên.
        _wait_division_page_left(page)
        answers = _ListAnswers(page)
        rows = None
        for attempt in range(2):
            answers.clear()
            # Bộ lọc cũ còn nguyên hoặc List đang tải dở thì WFX không gửi lại
            # dữ liệu; lượt hai mở List mới.
            opener = _open_list_from_menu if attempt else _open_list_search_context
            frame = opener(page, SAMPLE_SEARCH_SPEC, xpath, log)
            answers.clear()
            _labels, settled = _apply_sample_filters(page, frame, cleaned, active, log)
            rows = answers.latest() if settled else None
            if rows is not None:
                break
        if rows is None:
            return _result(
                False, "SAMPLE_LIST_READ_FAILED",
                "WFX chưa trả dữ liệu Sample List. Hãy thử lại sau giây lát.",
            )
        _write_log(log, f"[SAMPLE] Sample List trả {len(rows)} dòng.")
        if not rows:
            return _result(
                False, "MODULE_SEARCH_NO_RESULTS",
                "Không có Sample nào khớp điều kiện đang nhập.", rows=[],
            )
        return _result(
            True, "SAMPLE_LIST_READ", f"Đã đọc {len(rows)} dòng Sample.",
            rows=rows, truncated=len(rows) >= SERVER_ROW_LIMIT,
        )
    except Exception as exc:
        boundary = _browser_boundary_result(exc)
        if boundary is not None:
            return boundary
        _write_log(log, f"[SAMPLE] {type(exc).__name__}: {_first_line(exc)}")
        return _result(
            False, "SAMPLE_LIST_READ_FAILED",
            "Chưa đọc được Sample List. Hãy thử lại sau giây lát.",
        )
    finally:
        if answers is not None:
            answers.close()
        if playwright is not None:
            playwright.stop()
