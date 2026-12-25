"""Các bước điền form New Sample Order; mỗi bước xác nhận dữ liệu WFX đã nhận."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from wfx_panel.automation._common import (
    Frame,
    Page,
    PlaywrightError,
    _first_line,
    _wait,
    _write_log,
    time,
)
from wfx_panel.automation.browser import _is_login_expired_alert
from wfx_panel.automation.bulk_sample import scripts
from wfx_panel.automation.runtime import cancellation_deferred, note_login_expired
from wfx_panel.constants import DIVISIONS

STEP_TIMEOUT_S = 15.0
SAVE_TIMEOUT_S = 90.0
# Địa chỉ My Company của Sample đã có ở từng Division.
COMPANY_ADDRESSES = {
    "woven": "PSHK-KOWLOON-BILL-ADD",
    "knit": "PRO SPORTS - KNIT HANOI-Hanoi-COM-ADD",
    "pssg": "Pro Sports - Singapore-Singapore-COM-ADD",
}
_DATE_COLUMNS = {
    "buyer_date": "colBuyerRequiredDate",
    "my_date": "colMyRequiredDate",
    "rm_date": "colPriorityDate",
}


class SampleStepError(RuntimeError):
    """Một bước không xác nhận được; ``message`` là câu cho người dùng."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class FormDialogs:
    """Hộp thoại gốc của trình duyệt trong lúc app điền một Sample.

    ``confirm`` luôn trả lời Hủy: app không tự đồng ý điều người dùng chưa đọc.
    ``beforeunload`` được cho qua vì chính người dùng bấm chuyển Sample kế.
    """

    def __init__(self, page: Page) -> None:
        self.messages: list[str] = []
        self.login_expired = False
        self._page = page
        page.on("dialog", self._handle)

    def _handle(self, dialog: Any) -> None:
        if _is_login_expired_alert(dialog):
            self.login_expired = True
            note_login_expired()
        elif dialog.type != "beforeunload":
            self.messages.append(" ".join(str(dialog.message or "").split()))
        try:
            if dialog.type in {"confirm", "prompt"}:
                dialog.dismiss()
            else:
                dialog.accept()
        except PlaywrightError:
            pass

    def close(self) -> None:
        self._page.remove_listener("dialog", self._handle)


class SampleForm:
    def __init__(
        self,
        page: Page,
        frame: Frame,
        dialogs: FormDialogs,
        log: Callable[[str], None],
    ) -> None:
        self._page = page
        self._frame = frame
        self._dialogs = dialogs
        self._log = log
        self._article_id = ""
        self._type_id = ""
        self._size_codes: dict[str, str] = {}
        self._color_codes: dict[str, str] = {}
        frame.evaluate(scripts.WATCH_MESSAGES_JS)

    def _wfx_said(self) -> str:
        """Câu WFX vừa báo, để ghép vào lỗi của app."""
        texts = [*self._dialogs.messages]
        self._dialogs.messages.clear()
        try:
            texts += self._frame.evaluate(scripts.TAKE_MESSAGES_JS)
        except PlaywrightError:
            pass
        return f" WFX báo: {' / '.join(dict.fromkeys(texts))}" if texts else ""

    def _poll(self, script: str, argument: Any, label: str) -> dict[str, Any]:
        """Chạy ``script`` tới khi có kết quả rõ ràng."""
        deadline = time.monotonic() + STEP_TIMEOUT_S
        absent_since: float | None = None
        while True:
            if self._dialogs.login_expired:
                raise RuntimeError("NOT_LOGGED_IN")
            state = self._frame.evaluate(script, argument)
            now = time.monotonic()
            status = state["status"]
            if status == "ok":
                return state
            if status in {"absent", "ambiguous"}:
                # Danh sách có thể còn đang nạp thêm; chờ một nhịp rồi mới kết luận.
                absent_since = absent_since or now
                if now - absent_since >= 1.0:
                    return state
            elif status in {"missing", "refused"} or now >= deadline:
                raise SampleStepError(
                    "SAMPLE_FIELD_NOT_CONFIRMED",
                    f"WFX chưa nhận {label}.{self._wfx_said()}",
                )
            _wait(self._page, 200)

    def _select(
        self, field_id: str, label: str, wanted: list[str], *, single: bool = False
    ) -> None:
        state = self._poll(
            scripts.SELECT_JS,
            {"id": field_id, "wanted": wanted, "single": single},
            f"{label} {wanted[0]}",
        )
        if state["status"] != "ok":
            raise _not_found(label, wanted[0], state["options"])

    def confirm_division(self, division: str) -> None:
        expected = DIVISIONS[division]
        actual = self._frame.evaluate(scripts.FORM_STATE_JS)["division"]
        if actual != expected["folder_id"]:
            opened = next(
                (item["label"] for item in DIVISIONS.values()
                 if item["folder_id"] == actual),
                "khác",
            )
            raise SampleStepError(
                "SAMPLE_DIVISION_MISMATCH",
                f"Form Sample đang ở Division {opened}, file yêu cầu "
                f"{expected['label']}. App đã dừng trước khi điền.",
            )

    def copy_style(self, style_code: str, references: list[str]) -> None:
        """Copy Style giữ nguyên ArticleID, không tạo Style mới."""
        found = None
        for reference in references:
            self._frame.evaluate(
                scripts.FILL_TEXT_JS, {"id": "txtArticleCode", "value": reference}
            )
            self._frame.evaluate(scripts.SEARCH_STYLE_JS)
            rows = self._style_rows()
            found = next(
                (row for row in rows if row["code"].casefold() == style_code.casefold()),
                None,
            )
            _write_log(
                self._log,
                f"[SAMPLE] Tìm Style: {len(rows)} dòng, "
                f"{'có' if found else 'không có'} Style Code trong file.",
            )
            if found:
                break
        if not found:
            raise SampleStepError(
                "SAMPLE_CREATE_STYLE_NOT_FOUND",
                f"Không tìm thấy Style {style_code} trên form Sample. Hãy điền đúng "
                "Buyer Style Ref của Style này trong file rồi thử lại.",
            )
        if self._frame.evaluate(scripts.COPY_STYLE_JS, found["id"]):
            raise SampleStepError(
                "SAMPLE_FIELD_NOT_CONFIRMED", f"Không chọn được Style {style_code} để copy."
            )
        self._until(
            scripts.COPY_STYLE_MENU_JS, "Không mở được menu Copy Style của WFX."
        )
        self._until(
            f"id => ({scripts.FORM_STATE_JS})().article_id === id",
            f"WFX chưa gắn đúng Style {style_code} vào Sample.",
            found["id"],
        )
        if not found["id"].isdigit() or int(found["id"]) <= 0:
            raise SampleStepError(
                "SAMPLE_FIELD_NOT_CONFIRMED", f"Style {style_code} không có mã hợp lệ."
            )
        self._article_id = found["id"]

    def _style_rows(self) -> list[dict[str, str]]:
        deadline = time.monotonic() + STEP_TIMEOUT_S * 2
        while time.monotonic() < deadline:
            if self._dialogs.login_expired:
                raise RuntimeError("NOT_LOGGED_IN")
            rows = self._frame.evaluate(scripts.STYLE_ROWS_JS)
            if rows is not None:
                return rows
            _wait(self._page, 200)
        raise SampleStepError(
            "SAMPLE_FIELD_NOT_CONFIRMED",
            f"WFX chưa trả danh sách Style.{self._wfx_said()}",
        )

    def _until(self, script: str, failure: str, argument: Any = None) -> None:
        deadline = time.monotonic() + STEP_TIMEOUT_S
        while not self._frame.evaluate(script, argument):
            if self._dialogs.login_expired:
                raise RuntimeError("NOT_LOGGED_IN")
            if time.monotonic() >= deadline:
                raise SampleStepError(
                    "SAMPLE_FIELD_NOT_CONFIRMED", failure + self._wfx_said()
                )
            _wait(self._page, 200)

    def _ensure_sub_category(self, wanted: str) -> None:
        """Điền Product Group/Sub Category khi Copy Style không mang theo.

        MD Remark và Sample Type phụ thuộc trường này. Giá trị WFX đã lấy từ
        Style thì giữ nguyên.
        """
        field_id, label = "ddlProductSubCategory", "Product Group/Sub Category"
        if self._frame.evaluate(scripts.SELECTED_TEXT_JS, field_id):
            return
        if wanted:
            # Sample List ghi "TOP-TEE", form ghi "TOP - TEE".
            group, dash, rest = wanted.partition("-")
            spaced = f"{group.strip()} - {rest.strip()}" if dash else wanted
            self._select(field_id, label, [wanted, spaced])
            return
        state = self._poll(
            scripts.SELECT_JS, {"id": field_id, "wanted": [], "single": False}, label
        )
        raise SampleStepError(
            "SAMPLE_OPTION_NOT_FOUND",
            f"WFX không tự điền {label} cho Style này. Hãy điền cột {label} trong "
            f"file. Đang có: {', '.join(state['options'][:12])}.",
        )

    def fill_header(self, order: dict[str, Any]) -> None:
        self._ensure_sub_category(order["sub_category"])
        self._select("ddlGender", "MD Remark", [order["md_remark"]])
        self._select(
            "ddlEmbroidaryType", "Embroidery/printing/washing", [order["embroidery"]]
        )
        self._select(
            "ddlMyCompanyAddress", "My Company Address",
            [COMPANY_ADDRESSES[order["division"]]], single=True,
        )
        if order["assign_to"]:
            self._select("ddlAssignUserName", "Assign To", [order["assign_to"]])
        if order["sample_category"]:
            self._select(
                "ddlSampleCategory", "Sample Category", [order["sample_category"]]
            )
        for field_id, key in (("txtBuyerRemarks", "buyer_remarks"), ("txtRemarks", "comments")):
            if order[key]:
                self._until(
                    scripts.FILL_TEXT_JS, "Không điền được ghi chú.",
                    {"id": field_id, "value": order[key]},
                )

    def add_sample_type(self, order: dict[str, Any]) -> None:
        self._frame.evaluate(scripts.OPEN_TYPES_JS)
        state = self._poll(scripts.PICK_TYPE_JS, order["sample_type"], "Sample Type")
        if state["status"] != "ok":
            raise _not_found("Sample Type", order["sample_type"], state["options"])
        self._type_id = state["type_id"]
        self._until(
            f"() => ({scripts.ROW_COUNT_JS})() === 1",
            "WFX chưa thêm Sample Type vào bảng chi tiết.",
        )
        # Danh sách Invoicing Company chỉ nạp sau khi đã có Sample Type.
        self._select(
            "ddlInvoicingCompany", "Buyer Invoicing Company",
            [DIVISIONS[order["division"]]["member_company_code"], "My Company"],
            single=True,
        )

    def choose_sizes(self, order: dict[str, Any]) -> None:
        sizes = list(dict.fromkeys(line["size"] for line in order["lines"]))
        state = self._poll(scripts.SIZES_JS, sizes, "Size")
        if state["status"] != "ok":
            raise _not_found("Size", ", ".join(state["lost"]), state["options"])
        self._size_codes = dict(zip(sizes, state["codes"], strict=True))

    def fill_lines(self, order: dict[str, Any]) -> None:
        for index, lines in enumerate(_lines_by_color(order)):
            if index:
                # Dòng Color mới nằm ngay dưới dòng vừa bấm.
                if not self._frame.evaluate(scripts.ADD_COLOR_ROW_JS, index - 1):
                    raise SampleStepError(
                        "SAMPLE_FIELD_NOT_CONFIRMED", "Không thêm được dòng Color."
                    )
                self._until(
                    f"count => ({scripts.ROW_COUNT_JS})() === count",
                    "WFX chưa thêm dòng Color.", index + 1,
                )
            color = lines[0]["color"]
            state = self._poll(
                scripts.COLOR_JS, {"index": index, "wanted": color}, f"Color {color}"
            )
            if state["status"] == "ambiguous":
                raise SampleStepError(
                    "SAMPLE_OPTION_NOT_FOUND",
                    f"Color {color} khớp nhiều dòng: {', '.join(state['options'][:5])}. "
                    "Hãy ghi mã Color trong file.",
                )
            if state["status"] != "ok":
                raise _not_found("Color", color, state["options"])
            self._color_codes[color.casefold()] = state["code"]
            quantities = {}
            for line in lines:
                code = self._size_codes[line["size"]]
                quantities[f"colBuyerQty{code}"] = line["buyer_qty"]
                quantities[f"colMyQty{code}"] = line["my_qty"]
            self._frame.evaluate(scripts.LINE_JS, {
                "index": index,
                "dates": {
                    column: lines[0][key] for key, column in _DATE_COLUMNS.items()
                },
                "quantities": quantities,
            })

        if not self._frame.evaluate(scripts.CHARGE_JS, order["charge_price"]):
            raise SampleStepError(
                "SAMPLE_VALIDATION_FAILED",
                "WFX tính phí Sample này cho Buyer nên bắt buộc có giá. Hãy điền cột "
                "Chargeable Price trong file."
                if not order["charge_price"]
                else f"WFX chưa nhận Chargeable Price {order['charge_price']}."
                f"{self._wfx_said()}",
            )

    def verify(self, order: dict[str, Any]) -> None:
        """Đọc lại toàn bộ form và so với file trước khi cho phép lưu."""
        actual = self._frame.evaluate(
            scripts.READ_BACK_JS, list(self._size_codes.values())
        )
        wrong = []
        if actual["division"] != DIVISIONS[order["division"]]["folder_id"]:
            wrong.append("Division")
        if actual["article_id"] != self._article_id:
            wrong.append("Style")
        for key, label in (
            ("md_remark", "MD Remark"), ("embroidery", "Embroidery"),
            ("assign_to", "Assign To"), ("sample_category", "Sample Category"),
            ("buyer_remarks", "Buyer Remarks"), ("comments", "Comments"),
        ):
            if order[key] and actual[key].casefold() != order[key].casefold():
                wrong.append(label)
        if actual["sizes"] != sorted(self._size_codes.values()):
            wrong.append("Size")
        groups = _lines_by_color(order)
        if len(actual["rows"]) != len(groups):
            wrong.append("số dòng Color")
        for row, lines in zip(actual["rows"], groups, strict=False):
            color = lines[0]["color"]
            if row["color_code"] != self._color_codes[color.casefold()]:
                wrong.append(f"Color {color}")
            if row["type_id"] != self._type_id:
                wrong.append("Sample Type")
            if any(row[key] != lines[0][key] for key in _DATE_COLUMNS):
                wrong.append(f"ngày của Color {color}")
            expected = {code: [0, 0] for code in self._size_codes.values()}
            for line in lines:
                expected[self._size_codes[line["size"]]] = [
                    line["buyer_qty"], line["my_qty"],
                ]
            total = sum(sum(pair) for pair in expected.values())
            if row["quantities"] != expected or row["total"] != total:
                wrong.append(f"Qty của Color {color}")
        if wrong:
            raise SampleStepError(
                "SAMPLE_FIELD_NOT_CONFIRMED",
                f"Form WFX chưa giữ đúng: {', '.join(dict.fromkeys(wrong))}."
                f"{self._wfx_said()}",
            )
        if not self._frame.evaluate(scripts.VALIDATE_JS):
            raise SampleStepError(
                "SAMPLE_VALIDATION_FAILED",
                f"WFX chưa cho lưu Sample này.{self._wfx_said()}",
            )

    def save_draft(self) -> str:
        """Bấm Save Draft đúng một lần và chờ WFX trả lời; trả SRMainID."""
        with cancellation_deferred():
            if not self._frame.evaluate(scripts.SAVE_DRAFT_JS):
                raise SampleStepError(
                    "SAMPLE_SAVE_REFUSED", "Không thấy nút Save Draft trên form."
                )
            return self._wait_saved()

    def _wait_saved(self) -> str:
        deadline = time.monotonic() + SAVE_TIMEOUT_S
        state = None
        idle_since: float | None = None
        while time.monotonic() < deadline:
            try:
                state = self._page.evaluate(scripts.SAVE_STATE_JS) or state
            except PlaywrightError as exc:
                if self._page.is_closed():
                    break
                _write_log(self._log, f"[SAMPLE] Đọc kết quả lưu: {_first_line(exc)}")
            if state and state["done"]:
                if state["error"]:
                    raise SampleStepError(
                        "SAMPLE_SAVE_REFUSED", f"WFX từ chối lưu: {state['error']}"
                    )
                return state["id"]
            if state and state.get("clicked"):
                idle_since = idle_since or time.monotonic()
                if time.monotonic() - idle_since >= 3:
                    if state["called"]:
                        # Đã gửi lệnh lưu nhưng câu trả lời không đọc được.
                        break
                    raise SampleStepError(
                        "SAMPLE_SAVE_REFUSED",
                        f"WFX chưa gửi lệnh lưu.{self._wfx_said()}",
                    )
            try:
                _wait(self._page, 200)
            except PlaywrightError:
                break
        raise SampleStepError(
            "SAMPLE_SAVE_UNCONFIRMED",
            "Chưa xác nhận được WFX đã lưu hay chưa. Hãy tìm Style này trong Sample "
            "List trước khi chạy tiếp.",
        )


def _lines_by_color(order: dict[str, Any]) -> list[list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for line in order["lines"]:
        groups.setdefault(line["color"].casefold(), []).append(line)
    return list(groups.values())


def _not_found(label: str, value: str, options: list[str]) -> SampleStepError:
    shown = ", ".join(options[:12]) + ("…" if len(options) > 12 else "")
    return SampleStepError(
        "SAMPLE_OPTION_NOT_FOUND",
        f"WFX không có {label} {value} cho Style này. Đang có: {shown}.",
    )
