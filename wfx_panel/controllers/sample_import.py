"""Tạo Sample Order hàng loạt từ Excel, luôn đúng Division của từng dòng.

File đã kiểm tra chỉ sống trong process dưới một token 30 phút. Mỗi lượt chạy
đúng MỘT Sample Order: đổi Division nếu cần, điền form, và chỉ Save Draft khi
người dùng bật. Sample đã lưu không bao giờ chạy lại; kết quả lưu không rõ thì
khóa cả danh sách.
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from wfx_panel.panel_api import PanelAPI

from wfx_panel import constants
from wfx_panel.controllers.document_division import (
    align_division,
    with_document_division_state,
)
from wfx_panel.stores import article_library
from wfx_panel.workbooks.sample import (
    SampleWorkbookError,
    read_sample_workbook,
    rows_from_sample_list,
)

SAMPLE_IMPORT_TTL_SECONDS = 30 * 60


def _expired() -> dict[str, Any]:
    return {
        "ok": False,
        "code": "SAMPLE_IMPORT_EXPIRED",
        "message": "Danh sách Tạo Sample đã hết hạn; hãy chọn lại file.",
    }


class SampleImportController:
    def __init__(self, panel: PanelAPI) -> None:
        self._panel = panel
        self._review: dict[str, Any] | None = None
        self._old_rows: list[dict[str, Any]] = []

    def review(self, file_path: str) -> dict:
        """Kiểm tra file tại máy; chưa chạm WFX."""
        source = Path(str(file_path or "")).expanduser().resolve()

        def action() -> dict:
            try:
                orders = read_sample_workbook(source)
            except SampleWorkbookError as error:
                message = error.message
                if error.errors:
                    message = f"{message} {error.errors[0]}"
                return {
                    "ok": False,
                    "code": error.code,
                    "message": message,
                    "errors": list(error.errors),
                    "file_name": source.name,
                }
            token = uuid.uuid4().hex
            self._review = {
                "token": token,
                "used_at": time.monotonic(),
                "orders": orders,
                "saved": {},
                "stopped": None,
            }
            return {
                "ok": True,
                "code": "SAMPLE_IMPORT_REVIEW_READY",
                "message": f"File hợp lệ, có {len(orders)} Sample Order.",
                "review_token": token,
                "file_name": source.name,
                "orders": [_public_order(order) for order in orders],
            }

        return self._panel._run(
            "review_sample_import", action, {"file_name": source.name}
        )

    def clear(self, token: str) -> dict:
        if self._review and self._review["token"] == str(token or "").strip():
            self._review = None
        return {
            "ok": True,
            "code": "SAMPLE_IMPORT_CANCELLED",
            "message": "Đã đóng danh sách Tạo Sample.",
        }

    def _active(self, token: str) -> dict[str, Any] | None:
        review = self._review
        if review is None or review["token"] != str(token or "").strip():
            return None
        if time.monotonic() - review["used_at"] > SAMPLE_IMPORT_TTL_SECONDS:
            self._review = None
            return None
        review["used_at"] = time.monotonic()
        return review

    def prepare(self, token: str, index: int, auto_save: bool = False) -> dict:
        """Điền một Sample Order; mặc định để người dùng tự Save Draft."""
        review = self._active(token)
        if review is None:
            return _expired()
        try:
            position = int(index)
        except (TypeError, ValueError):
            position = -1
        if not 0 <= position < len(review["orders"]):
            return _expired()
        # Save Draft không idempotent: gọi lại chỉ nhận đúng kết quả cũ.
        if review["stopped"] is not None:
            return dict(review["stopped"])
        if position in review["saved"]:
            return dict(review["saved"][position])
        order = {
            **review["orders"][position],
            "references": self._references(review["orders"][position]),
        }
        panel = self._panel

        def action() -> dict:
            failed, division = align_division(
                panel,
                order["division"],
                reason=f"Style {order['style_code']}",
                module="Sample Order",
            )
            if failed is not None:
                return failed
            result = panel._login.prepare_sample_order(
                constants.SAMPLE_NEW_XPATH, order, auto_save, panel._log
            )
            if result.get("ok"):
                # Để lượt tự lưu chỉ hiện một toast khi xong Sample cuối.
                result["more_to_run"] = (
                    bool(auto_save) and position + 1 < len(review["orders"])
                )
            if result.get("saved"):
                review["saved"][position] = dict(result)
            elif result.get("save_uncertain"):
                review["stopped"] = dict(result)
            return with_document_division_state(result, division, label="file")

        return panel._run(
            "prepare_sample_order",
            action,
            {"division": order["division"], "auto_save": bool(auto_save)},
        )

    def _references(self, order: dict[str, Any]) -> list[str]:
        """Các mã để tìm Style trên form; WFX tìm theo Buyer Style Ref."""
        wanted = order["style_code"].casefold()
        document = article_library.load_cached(self._panel._base_dir) or {}
        known = [
            str(option.get("buyer_reference") or "").strip()
            for section in document.get("sections") or ()
            for option in section.get("options") or ()
            if str(option.get("article_code") or "").strip().casefold() == wanted
        ]
        return list(dict.fromkeys(
            item for item in (order["buyer_style_ref"], *known, order["style_code"])
            if item
        ))

    def scan_old_samples(self, buyer: str = "", style: str = "") -> dict:
        """Đọc Sample cũ của Division đang chọn để điền sẵn form Excel."""
        panel = self._panel
        values = {
            "buyer": str(buyer or "").strip(),
            "style": str(style or "").strip(),
        }
        self._old_rows = []

        def action() -> dict:
            result = panel._login.scan_sample_orders(
                constants.MODULE_BY_ID["0004_0056_4070"]["xpath"], values, panel._log
            )
            records = result.pop("rows", None) or []
            if not result.get("ok"):
                return result
            self._old_rows = rows_from_sample_list(records)
            codes = {row["style_code"] for row in self._old_rows}
            styles = len({(row["division"], row["style_code"]) for row in self._old_rows})
            # Bản nháp chưa có Sample Order No. nên không biết chắc Division.
            drafts = {
                str(record.get("StyleCode") or "").strip().upper()
                for record in records if not str(record.get("SWNNo") or "").strip()
            } - codes - {""}
            skipped = (
                f" Bỏ qua {len(drafts)} Style chỉ có Sample nháp vì chưa rõ Division."
                if drafts else ""
            )
            if not styles:
                return {
                    "ok": False,
                    "code": "MODULE_SEARCH_NO_RESULTS",
                    "message": "Không có Sample cũ nào dùng lại được cho điều kiện này."
                    + skipped,
                }
            message = f"Đã lấy {styles} Style từ Sample cũ.{skipped}"
            if result.get("truncated"):
                message += " WFX chỉ trả khoảng 100 dòng mỗi lần; thêm điều kiện nếu thiếu Style."
            return {**result, "message": message, "style_count": styles}

        return panel._run(
            "scan_sample_orders",
            action,
            {"filter_kinds": [key for key, value in values.items() if value]},
        )

    def take_old_rows(self) -> list[dict[str, Any]]:
        """Các dòng vừa đọc, chỉ dùng để ghi file; không gửi sang giao diện."""
        rows, self._old_rows = self._old_rows, []
        return rows


def _public_order(order: dict[str, Any]) -> dict[str, Any]:
    lines = order["lines"]
    return {
        "source_row": order["source_row"],
        "division_label": constants.DIVISIONS[order["division"]]["label"],
        "style_code": order["style_code"],
        "sample_type": order["sample_type"],
        "colors": list(dict.fromkeys(line["color"] for line in lines)),
        "sizes": list(dict.fromkeys(line["size"] for line in lines)),
        "total_qty": sum(line["buyer_qty"] + line["my_qty"] for line in lines),
    }
