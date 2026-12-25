"""Điểm duy nhất quyết định automation có được đưa Chrome lên trước hay không.

Mặc định flow chạy nền: không kích hoạt cửa sổ, không đổi tab người dùng đang
xem. Đo trên Chrome 159 (23/12/2026): tab nền hoặc cửa sổ đang thu nhỏ có
``visibilityState=hidden`` và không chạy ``requestAnimationFrame``, nên
``locator.click()`` hết giờ và AG Grid không được nhận. Bật
``Emulation.setFocusEmulationEnabled`` thì đúng tab đó render, click, điền và
chọn dropdown bình thường trong khi cửa sổ vẫn thu nhỏ. Trạng thái này thuộc
phiên CDP nên tự hết khi runtime nhả kết nối cuối flow.

Người dùng bật ``Tự chuyển sang Chrome`` thì giữ cách cũ (``bring_to_front``).
"""

from __future__ import annotations

import time
from typing import Any

_raise_browser = False


def set_raise_browser(enabled: bool) -> None:
    """Đặt theo công tắc ``Tự chuyển sang Chrome`` trước mỗi flow."""
    global _raise_browser
    _raise_browser = bool(enabled)


def raises_browser() -> bool:
    return _raise_browser


def activate_page(page: Any) -> None:
    """Chuẩn bị ``page`` để thao tác; chỉ đưa lên trước khi người dùng cho phép."""
    if _raise_browser:
        page.bring_to_front()
        return
    keep_rendering(page)
    _keep_popups_rendering(getattr(page, "context", None))


def keep_rendering(page: Any) -> None:
    """Cho tab chạy như đang hiển thị mà không kích hoạt nó.

    KHÔNG chờ phản hồi: renderer đang mở alert/confirm không trả lời lệnh này
    và ``CDPSession.send`` không có timeout, nên chờ là treo cả automation
    worker. Lệnh vẫn đi trước mọi lệnh sau đó của cùng trang.
    """
    if getattr(page, "_wfx_focus_session", None) is not None:
        return
    try:
        session = page.context.new_cdp_session(page)
        page._wfx_focus_session = session
        task = session._loop.create_task(
            session._impl_obj.send(
                "Emulation.setFocusEmulationEnabled", {"enabled": True}
            )
        )
        # Đọc exception để asyncio không báo "never retrieved" khi trang đóng.
        task.add_done_callback(lambda done: done.cancelled() or done.exception())
    except Exception:
        # Trang vừa đóng: thao tác kế tiếp trên trang sẽ tự báo lỗi cụ thể.
        pass


def _keep_popups_rendering(context: Any) -> None:
    """Popup WFX mở giữa flow cũng phải render khi Chrome bị che/thu nhỏ."""
    if context is None or getattr(context, "_wfx_focus_popups", False):
        return
    try:
        context.on("page", keep_rendering)
        context._wfx_focus_popups = True
    except Exception:
        pass


def open_work_page(context: Any) -> Any:
    """Mở tab làm việc mới mà không cướp tab người dùng đang xem."""
    if _raise_browser:
        return context.new_page()
    try:
        page = _open_background_tab(context)
    except Exception:
        page = None
    if page is None:
        page = context.new_page()
    keep_rendering(page)
    return page


def _open_background_tab(context: Any, timeout_s: float = 10) -> Any | None:
    known = list(context.pages)
    session = context.browser.new_browser_cdp_session()
    session.send("Target.createTarget", {"url": "about:blank", "background": True})
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for page in context.pages:
            # Người dùng cũng có thể vừa mở tab: tab của họ là chrome://newtab.
            if page not in known and page.url in ("", "about:blank"):
                return page
        time.sleep(0.05)
        # Playwright sync chỉ nhận event tab mới trong lúc có lời gọi driver.
        session.send("Browser.getVersion")
    return None
