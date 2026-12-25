import os
import threading
import time
from pathlib import Path

import pystray
from PIL import Image

import wfx_panel.app
from tests.fakes.module_reflection import _binding_sites
from wfx_panel import panel_app, prefs, win32_window
from wfx_panel.app import bridges as app_bridges
from wfx_panel.app import dialogs as app_dialogs
from wfx_panel.app import helpers as app_helpers
from wfx_panel.app import manual_window as app_manual
from wfx_panel.app import tray as app_tray


def patch_shell(monkeypatch, name, value):
    """Vá một tên của lớp vỏ desktop, kể cả khi nó đã dời sang wfx_panel/app.

    ``panel_app`` re-export một phần; các controller trong ``wfx_panel.app`` đã
    ``from ... import`` tên này vào namespace riêng nên vá mỗi panel_app không
    tới được thân hàm.
    """
    patched = False
    if hasattr(panel_app, name):
        monkeypatch.setattr(panel_app, name, value)
        patched = True
    for site in _binding_sites(wfx_panel.app, name):
        monkeypatch.setattr(site, name, value)
        patched = True
    assert patched, f"không module nào của lớp vỏ bind {name!r}"


def test_icon_and_ui_paths_resolve_under_resource_dir():
    # Finding B: bundled read-only assets (ui/, assets/) must always resolve
    # from RESOURCE_DIR, both frozen and unfrozen — this is unrelated to where
    # user data (.env/prefs.json) is written.
    assert (
        panel_app.ICON_PATH == prefs.RESOURCE_DIR / "wfx_panel" / "assets" / "wfx.ico"
    )
    assert panel_app.UI_INDEX == prefs.RESOURCE_DIR / "wfx_panel" / "ui" / "index.html"
    assert panel_app.UI_INDEX.exists()


def test_manual_exposes_official_wfx_system_manual_link():
    html = panel_app.MANUAL_INDEX.read_text(encoding="utf-8")
    script = (panel_app.MANUAL_INDEX.parent / "manual.js").read_text(
        encoding="utf-8"
    )

    assert panel_app.WFX_MANUAL_URL == (
        "https://wfx.pro-sports.com.vn/wfx-digital-dictionary/system-manual"
    )
    assert "WFX System Manual" in html
    assert "open_manual_external" in script


def test_legacy_app_entrypoint_uses_the_same_panel_ui():
    import app

    assert app.main is panel_app.main


def test_webview_uses_fresh_ui_cache():
    source = Path(panel_app.__file__).read_text(encoding="utf-8")
    assert "webview.start(background, private_mode=True)" in source
    # Bubble là cửa sổ riêng, thường trực (chat-head).
    assert "url=str(BUBBLE_INDEX)" in source
    # Khai báo min_size nhỏ để tránh mặc định 200×100 nhưng vẫn cho Win32 thu
    # về đúng 48 physical px trên màn hình DPI 125/150%.
    assert "min_size=(1, 1)" in source
    assert "_enforce_bubble_native_bounds" in source


def test_windows_build_excludes_unused_optional_gui_and_science_stacks():
    spec = (prefs.RESOURCE_DIR / "wfx_panel" / "wfx-panel.spec").read_text(
        encoding="utf-8"
    )
    for package in (
        '"PyQt5"',
        '"PyQt6"',
        '"PySide2"',
        '"PySide6"',
        '"numpy"',
        '"cryptography"',
    ):
        assert package in spec


def test_normal_startup_opens_full_panel(monkeypatch):
    app = panel_app.PanelApp()
    app._start_hidden = False
    app._hotkey_ready.set()
    calls = []

    class FakeWindow:
        def evaluate_js(self, script):
            calls.append(("js", script))

    class FakeApi:
        def get_initial_state(self):
            return {}

        def flush_error_reports(self):
            return None

        def check_session(self):
            return {"ok": False, "message": "no session"}

    app.window = FakeWindow()
    app.api = FakeApi()
    app._placement.show_panel = lambda: calls.append(("show-panel",)) or {"ok": True}
    monkeypatch.setattr(
        panel_app.prefs,
        "load_account",
        lambda: {"user_id": "", "password": ""},
    )
    monkeypatch.setattr(panel_app.updater, "consume_update_result", lambda: None)

    app._startup()

    assert ("show-panel",) in calls


def test_start_hidden_preference_keeps_full_panel_hidden(monkeypatch):
    app = panel_app.PanelApp()
    app._start_hidden = True
    app._hotkey_ready.set()
    calls = []

    class FakeWindow:
        def evaluate_js(self, _script):
            pass

    class FakeApi:
        def get_initial_state(self):
            return {}

        def flush_error_reports(self):
            return None

        def check_session(self):
            return {"ok": False, "message": "no session"}

    app.window = FakeWindow()
    app.api = FakeApi()
    app._placement.show_panel = lambda: calls.append("show") or {"ok": True}
    monkeypatch.setattr(
        panel_app.prefs,
        "load_account",
        lambda: {"user_id": "", "password": ""},
    )
    monkeypatch.setattr(panel_app.updater, "consume_update_result", lambda: None)

    app._startup()

    assert calls == []


def test_top_right_position_places_window_near_top_right(monkeypatch):
    class FakeScreen:
        width = 1920

    monkeypatch.setattr(panel_app.webview, "screens", [FakeScreen()], raising=False)
    x, y = panel_app._top_right_position()
    assert y == panel_app.WINDOW_MARGIN
    assert x == 1920 - panel_app.WINDOW_WIDTH - panel_app.WINDOW_MARGIN
    assert x > 0


def test_top_right_position_falls_back_safely_when_screens_unavailable(monkeypatch):
    # webview.screens can raise/be unavailable depending on backend/platform
    # readiness. This must never crash startup — fall back to a sane default.
    class ExplodingScreens:
        def __getitem__(self, index):
            raise RuntimeError("no GUI backend yet")

    monkeypatch.setattr(panel_app.webview, "screens", ExplodingScreens(), raising=False)
    x, y = panel_app._top_right_position()
    assert isinstance(x, int) and isinstance(y, int)
    assert x >= 0 and y >= 0


def test_module_results_route_to_external_notification():
    from wfx_panel.panel_app import PanelApp

    app = PanelApp()
    sent = []
    app.window = None
    app._show_notification = lambda result, **context: sent.append((result, context))

    app._on_result("find_code", {"ok": True, "message": "xong"}, 0.2)
    app._on_result("switch_division", {"ok": True, "message": "đổi"}, 0.2)

    assert sent == [
        (
            {"ok": True, "message": "xong"},
            {"method": "find_code", "elapsed": 0.2},
        )
    ]


def test_module_results_still_toast_while_panel_is_foreground(monkeypatch):
    # Task xong phải báo dù user đang nhìn panel: trước đây flow giữ user ở
    # panel thì im lặng còn flow đưa Chrome lên thì có báo.
    import os

    import wfx_panel.panel_app as module

    app = module.PanelApp()
    sent = []
    app.window = object()
    app._panel_visible = True
    app._show_notification = lambda result, **context: sent.append((result, context))
    patch_shell(monkeypatch, "_foreground_process_id", lambda: os.getpid())

    result = {"ok": True, "message": "nhiều kết quả"}
    app._on_result("find_code", result, 0.2)

    assert sent == [(result, {"method": "find_code", "elapsed": 0.2})]


def test_module_results_toast_while_panel_is_hidden():
    from wfx_panel.panel_app import PanelApp

    app = PanelApp()
    sent = []
    app.window = None
    app._panel_visible = False
    app._show_notification = lambda result, **context: sent.append((result, context))

    result = {"ok": False, "message": "Cần kiểm tra"}
    app._on_result("search_grn", result, 1.5)

    assert sent == [(result, {"method": "search_grn", "elapsed": 1.5})]


def test_module_result_shows_toast_when_wfx_has_foreground(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app.window = object()
    app._panel_visible = True
    sent = []
    app._show_notification = lambda result, **context: sent.append((result, context))
    patch_shell(monkeypatch, "_foreground_process_id", lambda: 987654)

    result = {"ok": True, "message": "xong"}
    app._on_result("find_code", result, 0.4)

    assert sent == [(result, {"method": "find_code", "elapsed": 0.4})]


def test_notification_queues_latest_result_until_tray_is_ready():
    app = panel_app.PanelApp()
    app._toast_enabled = True
    notices = []

    shown = app._show_notification(
        {"ok": True, "message": "xong sớm"},
        method="find_code",
        elapsed=0.2,
    )

    assert shown is True
    assert app._pending_native_notification == (
        "xong sớm",
        "Tìm Article Code · Hoàn thành",
    )

    class FakeTray:
        visible = False

        def notify(self, message, title):
            notices.append((message, title))

    tray = FakeTray()
    app.tray = tray
    app._on_tray_ready(tray)

    assert tray.visible is True
    assert app._pending_native_notification is None
    assert notices == [("xong sớm", "Tìm Article Code · Hoàn thành")]


def test_notification_prefers_windows_tray_toast():
    app = panel_app.PanelApp()
    notices = []

    class FakeTray:
        def notify(self, message, title):
            notices.append((message, title))

    app.tray = FakeTray()
    app._tray_ready.set()
    app._toast_enabled = True

    shown = app._show_notification(
        {"ok": True, "message": "Đã hoàn thành tác vụ."},
        method="find_code",
    )

    assert shown is True
    assert notices == [
        ("Đã hoàn thành tác vụ.", "Tìm Article Code · Hoàn thành")
    ]


def test_download_result_opens_explorer_and_shows_toast(monkeypatch):
    app = panel_app.PanelApp()
    opened = []
    sent = []
    app.window = None
    app._show_notification = lambda result, **context: sent.append(
        (result, context)
    )
    monkeypatch.setattr(
        app_dialogs,
        "_reveal_downloaded_file",
        lambda path: opened.append(path) or True,
    )
    result = {
        "ok": True,
        "message": "Đã tải jacket.pdf vào thư mục Downloads.",
        "download_path": r"C:\Users\Admin\Downloads\jacket.pdf",
    }

    app._on_result("download_catalog_file", result, 2.5)

    assert opened == [r"C:\Users\Admin\Downloads\jacket.pdf"]
    assert sent == [
        (
            result,
            {"method": "download_catalog_file", "elapsed": 2.5},
        )
    ]


def test_reveal_downloaded_excel_selects_exact_file_in_explorer(tmp_path, monkeypatch):
    target = tmp_path / "Costing Report.xlsx"
    target.write_bytes(b"xlsx")
    opened = []
    monkeypatch.setattr(
        app_helpers.subprocess,
        "Popen",
        lambda command: opened.append(command),
    )

    assert panel_app._reveal_downloaded_file(target) is True
    assert opened == [
        ["explorer.exe", "/select,", str(target.resolve())],
    ]


def test_reveal_downloaded_excel_falls_back_to_parent_folder(tmp_path, monkeypatch):
    target = tmp_path / "Invoice.xlsx"
    target.write_bytes(b"xlsx")
    opened = []
    monkeypatch.setattr(
        app_helpers.subprocess,
        "Popen",
        lambda _command: (_ for _ in ()).throw(OSError("Explorer unavailable")),
    )
    monkeypatch.setattr(
        panel_app.os,
        "startfile",
        lambda path: opened.append(Path(path)),
    )

    assert panel_app._reveal_downloaded_file(target) is True
    assert opened == [target.parent.resolve()]


def test_excel_export_always_opens_folder_and_optionally_opens_file(
    tmp_path,
    monkeypatch,
):
    app = panel_app.PanelApp()
    app._base_dir = tmp_path
    app.window = None
    app._panel_visible = True
    opened_files = []
    opened_folders = []
    monkeypatch.setattr(
        panel_app.prefs,
        "load_prefs",
        lambda _base_dir: {
            "open_excel_file_after_download": True,
            "open_costing_folder_after_export": False,
        },
    )
    monkeypatch.setattr(
        app_dialogs,
        "_open_downloaded_file",
        lambda path: opened_files.append(path) or True,
    )
    monkeypatch.setattr(
        app_dialogs,
        "_reveal_downloaded_file",
        lambda path: opened_folders.append(path) or True,
    )
    result = {"ok": True, "export_path": str(tmp_path / "Style Name.xlsx")}

    app._on_result("export_catalog_costing", result, 1.0)

    assert opened_files == [result["export_path"]]
    assert opened_folders == [result["export_path"]]


def test_sale_asn_export_result_opens_selected_folder(tmp_path, monkeypatch):
    app = panel_app.PanelApp()
    app.window = None
    app._panel_visible = True
    opened_files = []
    opened_folders = []
    monkeypatch.setattr(
        app_dialogs,
        "_open_downloaded_file",
        lambda path: opened_files.append(path) or True,
    )
    monkeypatch.setattr(
        app_dialogs,
        "_reveal_downloaded_file",
        lambda path: opened_folders.append(path) or True,
    )
    result = {"ok": True, "export_path": str(tmp_path / "INV-01.xlsx")}

    app._on_result("save_sale_asn_documents", result, 1.0)

    assert opened_files == [result["export_path"]]
    assert opened_folders == [result["export_path"]]


def test_excel_open_failure_is_logged_but_folder_is_still_revealed(
    tmp_path,
    monkeypatch,
):
    app = panel_app.PanelApp()
    app._base_dir = tmp_path
    target = tmp_path / "Report.xlsx"
    target.write_bytes(b"xlsx")
    logs = []
    app.api._log = logs.append
    monkeypatch.setattr(
        panel_app.prefs,
        "load_prefs",
        lambda _base_dir: {"open_excel_file_after_download": True},
    )
    monkeypatch.setattr(app_dialogs, "_open_downloaded_file", lambda _path: False)
    monkeypatch.setattr(app_dialogs, "_reveal_downloaded_file", lambda _path: True)

    assert app._handle_downloaded_excel(target) is True
    assert any("Windows không mở được" in line for line in logs)


def test_excel_download_option_applies_to_catalog_attachments(tmp_path, monkeypatch):
    app = panel_app.PanelApp()
    app._base_dir = tmp_path
    app.window = None
    opened_files = []
    opened_folders = []
    prefs.save_prefs(tmp_path, open_excel_file_after_download=False)
    monkeypatch.setattr(
        app_dialogs,
        "_open_downloaded_file",
        lambda path: opened_files.append(path) or True,
    )
    monkeypatch.setattr(
        app_dialogs,
        "_reveal_downloaded_file",
        lambda path: opened_folders.append(path) or True,
    )
    result = {"ok": True, "download_path": str(tmp_path / "Attachment.xlsx")}

    app._on_result("download_catalog_file", result, 1.0)

    assert opened_files == []
    assert opened_folders == [result["download_path"]]


def test_price_check_export_uses_excel_download_option(tmp_path, monkeypatch):
    app = panel_app.PanelApp()
    target = tmp_path / "Price Check.xlsx"
    app._export_sale_asn_price_check = lambda *_args: {
        "ok": True,
        "export_path": str(target),
    }
    handled = []
    monkeypatch.setattr(
        app._dialogs,
        "_handle_downloaded_excel",
        lambda path: handled.append(path) or True,
    )

    result = app.export_sale_asn_price_check({}, str(target))

    assert result["ok"] is True
    assert handled == [str(target)]


def test_costing_file_dialogs_only_return_supported_user_selection(tmp_path):
    class Window:
        def __init__(self):
            self.calls = []
            self.selection = None

        def create_file_dialog(self, dialog_type, **kwargs):
            self.calls.append((dialog_type, kwargs))
            return self.selection

    app = panel_app.PanelApp()
    app._base_dir = tmp_path
    app.window = Window()
    import_file = tmp_path / "edit.xlsx"
    import_file.write_bytes(b"xlsx")
    app.window.selection = (str(import_file),)

    selected = app.choose_costing_import_file()

    assert selected["code"] == "COSTING_FILE_SELECTED"
    assert selected["file_name"] == "edit.xlsx"
    assert app.window.calls[-1][0] == panel_app.webview.OPEN_DIALOG

    chosen_folder = tmp_path / "chosen-folder"
    chosen_folder.mkdir()
    chosen = chosen_folder / "chosen-name"
    app.window.selection = str(chosen)
    exported = app.choose_costing_export_file("SWN/000:1")

    assert exported["code"] == "COSTING_EXPORT_PATH_SELECTED"
    assert Path(exported["file_path"]) == chosen.with_suffix(".xlsx").resolve()
    assert app.window.calls[-1][0] == panel_app.webview.SAVE_DIALOG
    assert (
        panel_app.prefs.load_prefs(tmp_path)["costing_export_dir"]
        == str(chosen_folder.resolve())
    )
    app.window.selection = str(chosen)
    app.choose_costing_export_file("KFSWPKN-S200 LN")
    assert (
        app.window.calls[-1][1]["save_filename"]
        == "KFSWPKN-S200 LN-Costing.xlsx"
    )
    app.window.selection = None
    app.choose_costing_export_file("SWN0000001")
    assert app.window.calls[-1][1]["directory"] == str(chosen_folder.resolve())
    assert (
        app.choose_costing_export_file("SWN0000001", "csv")["code"]
        == "COSTING_FILE_TYPE_UNSUPPORTED"
    )


def test_costing_file_dialog_cancel_is_clean():
    class Window:
        def create_file_dialog(self, *_args, **_kwargs):
            return None

    app = panel_app.PanelApp()
    app.window = Window()

    assert (
        app.choose_costing_import_file()["code"]
        == "COSTING_FILE_DIALOG_CANCELLED"
    )
    assert (
        app.choose_costing_export_file("SWN0000001")["code"]
        == "COSTING_FILE_DIALOG_CANCELLED"
    )


def test_sale_asn_save_dialog_uses_sanitized_invoice_name(tmp_path):
    class Window:
        def __init__(self):
            self.calls = []

        def create_file_dialog(self, dialog_type, **kwargs):
            self.calls.append((dialog_type, kwargs))
            return str(tmp_path / "chosen")

    app = panel_app.PanelApp()
    app.window = Window()

    selected = app.choose_sale_asn_export_file('INV/24:01')

    assert selected["code"] == "SALE_ASN_EXPORT_PATH_SELECTED"
    assert Path(selected["file_path"]) == (tmp_path / "chosen.xlsx").resolve()
    assert app.window.calls[-1][0] == panel_app.webview.SAVE_DIALOG
    assert app.window.calls[-1][1]["save_filename"] == "INV 24 01.xlsx"


def test_oc_dialogs_choose_xlsx_and_generate_simple_template(tmp_path, monkeypatch):
    class Window:
        def __init__(self):
            self.calls = []
            self.selection = None

        def create_file_dialog(self, dialog_type, **kwargs):
            self.calls.append((dialog_type, kwargs))
            return self.selection

    opened = []
    revealed = []
    monkeypatch.setattr(
        app_dialogs,
        "_open_downloaded_file",
        lambda path: opened.append(Path(path)) or True,
    )
    monkeypatch.setattr(
        app_dialogs,
        "_reveal_downloaded_file",
        lambda path: revealed.append(Path(path)) or True,
    )
    app = panel_app.PanelApp()
    app.window = Window()
    selected_file = tmp_path / "oc.xlsx"
    selected_file.write_bytes(b"xlsx")
    app.window.selection = str(selected_file)

    selected = app.choose_oc_upload_file("new")

    assert selected["code"] == "OC_FILE_SELECTED"
    assert selected["mode"] == "new"
    assert app.window.calls[-1][0] == panel_app.webview.OPEN_DIALOG

    target = tmp_path / "WFX-Smart-Upload-OC"
    app.window.selection = str(target)
    exported = app.download_oc_template()

    output = target.with_suffix(".xlsx")
    assert exported["code"] == "OC_TEMPLATE_EXPORTED"
    assert output.is_file()
    assert opened == [output.resolve()]
    assert revealed == [output.resolve()]
    assert app.window.calls[-1][0] == panel_app.webview.SAVE_DIALOG


def test_style_dialogs_choose_xlsx_and_generate_template(tmp_path, monkeypatch):
    class Window:
        def __init__(self):
            self.calls = []
            self.selection = None

        def create_file_dialog(self, dialog_type, **kwargs):
            self.calls.append((dialog_type, kwargs))
            return self.selection

    monkeypatch.setattr(app_dialogs, "_open_downloaded_file", lambda _path: True)
    monkeypatch.setattr(app_dialogs, "_reveal_downloaded_file", lambda _path: True)
    app = panel_app.PanelApp()
    app.window = Window()
    selected_file = tmp_path / "styles.xlsx"
    selected_file.write_bytes(b"xlsx")
    app.window.selection = str(selected_file)

    selected = app.choose_style_import_file()

    assert selected["code"] == "STYLE_FILE_SELECTED"
    assert app.window.calls[-1][0] == panel_app.webview.OPEN_DIALOG

    target = tmp_path / "WFX-Smart-Tao-Style"
    app.window.selection = str(target)
    exported = app.download_style_template()

    assert exported["code"] == "STYLE_TEMPLATE_EXPORTED"
    assert target.with_suffix(".xlsx").is_file()
    assert app.window.calls[-1][0] == panel_app.webview.SAVE_DIALOG


def test_style_template_asks_where_to_save_before_fetching_dropdowns(
    tmp_path,
    monkeypatch,
):
    """ensure_catalog_style_options có thể gọi GitHub (timeout 20 s) hoặc quét WFX.

    Đặt nó trước hộp thoại làm người dùng bấm nút xong phải chờ rất lâu mà chưa
    thấy gì, nên hỏi nơi lưu phải là việc đầu tiên.
    """
    order = []

    class Window:
        def create_file_dialog(self, dialog_type, **_kwargs):
            order.append("dialog")
            return str(tmp_path / "WFX-Smart-Tao-Style")

    monkeypatch.setattr(app_dialogs, "_open_downloaded_file", lambda _path: True)
    monkeypatch.setattr(app_dialogs, "_reveal_downloaded_file", lambda _path: True)
    app = panel_app.PanelApp()
    app.window = Window()

    def ensure(group_id, force):
        order.append("options")
        return {"ok": True, "options": {}}

    monkeypatch.setattr(app.api, "ensure_catalog_style_options", ensure)

    exported = app.download_style_template("7740001")

    assert exported["code"] == "STYLE_TEMPLATE_EXPORTED"
    assert order == ["dialog", "options"]


def test_style_copy_list_uses_only_apparel_article_names(monkeypatch):
    app = panel_app.PanelApp()
    monkeypatch.setattr(
        panel_app.article_library,
        "load_cached",
        lambda _base_dir: {
            "sections": [{"options": [
                {"article_name": "Apparel One", "article_category": "Apparel"},
                {"article_name": "apparel one", "article_category": "APPAREL"},
                {"article_name": "Fabric One", "article_category": "Textiles/Fabric"},
                {"article_name": "", "article_category": "Apparel"},
            ]}],
        },
    )

    assert app._style_copy_article_names() == ["Apparel One"]


def test_style_template_cancelled_at_the_dialog_never_touches_wfx(
    tmp_path,
    monkeypatch,
):
    calls = []

    class Window:
        def create_file_dialog(self, _dialog_type, **_kwargs):
            return None

    app = panel_app.PanelApp()
    app.window = Window()
    monkeypatch.setattr(
        app.api,
        "ensure_catalog_style_options",
        lambda group_id, force: calls.append(group_id) or {"ok": True},
    )

    result = app.download_style_template("7740001")

    assert result["code"] == "STYLE_FILE_DIALOG_CANCELLED"
    assert calls == []


def test_external_notification_failure_never_breaks_result_flow():
    app = panel_app.PanelApp()

    class ExplodingTray:
        def notify(self, _message, _title):
            raise RuntimeError("tray hỏng")

    app.tray = ExplodingTray()
    app._tray_ready.set()
    app._toast_enabled = True

    assert app._show_notification({"ok": True, "message": "xong"}) is False


def test_apply_hotkey_returns_error_message_on_failure(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()

    def boom(spec, callback):
        raise ValueError("phím bị chiếm")

    monkeypatch.setattr(module.keyboard, "add_hotkey", boom)
    monkeypatch.setattr(module.keyboard, "remove_hotkey", lambda spec: None)
    assert "phím bị chiếm" in (app._apply_hotkey("ctrl+alt+j") or "")


def test_apply_hotkey_returns_none_on_success(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    registered = []
    monkeypatch.setattr(
        module.keyboard,
        "add_hotkey",
        lambda spec, callback: registered.append(spec),
    )
    monkeypatch.setattr(module.keyboard, "remove_hotkey", lambda spec: None)
    assert app._apply_hotkey("ctrl+alt+j") is None
    assert registered == ["ctrl+alt+j"]


def test_activate_shows_panel_and_fronts_window(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._bubble_hidden = False
    shown = []
    fronted = []

    class FakeWindow:
        on_top = False

        def show(self):
            shown.append(True)

        def resize(self, *_args):
            pass

        def move(self, *_args):
            pass

        def evaluate_js(self, script):
            shown.append(script)

    app.window = FakeWindow()
    patch_shell(monkeypatch,
        "_work_area_for_process_window", lambda _pid: (0, 0, 1920, 1080)
    )
    patch_shell(monkeypatch, "_window_rect_by_title", lambda _title: None)
    patch_shell(monkeypatch, "_set_process_window_bounds", lambda *_a: True)
    patch_shell(monkeypatch,
        "_native_window_visibility",
        lambda *_args, **_kwargs: False,
    )
    patch_shell(monkeypatch,
        "_bring_process_window_to_front",
        lambda **_kwargs: fronted.append(True) or True,
    )
    # Không để lượt ép kích thước bubble spawn thread nền: nó chạy 2 giây và
    # sẽ gọi các helper Win32 đang bị test SAU đó monkeypatch.
    monkeypatch.setattr(
        app._bubble, "_schedule_bubble_native_bounds", lambda: None
    )
    app.activate()
    assert shown[0] is True
    assert any(
        "wfxFocusModuleSearch" in item for item in shown if isinstance(item, str)
    )
    assert fronted == [True]
    assert app._panel_visible is True


def test_taskbar_activation_opens_full_ui_without_winforms_restore(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    def show_panel():
        calls.append("panel-show")
        app._panel_visible = True
        return {"ok": True}

    app._placement.show_panel = show_panel
    app._bubble._schedule_bubble_native_bounds = lambda: calls.append("bubble-size")
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    patch_shell(monkeypatch,
        "_native_window_visibility",
        lambda *_args, **_kwargs: True,
    )

    app._open_panel_from_taskbar()

    assert calls == ["bubble-size", "panel-show"]
    assert app._panel_visible is True


def test_show_from_tray_repairs_hidden_bubble_before_opening_panel(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class FakeBubble:
        on_top = False

        def show(self):
            calls.append("bubble-show")

    app.bubble_window = FakeBubble()
    app._bubble_hidden = True
    app._bubble._schedule_bubble_native_bounds = lambda: calls.append("bubble-size")
    app._placement.show_panel = lambda: calls.append("panel-show") or {"ok": True}
    patch_shell(monkeypatch,
        "_native_window_visibility",
        lambda *_args, **_kwargs: False,
    )

    app.show_from_tray()

    assert calls == ["bubble-show", "bubble-size", "panel-show"]
    assert app._bubble_hidden is False


def test_direct_bubble_click_does_not_double_toggle_from_taskbar(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    times = iter([100.0, 100.1, 101.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(times))
    app._placement.show_panel = lambda: calls.append("panel-show") or {"ok": True}
    # Xem ghi chú ở test activate: thread ép kích thước bubble sống 2 giây và
    # sẽ đụng monkeypatch của các test chạy sau.
    monkeypatch.setattr(
        app._bubble, "_schedule_bubble_native_bounds", lambda: None
    )

    app.note_bubble_interaction()
    app._open_panel_from_taskbar()
    assert calls == []

    app._open_panel_from_taskbar()
    assert calls == ["panel-show"]


def test_bubble_pointer_interaction_blocks_taskbar_until_mouseup(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    times = iter([100.0, 100.1, 100.2, 100.3])
    monkeypatch.setattr(time, "monotonic", lambda: next(times))
    app._placement.show_panel = lambda: calls.append("panel-show") or {"ok": True}

    app.begin_bubble_interaction()
    app._open_panel_from_taskbar()
    app.end_bubble_interaction()

    assert calls == []
    assert app._bubble_pointer_down is False


def test_taskbar_minimize_and_restore_events_open_panel(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class ImmediateThread:
        def __init__(self, *, target, daemon):
            self.target = target
            self.daemon = daemon

        def start(self):
            self.target()

    monkeypatch.setattr(module.threading, "Thread", ImmediateThread)
    app._placement._open_panel_from_taskbar = lambda: calls.append("open")
    app._bubble_direct_action_until = 999999.0

    app._on_bubble_minimized()
    app._on_bubble_restored()

    assert calls == ["open", "open"]
    assert app._bubble_direct_action_until == 0.0


def test_taskbar_foreground_transition_opens_only_for_bubble(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    waits = iter([False, False, True])
    process_ids = iter([99999, os.getpid()])
    foreground_windows = iter([111, 4242])
    calls = []

    monkeypatch.setattr(app._stop_status, "wait", lambda _seconds: next(waits))
    patch_shell(monkeypatch, "_foreground_process_id", lambda: next(process_ids))
    patch_shell(monkeypatch,
        "_foreground_window_hwnd", lambda: next(foreground_windows)
    )
    patch_shell(monkeypatch, "_find_window_hwnd", lambda _title: 4242)
    app._placement._open_panel_from_taskbar = lambda: calls.append("open")

    app._taskbar_activation_loop()

    assert calls == ["open"]


def test_taskbar_foreground_transition_accepts_main_panel_hwnd(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    waits = iter([False, False, True])
    process_ids = iter([99999, os.getpid()])
    foreground_windows = iter([111, 5151])
    calls = []

    monkeypatch.setattr(app._stop_status, "wait", lambda _seconds: next(waits))
    patch_shell(monkeypatch, "_foreground_process_id", lambda: next(process_ids))
    patch_shell(monkeypatch,
        "_foreground_window_hwnd", lambda: next(foreground_windows)
    )
    patch_shell(monkeypatch,
        "_find_window_hwnd",
        lambda title: 4242 if title == module.BUBBLE_WINDOW_TITLE else 5151,
    )
    app._placement._open_panel_from_taskbar = lambda: calls.append("open")

    app._taskbar_activation_loop()

    assert calls == ["open"]


def test_tray_foreground_window_cancels_taskbar_activation(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    waits = iter([False, False, False, True])
    process_ids = iter([99999, os.getpid(), os.getpid()])
    foreground_windows = iter([111, 7000, 4242])
    calls = []

    monkeypatch.setattr(app._stop_status, "wait", lambda _seconds: next(waits))
    patch_shell(monkeypatch, "_foreground_process_id", lambda: next(process_ids))
    patch_shell(monkeypatch,
        "_foreground_window_hwnd", lambda: next(foreground_windows)
    )
    patch_shell(monkeypatch, "_find_window_hwnd", lambda _title: 4242)
    app._placement._open_panel_from_taskbar = lambda: calls.append("open")

    app._taskbar_activation_loop()

    assert calls == []


def test_panel_no_longer_has_browser_docking_behavior():
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    assert not hasattr(app, "_dock_to_browser")
    assert not hasattr(app, "_apply_stick_to_browser")
    assert not hasattr(app, "_stick_to_browser")


def test_native_drag_saves_final_bubble_position(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    saved = []

    patch_shell(monkeypatch,
        "_window_rect_by_title",
        lambda _title: (2160, 280, 2208, 328),
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title",
        lambda _title: (1920, 0, 3840, 1080),
    )
    monkeypatch.setattr(
        module.prefs, "save_prefs", lambda **kwargs: saved.append(kwargs) or {}
    )

    result = app.save_bubble_position()

    assert result["code"] == "BUBBLE_POSITION_SAVED"
    assert app._bubble_offset == (2160, 280)
    assert saved == [{"compact_offset_x": 2160, "compact_offset_y": 280}]


def test_native_drag_clamps_bubble_before_saving(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    moved = []
    saved = []
    patch_shell(monkeypatch,
        "_window_rect_by_title", lambda _title: (1950, 1100, 1998, 1148)
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title",
        lambda _title: (0, 0, 1920, 1080),
    )
    patch_shell(monkeypatch,
        "_set_bounds_by_title",
        lambda title, x, y, width, height: (
            moved.append((title, x, y, width, height)) or True
        ),
    )
    monkeypatch.setattr(
        module.prefs, "save_prefs", lambda **kwargs: saved.append(kwargs) or {}
    )

    result = app.save_bubble_position()

    assert result["ok"] is True
    assert moved == [
        (module.BUBBLE_WINDOW_TITLE, 1872, 1032, 48, 48)
    ]
    assert saved == [
        {"compact_offset_x": 1872, "compact_offset_y": 1032}
    ]


def test_show_panel_shows_window_and_hide_panel_hides_it(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class FakeWindow:
        on_top = False

        def resize(self, width, height):
            calls.append(("resize", width, height))

        def move(self, x, y):
            calls.append(("move", x, y))

        def evaluate_js(self, script):
            calls.append(("js", script))

        def show(self):
            calls.append(("show",))

        def hide(self):
            calls.append(("hide",))

    app.window = FakeWindow()
    patch_shell(monkeypatch,
        "_work_area_for_process_window", lambda _pid: (0, 0, 1920, 1080)
    )
    patch_shell(monkeypatch, "_window_rect_by_title", lambda _title: None)
    patch_shell(monkeypatch, "_set_process_window_bounds", lambda *_a: True)
    patch_shell(monkeypatch,
        "_bring_process_window_to_front", lambda **_kwargs: True
    )

    opened = app.show_panel()
    assert opened["code"] == "PANEL_OPENED"
    assert app._panel_visible is True
    assert ("show",) in calls

    app.hide_panel()
    assert app._panel_visible is False
    assert ("hide",) in calls


def test_native_foreground_fallback_hides_panel_after_grace(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._panel_visible = True
    app.api.is_action_running = lambda: False
    hidden = []
    app._placement.hide_panel = lambda: hidden.append(True)
    times = iter([10.0, 10.5])
    monkeypatch.setattr(time, "monotonic", lambda: next(times))

    app._track_panel_foreground(os.getpid() + 1)
    assert hidden == []
    app._track_panel_foreground(os.getpid() + 1)

    assert hidden == [True]


def test_native_foreground_fallback_hides_during_running_action(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._panel_visible = True
    app.api.is_action_running = lambda: True
    hidden = []
    app._placement.hide_panel = lambda: hidden.append(True)
    times = iter([20.0, 20.5])
    monkeypatch.setattr(time, "monotonic", lambda: next(times))

    app._track_panel_foreground(os.getpid() + 1)
    assert hidden == []
    app._track_panel_foreground(os.getpid() + 1)

    assert hidden == [True]


def test_blur_request_hides_panel_during_running_action(monkeypatch):
    app = panel_app.PanelApp()
    app._panel_visible = True
    app._panel_pointer_inside = False
    app.api.is_action_running = lambda: True
    hidden = []
    app._placement.hide_panel = lambda: hidden.append(True)
    patch_shell(monkeypatch,
        "_foreground_process_id",
        lambda: os.getpid() + 1,
    )

    result = app.request_panel_hide()

    assert result["code"] == "PANEL_HIDDEN_ON_BLUR"
    assert hidden == [True]


def test_native_foreground_keeps_panel_while_pointer_is_inside(monkeypatch):
    app = panel_app.PanelApp()
    app._panel_visible = True
    app._panel_hide_pending = True
    app._panel_focus_lost_since = 10.0
    hidden = []
    app._placement.hide_panel = lambda: hidden.append(True)

    result = app.set_panel_pointer_inside(True)
    app._track_panel_foreground(os.getpid() + 1)

    assert result["code"] == "PANEL_POINTER_INSIDE"
    assert hidden == []
    assert app._panel_hide_pending is False
    assert app._panel_focus_lost_since == 0.0


def test_blur_request_keeps_panel_while_pointer_is_inside(monkeypatch):
    app = panel_app.PanelApp()
    app._panel_visible = True
    app._panel_pointer_inside = True
    hidden = []
    app._placement.hide_panel = lambda: hidden.append(True)
    patch_shell(monkeypatch,
        "_foreground_process_id",
        lambda: os.getpid() + 1,
    )

    result = app.request_panel_hide()

    assert result["code"] == "PANEL_POINTER_KEPT"
    assert hidden == []


def test_show_panel_positions_beside_bubble_and_clamps(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    bounds_calls = []

    class FakeWindow:
        on_top = False

        def resize(self, *_args):
            pass

        def move(self, *_args):
            pass

        def evaluate_js(self, script):
            pass

        def show(self):
            pass

    app.window = FakeWindow()
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 96)
    # Bubble sát góc phải-dưới → panel phải bung sang TRÁI và clamp vào trong.
    patch_shell(monkeypatch,
        "_window_rect_by_title", lambda _title: (1880, 1040, 1934, 1094)
    )
    patch_shell(monkeypatch,
        "_work_area_for_process_window", lambda _pid: (0, 0, 1920, 1080)
    )

    def set_bounds(_pid, x, y, width, height):
        bounds_calls.append((x, y, width, height))
        return True

    patch_shell(monkeypatch, "_set_process_window_bounds", set_bounds)
    patch_shell(monkeypatch,
        "_bring_process_window_to_front", lambda **_kwargs: True
    )

    app.show_panel()

    # Bubble ở nửa phải (x=1880 > 960) → panel bên trái: 1880-440-10=1430.
    # y=1040 bị clamp xuống 1080-620=460 để thấy đủ.
    assert bounds_calls == [(1430, 460, module.WINDOW_WIDTH, module.WINDOW_HEIGHT)]


def test_panel_keeps_two_column_logical_width_at_125_percent_scale(
    monkeypatch,
):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class FakeWindow:
        def resize(self, *_args):
            pass

        def move(self, *_args):
            pass

    app.window = FakeWindow()
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 120)
    patch_shell(monkeypatch,
        "_window_rect_by_title",
        lambda _title: (1880, 500, 1928, 548),
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title",
        lambda _title: (0, 0, 1920, 1080),
    )
    patch_shell(monkeypatch,
        "_set_process_window_bounds",
        lambda _pid, x, y, width, height: (
            calls.append((x, y, width, height)) or True
        ),
    )

    app._position_panel_beside_bubble()

    physical_width, physical_height = win32_window._scale_logical_size(
        module.WINDOW_WIDTH,
        module.WINDOW_HEIGHT,
        120,
    )
    assert (physical_width, physical_height) == (550, 775)
    assert calls == [(1320, 305, physical_width, physical_height)]
    assert round(physical_width * 96 / 120) == module.WINDOW_WIDTH


def test_panel_pywebview_fallback_uses_logical_size_at_high_dpi(monkeypatch):
    import wfx_panel.panel_app as module

    calls = []

    class FakeWindow:
        def resize(self, width, height):
            calls.append(("resize", width, height))

        def move(self, x, y):
            calls.append(("move", x, y))

    app = module.PanelApp()
    app.window = FakeWindow()
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 144)
    patch_shell(monkeypatch,
        "_window_rect_by_title",
        lambda _title: (1800, 300, 1848, 348),
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title",
        lambda _title: (0, 0, 1920, 1200),
    )
    patch_shell(monkeypatch,
        "_set_process_window_bounds",
        lambda *_args: False,
    )

    app._position_panel_beside_bubble()

    assert ("resize", module.WINDOW_WIDTH, module.WINDOW_HEIGHT) in calls


def test_panel_stays_inside_bubble_monitor_at_all_four_corners(monkeypatch):
    import wfx_panel.panel_app as module

    # Màn hình phụ nằm bên trái màn hình chính để bắt cả toạ độ âm.
    area = (-1600, 0, 0, 900)
    corners = (
        (-1600, 0, -1552, 48),
        (-48, 0, 0, 48),
        (-1600, 852, -1552, 900),
        (-48, 852, 0, 900),
    )

    class FakeWindow:
        def resize(self, *_args):
            pass

        def move(self, *_args):
            pass

    app = module.PanelApp()
    app.window = FakeWindow()
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 96)
    patch_shell(monkeypatch, "_work_area_for_window_title", lambda _title: area)

    for bubble in corners:
        calls = []
        patch_shell(monkeypatch,
            "_window_rect_by_title", lambda _title, rect=bubble: rect
        )
        patch_shell(monkeypatch,
            "_set_process_window_bounds",
            lambda _pid, x, y, width, height, output=calls: (
                output.append((x, y, width, height)) or True
            ),
        )

        app._position_panel_beside_bubble()

        assert len(calls) == 1
        x, y, width, height = calls[0]
        assert area[0] <= x <= area[2] - width
        assert area[1] <= y <= area[3] - height
        assert (width, height) == (module.WINDOW_WIDTH, module.WINDOW_HEIGHT)


def test_panel_shrinks_to_fit_a_small_work_area(monkeypatch):
    import wfx_panel.panel_app as module

    area = (100, 50, 420, 350)
    calls = []

    class FakeWindow:
        def resize(self, *_args):
            pass

        def move(self, *_args):
            pass

    app = module.PanelApp()
    app.window = FakeWindow()
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 96)
    patch_shell(monkeypatch,
        "_window_rect_by_title", lambda _title: (372, 302, 420, 350)
    )
    patch_shell(monkeypatch, "_work_area_for_window_title", lambda _title: area)
    patch_shell(monkeypatch,
        "_set_process_window_bounds",
        lambda _pid, x, y, width, height: calls.append((x, y, width, height)) or True,
    )

    app._position_panel_beside_bubble()

    assert calls == [(100, 50, 320, 300)]


def test_bubble_loaded_repairs_an_offscreen_saved_position(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    moved = []
    saved = []
    rects = iter(
        [
            (1950, 1100, 2010, 1160),
            (1860, 1020, 1920, 1080),
        ]
    )
    patch_shell(monkeypatch,
        "_window_rect_by_title_any_state", lambda _title: next(rects)
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title_any_state",
        lambda _title: (0, 0, 1920, 1080),
    )
    patch_shell(monkeypatch,
        "_set_bounds_by_title",
        lambda title, x, y, width, height: (
            moved.append((title, x, y, width, height)) or True
        ),
    )
    patch_shell(monkeypatch,
        "_set_smooth_corners_by_title", lambda *_args, **_kwargs: True
    )
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 120)
    monkeypatch.setattr(
        module.prefs, "save_prefs", lambda **kwargs: saved.append(kwargs) or {}
    )

    app._on_bubble_loaded()

    assert moved == [
        (
            module.BUBBLE_WINDOW_TITLE,
            1860,
            1020,
            60,
            60,
        )
    ]
    assert saved == [
        {
            "compact_offset_x": 1860,
            "compact_offset_y": 1020,
        }
    ]


def test_bubble_loaded_preserves_48_logical_pixels_at_150_percent(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    moved = []
    rects = iter([(100, 100, 148, 148), (100, 100, 172, 172)])
    patch_shell(monkeypatch,
        "_window_rect_by_title_any_state", lambda _title: next(rects)
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title_any_state",
        lambda _title: (0, 0, 1920, 1080),
    )
    patch_shell(monkeypatch,
        "_set_bounds_by_title",
        lambda title, x, y, width, height: (
            moved.append((title, x, y, width, height)) or True
        ),
    )
    patch_shell(monkeypatch,
        "_set_smooth_corners_by_title", lambda *_args, **_kwargs: True
    )
    patch_shell(monkeypatch, "_window_dpi_by_title", lambda _title: 144)
    monkeypatch.setattr(module.prefs, "save_prefs", lambda **_kwargs: {})

    app._on_bubble_loaded()

    assert moved == [
        (
            module.BUBBLE_WINDOW_TITLE,
            100,
            100,
            72,
            72,
        )
    ]


def test_bubble_bounds_reject_false_success_until_rect_is_exact(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    patch_shell(monkeypatch,
        "_window_rect_by_title_any_state",
        lambda _title: (100, 100, 220, 139),
    )
    patch_shell(monkeypatch,
        "_work_area_for_window_title_any_state",
        lambda _title: (0, 0, 1920, 1080),
    )
    patch_shell(monkeypatch, "_set_bounds_by_title", lambda *_args: True)
    patch_shell(monkeypatch,
        "_set_smooth_corners_by_title", lambda *_args, **_kwargs: True
    )

    assert app._enforce_bubble_native_bounds() is False


def test_bubble_context_menu_can_hide_to_tray(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class FakeWindow:
        def hide(self):
            calls.append(("panel-hide",))

    class FakeBubble:
        def hide(self):
            calls.append(("bubble-hide",))

    app.window = FakeWindow()
    app.bubble_window = FakeBubble()
    app._panel_visible = True
    result = app.choose_bubble_menu("exit")

    assert result["code"] == "HIDDEN_TO_TRAY"
    assert ("bubble-hide",) in calls
    assert app._bubble_hidden is True
    assert app._panel_visible is False


def test_bubble_context_menu_shows_dedicated_dpi_aware_popup(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app.bubble_menu_window = object()
    shown = []
    monkeypatch.setattr(
        app._bubble, "_bubble_menu_position", lambda: (1400, 200, 230, 103)
    )
    patch_shell(monkeypatch,
        "_native_popup_visibility",
        lambda *args, **kwargs: shown.append((args, kwargs)) or True,
    )
    patch_shell(monkeypatch,
        "_set_smooth_corners_by_title", lambda _title: True
    )

    result = app.bubble_context_menu()

    assert result["code"] == "MENU_OPENED"
    assert shown == [
        (
            (win32_window.BUBBLE_MENU_TITLE, True, 1400, 200, 230, 103),
            {"activate": True},
        )
    ]
    assert app._bubble_menu_visible is True


def test_bubble_menu_webview_is_created_only_on_first_use(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []

    class Event:
        def __iadd__(self, handler):
            return self

    class FakeWindow:
        events = type("Events", (), {"loaded": Event(), "closing": Event()})()

    class ImmediateThread:
        def __init__(self, *, target, **_kwargs):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(module.threading, "Thread", ImmediateThread)
    monkeypatch.setattr(
        module.webview,
        "create_window",
        lambda *args, **kwargs: calls.append((args, kwargs)) or FakeWindow(),
    )

    assert app.bubble_menu_window is None
    assert app._ensure_bubble_menu_window() is True
    assert app._ensure_bubble_menu_window() is True
    assert len(calls) == 1
    assert calls[0][1]["hidden"] is True


def test_dismiss_bubble_menu_destroys_its_temporary_webview():
    app = panel_app.PanelApp()
    calls = []

    class FakeWindow:
        def hide(self):
            calls.append("hide")

        def destroy(self):
            calls.append("destroy")

    app.bubble_menu_window = FakeWindow()
    app._bubble_menu_visible = True

    result = app.dismiss_bubble_menu()

    assert result["code"] == "MENU_DISMISSED"
    assert app._bubble_menu_destroyed.wait(timeout=1)
    assert calls == ["hide", "destroy"]
    assert app.bubble_menu_window is None


def test_late_bubble_menu_loaded_event_does_not_hide_open_menu(monkeypatch):
    calls = []
    app = panel_app.PanelApp()
    app._bubble_menu_visible = True
    patch_shell(monkeypatch,
        "_native_popup_visibility",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    patch_shell(monkeypatch,
        "_set_smooth_corners_by_title",
        lambda title: calls.append((title,)),
    )

    app._on_bubble_menu_loaded()

    assert app._bubble_menu_visible is True
    assert calls == [(win32_window.BUBBLE_MENU_TITLE,)]


def test_requested_taskbar_minimize_event_does_not_reopen_panel(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    app._taskbar_minimize_requested = True
    monkeypatch.setattr(
        module.threading,
        "Thread",
        lambda **_kwargs: calls.append("thread"),
    )

    app._on_bubble_minimized()

    assert calls == []
    assert app._taskbar_minimize_requested is False


def test_native_bubble_right_click_fallback_opens_menu(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    states = iter([(True, True), (False, True)])

    class FakeStop:
        count = 0

        def wait(self, _seconds):
            self.count += 1
            return self.count > 2

    app._stop_status = FakeStop()
    app._bubble.note_bubble_interaction = lambda: calls.append("noted") or {"ok": True}
    app._bubble.bubble_context_menu = lambda: calls.append("menu") or {"ok": True}
    patch_shell(monkeypatch, "_find_window_hwnd", lambda _title: 123)
    patch_shell(monkeypatch,
        "_right_mouse_state_over_hwnd", lambda _hwnd: next(states)
    )

    app._bubble_context_menu_loop()

    assert calls == ["noted", "menu"]


def test_click_outside_dismisses_bubble_menu_after_opening_click_is_released(
    monkeypatch,
):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    app._bubble_menu_visible = True
    menu_states = iter(
        [
            (True, False),   # click chuột phải vừa mở menu vẫn còn giữ
            (False, False),  # đã nhả: bắt đầu lắng nghe click mới
            (True, False),   # click tiếp theo ở ngoài menu
        ]
    )

    class FakeStop:
        count = 0

        def wait(self, _seconds):
            self.count += 1
            return self.count > 3

    app._stop_status = FakeStop()

    def dismiss():
        calls.append("dismiss")
        app._bubble_menu_visible = False
        return {"ok": True}

    app._bubble.dismiss_bubble_menu = dismiss
    patch_shell(monkeypatch,
        "_find_window_hwnd",
        lambda title: 456 if title == win32_window.BUBBLE_MENU_TITLE else 123,
    )
    patch_shell(monkeypatch,
        "_mouse_buttons_state_over_hwnd",
        lambda _hwnd: next(menu_states),
    )
    patch_shell(monkeypatch,
        "_right_mouse_state_over_hwnd", lambda _hwnd: (False, False)
    )

    app._bubble_context_menu_loop()

    assert calls == ["dismiss"]


def test_click_inside_does_not_dismiss_bubble_menu(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    app._bubble_menu_visible = True
    menu_states = iter([(False, False), (True, True)])

    class FakeStop:
        count = 0

        def wait(self, _seconds):
            self.count += 1
            return self.count > 2

    app._stop_status = FakeStop()
    app._bubble.dismiss_bubble_menu = lambda: calls.append("dismiss")
    patch_shell(monkeypatch,
        "_find_window_hwnd",
        lambda title: 456 if title == win32_window.BUBBLE_MENU_TITLE else 123,
    )
    patch_shell(monkeypatch,
        "_mouse_buttons_state_over_hwnd",
        lambda _hwnd: next(menu_states),
    )
    patch_shell(monkeypatch,
        "_right_mouse_state_over_hwnd", lambda _hwnd: (False, False)
    )

    app._bubble_context_menu_loop()

    assert calls == []


def test_tray_menu_has_commands_without_a_default_open_action(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    items = []
    menu_values = []

    def menu_item(label, action, **options):
        item = (label, action, options)
        items.append(item)
        return item

    class FakeIcon:
        def __init__(self, _name, _image, _title, menu, **_options):
            menu_values.extend(menu)

        def run(self, setup=None):
            if setup is not None:
                setup(self)

    monkeypatch.setattr(Image, "open", lambda _path: object())
    monkeypatch.setattr(pystray, "MenuItem", menu_item)
    monkeypatch.setattr(pystray, "Menu", lambda *values: values)
    patch_shell(monkeypatch, "_WfxTrayIcon", FakeIcon)

    app._build_tray()

    assert [label for label, _action, _options in items] == [
        "Hiện WFX Smart",
        "Thoát và đóng trình duyệt",
        "Thoát, giữ trình duyệt",
    ]
    assert all(options.get("default") is not True for _, _, options in items)
    assert len(menu_values) == 3


def test_tray_right_click_suppresses_taskbar_activation(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._taskbar_focus_armed = True
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)

    app._note_tray_context_menu()

    assert app._taskbar_focus_armed is False
    assert app._bubble_direct_action_until == (
        100.0 + module.BUBBLE_DIRECT_ACTION_SUPPRESS_SECONDS
    )


def test_native_tray_icon_reports_right_click_before_backend(monkeypatch):

    calls = []
    monkeypatch.setattr(
        pystray.Icon,
        "_on_notify",
        lambda _self, wparam, lparam: calls.append(("backend", wparam, lparam)),
        raising=False,
    )
    icon = object.__new__(app_tray._WfxTrayIcon)
    icon._running = False
    icon._icon_handle = None
    icon._on_context_menu = lambda: calls.append(("context",))

    icon._on_notify(12, app_tray.TRAY_RIGHT_BUTTON_UP)

    assert calls == [
        ("context",),
        ("backend", 12, app_tray.TRAY_RIGHT_BUTTON_UP),
    ]


def test_native_tray_icon_double_click_restores_app_without_backend(monkeypatch):

    calls = []
    monkeypatch.setattr(
        pystray.Icon,
        "_on_notify",
        lambda _self, wparam, lparam: calls.append(("backend", wparam, lparam)),
        raising=False,
    )
    icon = object.__new__(app_tray._WfxTrayIcon)
    icon._running = False
    icon._icon_handle = None
    icon._on_context_menu = None
    icon._on_activate = lambda: calls.append(("activate",))

    icon._on_notify(12, app_tray.TRAY_LEFT_BUTTON_DOUBLE_CLICK)

    assert calls == [("activate",)]


def test_native_tray_balloon_click_opens_the_panel(monkeypatch):
    """Bấm vào thân toast phải mở lại panel để xem kết quả.

    Windows gửi NIN_BALLOONUSERCLICK chứ không phải WM_LBUTTONUP khi user bấm
    toast. pystray không xử lý message này, nên nếu override không bắt thì cú
    bấm rơi vào backend và không làm gì — user buộc phải bấm bubble.
    """

    calls = []
    monkeypatch.setattr(
        pystray.Icon,
        "_on_notify",
        lambda _self, wparam, lparam: calls.append(("backend", wparam, lparam)),
        raising=False,
    )
    icon = object.__new__(app_tray._WfxTrayIcon)
    icon._running = False
    icon._icon_handle = None
    icon._on_context_menu = None
    icon._on_activate = lambda: calls.append(("activate",))

    icon._on_notify(12, app_tray.TRAY_BALLOON_USER_CLICK)

    assert calls == [("activate",)]


class _FakeEvents:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self


class _FakeWindow:
    def __init__(self, title, url, **kwargs):
        self.title = title
        self.url = url
        self.kwargs = kwargs
        self.events = type("E", (), {"closed": _FakeEvents()})()
        self.shown = 0
        self.scripts = []

    def show(self):
        self.shown += 1

    def evaluate_js(self, script):
        self.scripts.append(script)


def _patch_manual_window(monkeypatch, module):
    created = []

    def create_window(title, **kwargs):
        options = dict(kwargs)
        url = options.pop("url", None)
        window = _FakeWindow(title, url, **options)
        created.append(window)
        return window

    monkeypatch.setattr(module.webview, "create_window", create_window)
    return created


def test_wfx_manual_mo_cua_so_rieng(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    created = _patch_manual_window(monkeypatch, module)

    result = app.open_wfx_manual()

    assert result["code"] == "MANUAL_OPENED"
    assert len(created) == 1
    assert created[0].kwargs["width"] == 1000
    assert created[0].kwargs["height"] == 720
    assert str(module.MANUAL_INDEX) == created[0].url
    assert app.manual_window is created[0]
    assert created[0].shown == 1


def test_wfx_manual_khong_tao_cua_so_trung(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    created = _patch_manual_window(monkeypatch, module)

    app.open_wfx_manual()
    result = app.open_wfx_manual()

    assert result["code"] == "MANUAL_FOCUSED"
    assert len(created) == 1
    assert created[0].shown == 2


def test_wfx_manual_tao_cua_so_dong_ngoai_main_thread(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    thread_names = []

    def create_window(title, **kwargs):
        thread_names.append(threading.current_thread().name)
        options = dict(kwargs)
        url = options.pop("url", None)
        return _FakeWindow(title, url, **options)

    monkeypatch.setattr(module.webview, "create_window", create_window)

    assert app.open_wfx_manual()["ok"] is True
    assert thread_names and thread_names[0] != "MainThread"


def test_mo_manual_thu_panel_sau_khi_cua_so_san_sang(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    hidden = []
    monkeypatch.setattr(app._placement, "hide_panel", lambda: hidden.append(True))
    _patch_manual_window(monkeypatch, module)

    result = app.open_wfx_manual()

    assert result["ok"] is True
    assert hidden == [True]


def test_wfx_manual_khong_ghim_tren_cung_du_panel_luon_tren_cung(monkeypatch):
    # User đọc hướng dẫn song song với Chrome: cửa sổ này không được che
    # trình duyệt làm việc dù panel đang bật `Luôn trên cùng`.
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._always_on_top = True
    created = _patch_manual_window(monkeypatch, module)

    assert app.open_wfx_manual()["ok"] is True
    assert created[0].kwargs["on_top"] is False


def test_wfx_manual_dieu_huong_toi_muc_khi_da_mo(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    created = _patch_manual_window(monkeypatch, module)

    app.open_wfx_manual()
    app.open_wfx_manual("bat-dau-dang-nhap")

    assert any("wfxManualGoTo" in script for script in created[0].scripts)
    assert any("bat-dau-dang-nhap" in script for script in created[0].scripts)


def test_manual_bridge_tra_ve_sach_kem_theme_va_dich(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    _patch_manual_window(monkeypatch, module)
    app.open_wfx_manual("bat-dau-dang-nhap")

    payload = module._ManualBridge(app).get_manual_book()

    assert payload["entries"]["bat-dau-dang-nhap"]["title"]
    assert payload["theme"] in {"light", "dark", "system"}
    assert payload["target"] == "bat-dau-dang-nhap"
    assert payload["manual_url"] == module.WFX_MANUAL_URL


def test_manual_bridge_mo_trang_web_wfx(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    calls = []
    monkeypatch.setattr(
        app_bridges.webbrowser,
        "open",
        lambda url, *, new: calls.append((url, new)) or True,
    )

    result = module._ManualBridge(app).open_manual_external()

    assert result["ok"] is True
    assert calls == [(module.WFX_MANUAL_URL, 2)]


def test_hop_thoai_in_manual_dung_webview2_native(monkeypatch):

    shown = []
    ui_thread = {"active": False}

    class FakeCore:
        def ShowPrintUI(self, kind):
            shown.append(kind)

    class FakeWebView:
        @property
        def CoreWebView2(self):
            assert ui_thread["active"], "CoreWebView2 phải được đọc trên UI thread"
            return FakeCore()

    class FakeNative:
        browser = type("Browser", (), {"webview": FakeWebView()})()

        @staticmethod
        def Invoke(action):
            ui_thread["active"] = True
            try:
                action()
            finally:
                ui_thread["active"] = False

    window = type("Window", (), {"native": FakeNative()})()
    monkeypatch.setattr(
        app_helpers,
        "_webview2_print_bindings",
        lambda: (lambda callback: callback, "system"),
    )

    assert app_helpers._show_webview2_print_dialog(window) is True
    assert shown == ["system"]


def test_manual_bridge_mo_hop_thoai_in_native(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app.manual_window = object()
    monkeypatch.setattr(
        app_manual, "_show_webview2_print_dialog", lambda _window: True
    )

    result = module._ManualBridge(app).print_manual()

    assert result["ok"] is True
    assert result["code"] == "MANUAL_PRINT_OPENED"


def test_manual_entry_cho_module_catalog():
    import wfx_panel.panel_app as module

    app = module.PanelApp()

    assert app.manual_entry_for_module("0003_6200")
    assert app.manual_entry_for_module("khong-co-that") == ""


def test_danh_sach_ma_loi_co_huong_dan():
    import wfx_panel.panel_app as module

    codes = module.PanelApp().manual_error_codes()

    assert "LOGIN_FAILED" in codes


def test_khong_bao_tin_moi_khi_cai_moi(monkeypatch, tmp_path):
    import wfx_panel.panel_app as module

    monkeypatch.setattr(module.prefs, "DATA_DIR", tmp_path)

    assert module.PanelApp().manual_has_news() is False


def test_bao_tin_moi_sau_khi_cap_nhat(monkeypatch, tmp_path):
    import wfx_panel.panel_app as module

    monkeypatch.setattr(module.prefs, "DATA_DIR", tmp_path)
    module.prefs.save_prefs(tmp_path, manual_seen_version="1.0.9")

    assert module.PanelApp().manual_has_news() is True


def test_mo_manual_xoa_cham_bao(monkeypatch, tmp_path):
    import wfx_panel.panel_app as module

    monkeypatch.setattr(module.prefs, "DATA_DIR", tmp_path)
    module.prefs.save_prefs(tmp_path, manual_seen_version="1.0.9")
    app = module.PanelApp()
    _patch_manual_window(monkeypatch, module)

    app.open_wfx_manual()

    assert app.manual_has_news() is False


def test_runtime_on_top_setting_updates_pywebview_window():
    from wfx_panel.panel_app import PanelApp

    app = PanelApp()

    class FakeWindow:
        on_top = True

    app.window = FakeWindow()
    app._apply_always_on_top(False)
    assert app.window.on_top is False
    assert app._always_on_top is False


def test_focus_automation_browser_only_runs_when_the_user_turned_it_on(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    focused = []

    class FakeLogin:
        @staticmethod
        def automation_browser_pid():
            return 922200

    app.api._login = FakeLogin()
    patch_shell(monkeypatch,
        "_bring_process_window_to_front",
        lambda pid, *, on_top: focused.append((pid, on_top)) or True,
    )

    assert app.focus_automation_browser()["code"] == "CHROME_FOCUS_DISABLED"
    assert focused == []

    app.set_focus_chrome_on_module_state(True)
    assert app.focus_automation_browser()["code"] == "CHROME_FOCUSED"
    assert focused == [(922200, None)]

    app.set_focus_chrome_on_module_state(False)
    assert app.focus_automation_browser()["code"] == "CHROME_FOCUS_DISABLED"
    assert focused == [(922200, None)]


def _shell_source() -> str:
    """Source của cả lớp vỏ desktop: panel_app + mọi controller trong app/."""
    root = Path(panel_app.__file__).parent
    files = [Path(panel_app.__file__), *sorted((root / "app").glob("*.py"))]
    return "\n".join(path.read_text(encoding="utf-8") for path in files)


def test_only_panel_and_bubble_webviews_are_created_at_startup():
    source = _shell_source()
    assert "url=str(BUBBLE_INDEX)" in source
    assert "url=str(BUBBLE_MENU_INDEX)" in source
    assert "def _ensure_bubble_menu_window" in source
    assert "self.notification_window" not in source
    # Bubble bắt sự kiện đóng để thu vào tray thay vì huỷ.
    assert "self.bubble_window.events.closing += self._on_bubble_closing" in source
    # Click taskbar phải mở đầy đủ UI, cả khi Windows phát minimize/restore
    # hoặc chỉ chuyển foreground về bubble.
    assert "self.bubble_window.events.minimized += self._on_bubble_minimized" in source
    assert "self.bubble_window.events.restored += self._on_bubble_restored" in source
    assert "target=self._taskbar_activation_loop" in source
    assert "target=self._bubble_context_menu_loop" in source
    # Panel tự thu khi mất focus qua kiểm tra foreground.
    assert "_foreground_process_id()" in source


def test_update_notification_is_automatic_but_only_once_per_release(monkeypatch):
    import wfx_panel.panel_app as module

    app = module.PanelApp()
    app._last_update_notice = ""
    app._toast_enabled = True
    app.window = None
    notices = []
    saved = []

    class FakeTray:
        def notify(self, message, title=None):
            notices.append((message, title))

    app.tray = FakeTray()
    app.api.check_for_updates = lambda: {
        "ok": True,
        "code": "UPDATE_AVAILABLE",
        "can_update": True,
        "notice_id": "release-110",
        "version": "1.1.0",
    }
    monkeypatch.setattr(
        module.prefs,
        "save_prefs",
        lambda **kwargs: saved.append(kwargs) or {},
    )

    app._check_update_once()
    app._check_update_once()
    assert len(notices) == 1
    assert "Cập nhật ngay" in notices[0][0]
    assert saved == [{"last_update_notice": "release-110"}]


def test_packaged_startup_clears_the_run_key_left_by_the_old_default(monkeypatch):
    import wfx_panel.panel_app as module

    calls = []
    monkeypatch.setattr(module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(module.prefs, "load_prefs", lambda: {"autostart": False})
    monkeypatch.setattr(
        module.autostart, "sync", lambda enabled: calls.append(enabled) or False
    )
    monkeypatch.setattr(
        module.prefs, "save_prefs", lambda **kwargs: calls.append(kwargs)
    )

    assert module._sync_packaged_autostart() is False
    assert calls == [False]


def test_packaged_startup_syncs_chosen_autostart(monkeypatch):
    import wfx_panel.panel_app as module

    calls = []
    monkeypatch.setattr(module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(module.prefs, "load_prefs", lambda: {"autostart": True})
    monkeypatch.setattr(
        module.autostart,
        "sync",
        lambda enabled: calls.append(enabled) or True,
    )
    monkeypatch.setattr(
        module.prefs,
        "save_prefs",
        lambda **kwargs: calls.append(kwargs),
    )

    assert module._sync_packaged_autostart() is True
    assert calls == [True]


def test_source_startup_never_registers_python_as_autostart(monkeypatch):
    import wfx_panel.panel_app as module

    monkeypatch.delattr(module.sys, "frozen", raising=False)
    monkeypatch.setattr(
        module.autostart,
        "sync",
        lambda _enabled: (_ for _ in ()).throw(AssertionError("must not sync")),
    )
    assert module._sync_packaged_autostart() is None


def test_packaged_autostart_failure_is_reflected_in_preferences(monkeypatch):
    import wfx_panel.panel_app as module

    saved = []
    monkeypatch.setattr(module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(module.prefs, "load_prefs", lambda: {"autostart": True})
    monkeypatch.setattr(module.autostart, "sync", lambda _enabled: False)
    monkeypatch.setattr(
        module.prefs,
        "save_prefs",
        lambda **kwargs: saved.append(kwargs),
    )

    assert module._sync_packaged_autostart() is False
    assert saved == [{"autostart": False}]


def test_webview_processes_are_capped_before_webview_starts(monkeypatch):
    import types

    import webview.platforms

    import wfx_panel.panel_app as module

    source = Path(module.__file__).read_text(encoding="utf-8")
    assert (
        "_install_webview2_arguments()\n"
        "        webview.start(background, private_mode=True)"
    ) in source.replace("\r\n", "\n")
    # Không đẩy cờ vào environment: Chrome automation là tiến trình con của panel.
    assert "os.environ.setdefault(" not in source

    fake = types.ModuleType("webview.platforms.edgechromium")
    installed = []
    monkeypatch.setattr(module.os, "name", "nt")
    monkeypatch.setitem(module.sys.modules, fake.__name__, fake)
    monkeypatch.setattr(webview.platforms, "edgechromium", fake, raising=False)
    monkeypatch.setattr(
        module.webview2_args,
        "install",
        lambda edgechromium: installed.append(edgechromium) or True,
    )

    assert module._install_webview2_arguments() is True
    assert installed == [fake]


def test_webview_arguments_failure_does_not_block_startup(monkeypatch):
    import types

    import webview.platforms

    import wfx_panel.panel_app as module

    fake = types.ModuleType("webview.platforms.edgechromium")
    monkeypatch.setitem(module.sys.modules, fake.__name__, fake)
    monkeypatch.setattr(webview.platforms, "edgechromium", fake, raising=False)
    records = []

    def broken(_edgechromium):
        raise RuntimeError("pythonnet missing")

    monkeypatch.setattr(module.os, "name", "nt")
    monkeypatch.setattr(module.webview2_args, "install", broken)
    monkeypatch.setattr(
        module.crash_log,
        "record",
        lambda event, **details: records.append((event, details)),
    )

    assert module._install_webview2_arguments() is False
    assert records == [("WEBVIEW2_ARGUMENTS_SKIPPED", {"error": "RuntimeError"})]


def test_quit_destroys_every_window_so_the_process_can_exit(monkeypatch):
    """pywebview chỉ gọi Application.Exit khi KHÔNG còn cửa sổ nào.

    winforms.BrowserView.on_close chỉ shutdown khi
    ``len(BrowserView.instances) == 0``. Nếu quit() bỏ sót một cửa sổ thì vòng
    lặp thông điệp không bao giờ kết thúc, ``webview.start()`` không trả về và
    process vẫn sống sau khi user bấm Thoát ở tray.
    """
    app = panel_app.PanelApp()
    destroyed = []

    class FakeWindow:
        def __init__(self, name):
            self.name = name

        def destroy(self):
            destroyed.append(self.name)

    # Đúng bộ cửa sổ mà run() tạo, cộng Manual mở theo yêu cầu người dùng.
    app.window = FakeWindow("panel")
    app.bubble_window = FakeWindow("bubble")
    app.bubble_menu_window = FakeWindow("bubble_menu")
    app.manual_window = FakeWindow("manual")
    app.tray = None
    app.lock = None
    monkeypatch.setattr(panel_app.keyboard, "remove_hotkey", lambda _hotkey: None)

    app.quit()

    assert sorted(destroyed) == [
        "bubble",
        "bubble_menu",
        "manual",
        "panel",
    ]


def test_quit_can_request_closing_the_work_browser(monkeypatch):
    app = panel_app.PanelApp()
    calls = []

    class FakeAPI:
        @staticmethod
        def shutdown(close_browser=False):
            calls.append(close_browser)

    app.api = FakeAPI()
    app.window = None
    app.bubble_window = None
    app.bubble_menu_window = None
    app.manual_window = None
    app.tray = None
    app.lock = None
    monkeypatch.setattr(panel_app.keyboard, "remove_hotkey", lambda _hotkey: None)

    app.quit(close_browser=True)

    assert calls == [True]


def test_quit_survives_a_window_that_fails_to_destroy(monkeypatch):
    """Một cửa sổ lỗi không được chặn việc hủy các cửa sổ còn lại."""
    app = panel_app.PanelApp()
    destroyed = []

    class BrokenWindow:
        def destroy(self):
            raise RuntimeError("WebView2 đã biến mất")

    class FakeWindow:
        def __init__(self, name):
            self.name = name

        def destroy(self):
            destroyed.append(self.name)

    app.window = FakeWindow("panel")
    app.bubble_window = BrokenWindow()
    app.bubble_menu_window = FakeWindow("bubble_menu")
    app.manual_window = None
    app.tray = None
    app.lock = None
    monkeypatch.setattr(panel_app.keyboard, "remove_hotkey", lambda _hotkey: None)

    app.quit()

    assert sorted(destroyed) == ["bubble_menu", "panel"]


def test_result_payload_tells_the_ui_which_flow_produced_it():
    """UI phải phân biệt được kết quả do user bấm với kiểm tra nền.

    Nếu không, một heartbeat hỏng lúc 4 phút/lần sẽ ép mở sheet tài khoản bị
    khóa ngay giữa lúc người dùng đang làm việc khác.
    """
    import json

    from wfx_panel.panel_app import PanelApp

    app = PanelApp()
    scripts = []

    class Window:
        def evaluate_js(self, script):
            scripts.append(script)

    app.window = Window()
    app._show_notification = lambda result, **context: None

    app._on_result(
        "maintain_session",
        {"ok": False, "code": "LOGIN_TIMEOUT", "message": "chậm"},
        0.1,
    )

    assert len(scripts) == 1
    payload = json.loads(
        scripts[0][len("window.wfxHandleBackendResult(") : -1]
    )
    assert payload["method"] == "maintain_session"
    assert payload["code"] == "LOGIN_TIMEOUT"
