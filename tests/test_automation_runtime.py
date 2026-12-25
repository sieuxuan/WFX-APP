import json
import threading
import time
from types import SimpleNamespace

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from wfx_panel.automation import runtime


def test_runtime_releases_connections_after_each_flow(monkeypatch):
    # Không giữ CDP attach giữa các flow: mỗi flow một driver riêng và bị nhả
    # ngay khi xong. Nhờ vậy tab người dùng tự mở trong Chrome không bị
    # auto-attach pause ("Debugger paused in another tab") hay treo khi đóng.
    factory = FakeFactory()
    worker = runtime.AutomationRuntime()
    monkeypatch.setattr(runtime, "_sync_playwright", lambda: factory)
    try:
        worker.execute(lambda: worker.playwright_start())
        worker.execute(lambda: worker.playwright_start())
        assert len(factory.instances) == 2
        assert factory.instances[0].stop_calls == 1
        assert factory.instances[1].stop_calls == 1
    finally:
        worker.shutdown()


class FakePlaywright:
    def __init__(self):
        self.chromium = object()
        self.stop_calls = 0

    def stop(self):
        self.stop_calls += 1


class FakeFactory:
    def __init__(self):
        self.instances = []

    def start(self):
        playwright = FakePlaywright()
        self.instances.append(playwright)
        return playwright


class FakeContext:
    def __init__(self):
        self.handlers = {}
        self.pages = []

    def on(self, event, handler):
        self.handlers.setdefault(event, []).append(handler)

    def emit(self, event, payload):
        for handler in self.handlers.get(event, []):
            handler(payload)


class FakeDownload:
    def __init__(self, name="bao-cao.xlsx", artifact_path="artifact-guid"):
        self.suggested_filename = name
        self.artifact_path = artifact_path
        self.saved_to = None
        self.path_calls = 0

    def save_as(self, target):
        self.saved_to = str(target)

    def path(self):
        self.path_calls += 1
        return self.artifact_path


@pytest.mark.parametrize("in_worker", [False, True])
def test_every_cdp_connection_preserves_dialogs_without_a_flow_handler(in_worker):
    worker = runtime.AutomationRuntime()
    if in_worker:
        worker._thread_id = threading.get_ident()
    browser = FakeBrowser()
    context = browser.contexts[0]

    class Chromium:
        def connect_over_cdp(self, *_args, **_kwargs):
            return browser

    class Driver:
        chromium = Chromium()

    worker.connect_browser(Driver(), "http://localhost:9222")
    if in_worker:
        worker.connect_browser(Driver(), "http://localhost:9222")
    assert len(context.handlers["dialog"]) == 1
    # Bất kỳ dialog/tab nào đều được giữ, không gọi accept/dismiss/lấy focus.
    context.emit("dialog", object())


class FakeBrowser:
    def __init__(self):
        self.contexts = [FakeContext()]
        self.cdp_sessions = []

    def is_connected(self):
        return True

    def new_browser_cdp_session(self):
        session = FakeCdpSession()
        self.cdp_sessions.append(session)
        return session


class FakeCdpSession:
    def __init__(self):
        self.calls = []
        self.detach_calls = 0

    def send(self, method, params=None):
        self.calls.append((method, params))

    def detach(self):
        self.detach_calls += 1


class FakePage:
    def __init__(self, *, explode=False):
        self.explode = explode
        self.gc_calls = 0

    def request_gc(self):
        self.gc_calls += 1
        if self.explode:
            raise RuntimeError("page closed")


def test_runtime_requests_chrome_gc_before_releasing_cdp():
    worker = runtime.AutomationRuntime()
    good = FakePage()
    closed = FakePage(explode=True)
    browser = FakeBrowser()
    browser.contexts[0].pages = [good, closed]
    worker._browser = browser

    worker._release_connections()

    assert good.gc_calls == 1
    assert closed.gc_calls == 1
    assert worker._browser is None


class FakeChromium:
    def __init__(self):
        self.calls = []

    def connect_over_cdp(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeBrowser()


def test_runtime_reuses_one_playwright_within_a_flow(monkeypatch):
    factory = FakeFactory()
    worker = runtime.AutomationRuntime()
    monkeypatch.setattr(runtime, "_sync_playwright", lambda: factory)
    try:
        def flow():
            return worker.playwright_start(), worker.playwright_start()

        first, second = worker.execute(flow)
        # Trong cùng một flow, các lease dùng chung một driver.
        assert first._playwright is second._playwright
        assert len(factory.instances) == 1
        # Nhả ngay khi flow xong: driver của flow bị stop.
        assert factory.instances[0].stop_calls == 1
    finally:
        worker.shutdown()


def test_runtime_recycles_playwright_within_a_flow(monkeypatch):
    factory = FakeFactory()
    worker = runtime.AutomationRuntime()
    monkeypatch.setattr(runtime, "_sync_playwright", lambda: factory)
    try:
        def flow():
            first = worker.playwright_start()
            second = worker.recycle_playwright(first)
            return first, second

        first, second = worker.execute(flow)
        # recycle giữa flow: stop driver cũ + start driver mới, không song song.
        assert len(factory.instances) == 2
        assert first._playwright is factory.instances[0]
        assert second._playwright is factory.instances[1]
        assert factory.instances[0].stop_calls == 1
        # Driver mới bị nhả khi flow kết thúc.
        assert factory.instances[1].stop_calls == 1
    finally:
        worker.shutdown()


def test_persistent_factory_keeps_sync_playwright_call_shape():
    assert runtime.sync_playwright() is runtime.sync_playwright


def test_runtime_stop_raises_only_at_checkpoint():
    worker = runtime.AutomationRuntime()
    entered = threading.Event()
    outcome = []

    def action():
        entered.set()
        while True:
            worker.checkpoint()
            time.sleep(0.01)

    def caller():
        try:
            worker.execute(action)
        except runtime.AutomationCancelled:
            outcome.append("cancelled")

    thread = threading.Thread(target=caller)
    thread.start()
    assert entered.wait(timeout=1)
    assert worker.request_cancel() is True
    thread.join(timeout=1)
    worker.shutdown()

    assert outcome == ["cancelled"]
    assert not thread.is_alive()


def test_runtime_reuses_one_cdp_browser_within_a_flow():
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()
    try:
        def flow():
            return (
                worker.connect_browser(playwright, "http://127.0.0.1:9222"),
                worker.connect_browser(playwright, "http://127.0.0.1:9222"),
            )

        first, second = worker.execute(flow)
    finally:
        worker.shutdown()

    # Trong cùng một flow chỉ connect_over_cdp một lần rồi dùng lại.
    assert first is second
    assert chromium.calls == [
        (
            "http://127.0.0.1:9222",
            {
                "timeout": runtime.CDP_CONNECT_TIMEOUT_MS,
                "no_defaults": True,
            },
        )
    ]
    # Không mở browser CDP session nào: mọi Browser.setDownloadBehavior đều
    # thay vĩnh viễn delegate download của profile.
    assert first.cdp_sessions == []


@pytest.mark.parametrize("retry_succeeds", [True, False])
def test_runtime_retries_cdp_timeout_once(monkeypatch, retry_succeeds):
    worker = runtime.AutomationRuntime()
    factory = FakeFactory()
    monkeypatch.setattr(runtime, "_sync_playwright", lambda: factory)
    url = "http://127.0.0.1:9222"
    browser = FakeBrowser()
    attempts = []

    def connect(endpoint, *, timeout, no_defaults):
        attempts.append((endpoint, timeout, no_defaults))
        if len(attempts) == 1 or not retry_succeeds:
            raise PlaywrightTimeoutError("BrowserType.connect_over_cdp: Timeout exceeded")
        return browser

    def flow():
        playwright = worker.playwright_start()
        factory.instances[0].chromium = SimpleNamespace(connect_over_cdp=connect)
        connected = worker.connect_browser(playwright, url)
        assert worker.connect_browser(playwright, url) is connected
        return connected

    try:
        if retry_succeeds:
            assert worker.execute(flow) is browser
        else:
            with pytest.raises(runtime.CDPConnectTimeout):
                worker.execute(flow)
        assert attempts == [(url, 10_000, True), (url, 20_000, True)]
        assert len(factory.instances) == 1
        assert factory.instances[0].stop_calls == 1
    finally:
        worker.shutdown()


def _always_times_out(attempts):
    def connect(_endpoint, *, timeout, no_defaults):
        attempts.append(timeout)
        raise PlaywrightTimeoutError("BrowserType.connect_over_cdp: Timeout exceeded")

    return SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=connect))


def test_a_second_step_does_not_wait_for_a_stuck_browser_again():
    worker = runtime.AutomationRuntime()
    attempts = []
    client = _always_times_out(attempts)

    def flow():
        for _ in range(3):
            with pytest.raises(runtime.CDPConnectTimeout):
                worker.connect_browser(client, "http://127.0.0.1:9222")
        assert worker.never_connected is not None

    try:
        worker.execute(flow)
        assert attempts == [10_000, 20_000]
        # Lượt chạy sau là một lượt mới: phải thử lại thật.
        worker.execute(flow)
        assert attempts == [10_000, 20_000] * 2
    finally:
        worker.shutdown()


def test_a_quick_connect_skips_the_long_retry():
    worker = runtime.AutomationRuntime()
    attempts = []

    def flow():
        worker.begin_attempt(quick_connect=True)
        with pytest.raises(runtime.CDPConnectTimeout):
            worker.connect_browser(_always_times_out(attempts), "http://127.0.0.1:9222")

    try:
        worker.execute(flow)
    finally:
        worker.shutdown()

    assert attempts == [10_000]


def test_cancellation_survives_workflow_except_exception_handlers():
    """Mọi workflow kết thúc bằng ``except Exception`` để đổi lỗi kỹ thuật thành
    mã nghiệp vụ. Stop không được bị các handler đó nuốt, nếu không người dùng
    thấy lỗi giả và telemetry gửi lỗi không tồn tại ra webhook production."""
    worker = runtime.AutomationRuntime()
    worker._cancel.set()
    finalised = []

    def workflow():
        try:
            worker.checkpoint()
            return {"code": "MODULE_OPENED"}
        except Exception as exc:  # noqa: BLE001 - đúng dạng handler trong automation
            return {"code": "MODULE_FAILED", "message": str(exc)}
        finally:
            finalised.append("playwright.stop")

    with pytest.raises(runtime.AutomationCancelled):
        workflow()
    # finally vẫn phải chạy để nhả Playwright/CDP lease.
    assert finalised == ["playwright.stop"]
    assert not issubclass(runtime.AutomationCancelled, Exception)


def test_execute_recovers_when_worker_stopped_before_task_ran():
    """shutdown() có thể tiêu thụ worker ngay giữa _ensure_thread() và put().
    Task đã xếp hàng vẫn phải chạy chứ không treo caller vĩnh viễn."""
    worker = runtime.AutomationRuntime()
    worker.execute(lambda: None)
    worker.shutdown()
    assert worker.execute(lambda: "ran-after-shutdown") == "ran-after-shutdown"
    worker.shutdown()


def test_critical_section_defers_stop_until_next_checkpoint():
    worker = runtime.AutomationRuntime()
    worker._cancel.set()
    with worker.defer_cancellation():
        worker.checkpoint()
    with pytest.raises(runtime.AutomationCancelled):
        worker.checkpoint()


def test_user_download_during_a_flow_stays_native_to_chrome(tmp_path, monkeypatch):
    """Runtime không save_as file user tải, để history giữ đường dẫn native."""
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: tmp_path)
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()
    download = FakeDownload()

    try:
        def flow():
            browser = worker.connect_browser(playwright, "http://127.0.0.1:9222")
            browser.contexts[0].emit("download", download)  # user tự bấm tải

        worker.execute(flow)
    finally:
        worker.shutdown()

    assert download.saved_to is None
    assert download.path_calls == 0
    assert chromium.calls[0][1]["no_defaults"] is True


def test_native_connect_does_not_override_chrome_download_behavior(tmp_path, monkeypatch):
    """no_defaults giữ nguyên Download Manager và target thật của Chrome."""
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: tmp_path)
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()
    download = FakeDownload()

    try:
        def flow():
            browser = worker.connect_browser(playwright, "http://127.0.0.1:9222")
            browser.contexts[0].emit("download", download)
            return browser

        connected = worker.execute(flow)
    finally:
        worker.shutdown()

    assert chromium.calls == [
        (
            "http://127.0.0.1:9222",
            {
                "timeout": runtime.CDP_CONNECT_TIMEOUT_MS,
                "no_defaults": True,
            },
        )
    ]
    assert connected.cdp_sessions == []
    assert download.saved_to is None


def test_runtime_keeps_native_downloads_after_browser_reconnect():
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()

    try:
        def flow():
            first = worker.connect_browser(playwright, "http://127.0.0.1:9222")
            worker.invalidate_browser(first)
            second = worker.connect_browser(playwright, "http://127.0.0.1:9222")
            return first, second

        first, second = worker.execute(flow)
    finally:
        worker.shutdown()

    assert first is not second
    assert len(chromium.calls) == 2
    for browser in (first, second):
        assert browser.cdp_sessions == []


def test_download_claimed_by_a_flow_is_not_duplicated_into_downloads(tmp_path, monkeypatch):
    """File flow tự tải đã được save_as về nơi người dùng chọn.

    Nếu vẫn cứu thêm một bản vào Downloads thì mỗi lần Xuất Invoice + PKL lại
    sinh ra một file thừa.
    """
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: tmp_path)
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()
    download = FakeDownload()

    try:
        def flow():
            browser = worker.connect_browser(playwright, "http://127.0.0.1:9222")
            browser.contexts[0].emit("download", download)
            worker.claim_download(download)

        worker.execute(flow)
    finally:
        worker.shutdown()

    assert download.saved_to is None
    assert list(tmp_path.iterdir()) == []


def test_native_download_tracking_resets_on_every_flow(tmp_path, monkeypatch):
    """Runtime dọn theo dõi download native sau mỗi flow.

    Runtime nhả driver sau từng flow rồi gắn lại listener cho connection mới;
    nếu trạng thái theo dõi không được dọn đúng, chỉ lượt tải đầu được cứu.
    """
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: tmp_path)
    worker = runtime.AutomationRuntime()
    chromium = FakeChromium()
    playwright = type("FakePlaywrightClient", (), {"chromium": chromium})()
    first, second = FakeDownload("mot.xlsx"), FakeDownload("hai.xlsx")

    try:
        for download in (first, second):
            def flow(item=download):
                browser = worker.connect_browser(playwright, "http://127.0.0.1:9222")
                browser.contexts[0].emit("download", item)

            worker.execute(flow)
    finally:
        worker.shutdown()

    assert first.path_calls == 0
    assert second.path_calls == 0
    assert first.saved_to is None
    assert second.saved_to is None


def test_save_native_download_copies_new_chrome_file_to_flow_target(
    tmp_path,
    monkeypatch,
):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    old = downloads / "bao-cao.xlsx"
    old.write_text("old", encoding="utf-8")
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: downloads)
    before = runtime.snapshot_downloads()
    fresh = downloads / "bao-cao (1).xlsx"
    fresh.write_text("new", encoding="utf-8")
    target = tmp_path / "work" / "report.xlsx"
    download = FakeDownload("bao-cao.xlsx")

    saved = runtime.save_native_download(download, target, before)

    assert saved == target
    assert target.read_text(encoding="utf-8") == "new"
    assert fresh.read_text(encoding="utf-8") == "new"
    assert download.path_calls == 0


def test_download_dir_prefers_windows_known_folder_over_stale_profile(
    tmp_path,
    monkeypatch,
):
    local_app_data = tmp_path / "LocalAppData"
    preferences = (
        local_app_data
        / "WFX-Automation"
        / "ChromeProfile"
        / "Default"
        / "Preferences"
    )
    stale = tmp_path / "Old Downloads"
    known_folder = tmp_path / "OneDrive" / "Tai xuong"
    preferences.parent.mkdir(parents=True)
    preferences.write_text(
        json.dumps({"download": {"default_directory": str(stale)}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setattr(
        runtime,
        "_windows_downloads_dir",
        lambda: known_folder,
    )

    assert runtime._user_downloads_dir() == known_folder


def test_wait_for_native_download_returns_completed_absolute_path(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(runtime, "_user_downloads_dir", lambda: tmp_path)
    before = runtime.snapshot_downloads()
    target = tmp_path / "report.xlsx"
    target.write_bytes(b"xlsx")

    found = runtime.wait_for_native_download(
        before,
        suggested_name="report.xlsx",
        timeout=1,
    )

    assert found == target


def test_a_driver_that_exits_before_its_first_message_is_started_again(monkeypatch):
    factory = FakeFactory()
    starts: list[int] = []

    class Dying:
        def start(self):
            raise AttributeError(
                "'PlaywrightContextManager' object has no attribute '_playwright'"
            )

    def make():
        starts.append(1)
        return Dying() if len(starts) == 1 else factory

    monkeypatch.setattr(runtime, "_sync_playwright", make)

    assert runtime._start_playwright() is factory.instances[0]
    assert len(starts) == 2
