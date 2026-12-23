"""Toast báo tác vụ xong, dù panel đang mở, đang thu hay user ở cửa sổ khác.

Tray sẵn sàng thì dùng notification native để khỏi tốn thêm một WebView2
ẩn và vẫn lưu ở Notification Center; tray chưa sẵn sàng thì giữ thông báo
mới nhất rồi phát ngay sau callback setup. Toast không được lấy focus."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from wfx_panel.panel_app import PanelApp

from wfx_panel.app.layout import NOTIFICATION_ACTION_LABELS


class NotificationController:
    def __init__(self, app: PanelApp) -> None:
        self._app = app


    def _hide_notification(self) -> None:
        app = self._app
        app._pending_native_notification = None
        if app.tray is not None:
            try:
                app.tray.remove_notification()
            except Exception:
                pass

    def _notify_native(self, message: str, title: str) -> bool:
        app = self._app
        if app.tray is None or not app._tray_ready.is_set():
            app._pending_native_notification = (message, title)
            return True
        try:
            app.tray.notify(message, title)
            return True
        except Exception as error:
            app.api._log(
                "[NOTIFICATION] Windows toast lỗi: "
                f"{type(error).__name__}: {error}"
            )
            return False

    def _show_notification(
        self,
        result: dict,
        *,
        method: str = "",
        elapsed: float | None = None,
    ) -> bool:
        app = self._app
        if not app._toast_enabled:
            return False
        # Style có danh sách tương tác trong panel. Khi mở WFX chỉ ngắt người
        # dùng bằng toast nếu lượt chuẩn bị cần xử lý lỗi.
        if method in {
            "review_catalog_style_import", "scan_catalog_style_options",
            "review_sample_import",
        }:
            return False
        # Lượt tự lưu nháp chỉ báo khi có Sample cần xử lý hoặc đã xong hết.
        if method == "prepare_sample_order" and (
            result.get("more_to_run") or result.get("code") == "ACTION_CANCELLED"
        ):
            return False
        if method == "prepare_catalog_style_row" and (
            result.get("ok") or result.get("code") == "ACTION_CANCELLED"
        ):
            return False
        action_label = NOTIFICATION_ACTION_LABELS.get(method, "WFX Smart")
        status_label = "Hoàn thành" if result.get("ok") else "Cần kiểm tra"
        return self._notify_native(
            str(result.get("message") or "Đã xong."),
            f"{action_label} · {status_label}",
        )

    def show_test_notification(self) -> dict:
        app = self._app
        if not app._toast_enabled:
            return {
                "ok": False,
                "code": "TOAST_DISABLED",
                "message": "Hãy bật Thông báo khi xong việc trước.",
            }
        shown = self._show_notification(
            {
                "ok": True,
                "message": "Toast đang hoạt động và sẽ hiện mỗi khi tác vụ xong.",
            },
            method="test_notification",
            elapsed=0.0,
        )
        if not shown:
            return {
                "ok": False,
                "code": "TOAST_DISPLAY_FAILED",
                "message": (
                    "Toast chưa hiển thị được. Chẩn đoán đã được ghi vào log gửi nhóm hỗ trợ."
                ),
            }
        return {
            "ok": True,
            "code": "TOAST_TESTED",
            "message": "Đã gửi một toast thử nghiệm.",
        }

    def set_toast_enabled_state(self, enabled: bool) -> None:
        app = self._app
        app._toast_enabled = bool(enabled)
        if not app._toast_enabled:
            self._hide_notification()
