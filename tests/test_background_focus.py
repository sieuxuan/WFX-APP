"""Flow chạy nền: không giành cửa sổ, không đổi tab người dùng đang xem.

Emulation thật (tab nền/Chrome thu nhỏ vẫn click được) đã đo trên Chrome 159;
ở đây canh phần luật: ai được phép đưa Chrome lên trước, và không bao giờ chờ
một renderer đang mở alert.
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.test_panel_api import make_api
from wfx_panel.automation import browser, focus

AUTOMATION_DIR = Path(focus.__file__).resolve().parent


class _Loop:
    def __init__(self):
        self.tasks = []

    def create_task(self, coroutine):
        self.tasks.append(coroutine)
        return self

    def add_done_callback(self, _callback):
        pass


class _Session:
    def __init__(self, context):
        self._context = context
        self._loop = context.loop
        self._impl_obj = self

    def send(self, method, params):
        self._context.sent.append((method, params))
        if method == "Target.createTarget":
            self._context.pages.append(_Page(self._context))


class _Context:
    def __init__(self):
        self.loop = _Loop()
        self.sent = []
        self.listeners = []
        self.browser = self
        self.pages = []
        self.new_pages = 0

    def new_cdp_session(self, _page):
        return _Session(self)

    def new_browser_cdp_session(self):
        return _Session(self)

    def new_page(self):
        self.new_pages += 1
        return _Page(self)

    def on(self, event, handler):
        self.listeners.append((event, handler))


class _Page:
    def __init__(self, context):
        self.context = context
        self.url = "about:blank"
        self.fronted = 0

    def bring_to_front(self):
        self.fronted += 1


_EMULATE = ("Emulation.setFocusEmulationEnabled", {"enabled": True})


def test_the_default_keeps_the_tab_working_without_raising_it():
    context = _Context()
    page = _Page(context)

    focus.activate_page(page)
    focus.activate_page(page)

    assert page.fronted == 0
    assert context.sent == [_EMULATE], "mỗi trang chỉ cần bật một lần"
    assert context.listeners == [("page", focus.keep_rendering)]


def test_the_switch_restores_the_old_behaviour(raise_browser):
    context = _Context()
    page = _Page(context)

    focus.activate_page(page)
    focus.open_work_page(context)

    assert page.fronted == 1
    assert context.new_pages == 1
    assert context.sent == []


def test_a_work_tab_opens_behind_the_tab_the_user_is_reading():
    context = _Context()

    page = focus.open_work_page(context)

    assert context.pages == [page]
    assert context.new_pages == 0
    assert context.sent[0] == (
        "Target.createTarget",
        {"url": "about:blank", "background": True},
    )


def test_a_closed_page_never_breaks_the_flow():
    class Closed:
        @property
        def context(self):
            raise RuntimeError("target closed")

    focus.keep_rendering(Closed())


def test_each_run_reads_the_switch_again(tmp_path):
    api, _ = make_api(tmp_path)
    seen = []

    def action():
        seen.append(focus.raises_browser())
        return {"ok": True, "code": "OK", "message": ""}

    api._run("probe", action)
    api.set_focus_chrome_on_module(True)
    api._run("probe", action)
    api.set_focus_chrome_on_module(False)
    api._run("probe", action)

    assert seen == [False, True, False]


def test_no_module_raises_chrome_or_opens_a_foreground_tab_on_its_own():
    """Ngoại lệ duy nhất: hộp thoại WFX đang chờ chính người dùng bấm."""
    offenders = []
    for path in sorted(AUTOMATION_DIR.rglob("*.py")):
        if path == Path(focus.__file__).resolve():
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"bring_to_front", "new_page"}
            ):
                offenders.append((path, ast.unparse(node)))

    assert offenders == [
        (Path(browser.__file__).resolve(), "dialog.page.bring_to_front()")
    ]
