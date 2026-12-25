"""Phát hiện, mở và kết nối trình duyệt dùng chung cho làm việc và automation."""

from __future__ import annotations

from urllib.parse import urlsplit

from wfx_panel.atomic_io import write_json_atomic
from wfx_panel.automation._common import (
    CDP_HOST,
    CDP_PORT,
    CDP_URL,
    DEFAULT_TIMEOUT_MS,
    URL,
    Any,
    Browser,
    Callable,
    Page,
    Path,
    Playwright,
    PlaywrightError,
    URLError,
    _result,
    _sleep,
    _write_log,
    dataclass,
    json,
    os,
    shutil,
    subprocess,
    sync_playwright,
    time,
    urlopen,
)
from wfx_panel.automation.focus import activate_page, open_work_page
from wfx_panel.automation.runtime import (
    _user_downloads_dir,
    connect_browser,
    invalidate_browser,
    note_login_expired,
)


@dataclass(frozen=True)
class BrowserExecutable:
    name: str
    path: Path


# Quét tới 30 đường dẫn ứng viên tốn ~6 ms mỗi lần gọi. Trình duyệt không tự di
# chuyển giữa các lần gọi trong cùng phiên, mà detect_browser() bị gọi lặp:
# start_chrome() gọi một lần rồi _start_persistent_chrome() gọi lại ngay, cộng
# mỗi browser_status(). Cache kết quả và chỉ quét lại khi file đã biến mất
# (uninstall/đổi channel) hoặc khi một input của quá trình dò thay đổi.
_BROWSER_ENV_KEYS = (
    "WFX_CHROME_PATH",
    "PROGRAMFILES",
    "PROGRAMFILES(X86)",
    "LOCALAPPDATA",
)
_DETECTED_BROWSER: BrowserExecutable | None = None
_DETECTED_FOR_ENV: tuple[str, ...] | None = None
CHROME_READY_GRACE_SECONDS = 2.5
CHROME_START_TIMEOUT_SECONDS = 25


def _browser_env_signature() -> tuple[str, ...]:
    """Khóa cache phải phủ MỌI input mà detect_browser đọc, không chỉ
    WFX_CHROME_PATH: nếu chỉ khóa theo một biến, lần dò sau vẫn nhận kết quả cũ
    khi PROGRAMFILES/LOCALAPPDATA đổi (đúng tình huống test monkeypatch)."""
    return tuple(os.getenv(key) or "" for key in _BROWSER_ENV_KEYS)


def detect_browser() -> BrowserExecutable | None:
    """Tìm Chromium browser có hỗ trợ CDP trên Windows 10/11.

    Ưu tiên đường dẫn do người dùng cấu hình, sau đó Chrome Stable và các
    channel Chrome/Edge/Brave/Chromium thường gặp.
    """
    global _DETECTED_BROWSER, _DETECTED_FOR_ENV
    signature = _browser_env_signature()
    cached = _DETECTED_BROWSER
    if (
        cached is not None
        and signature == _DETECTED_FOR_ENV
        and cached.path.is_file()
    ):
        return cached
    _DETECTED_BROWSER = None
    _DETECTED_FOR_ENV = signature
    configured_path = os.getenv("WFX_CHROME_PATH")
    roots = [
        Path(value)
        for value in (
            os.getenv("PROGRAMFILES"),
            os.getenv("PROGRAMFILES(X86)"),
            os.getenv("LOCALAPPDATA"),
        )
        if value
    ]
    candidates: list[tuple[str, str | Path | None]] = [
        ("Trình duyệt đã cấu hình", configured_path),
        ("Google Chrome", shutil.which("chrome") or shutil.which("chrome.exe")),
    ]
    relative_paths = [
        ("Google Chrome", "Google/Chrome/Application/chrome.exe"),
        ("Google Chrome Beta", "Google/Chrome Beta/Application/chrome.exe"),
        ("Google Chrome Dev", "Google/Chrome Dev/Application/chrome.exe"),
        ("Google Chrome Canary", "Google/Chrome SxS/Application/chrome.exe"),
        ("Microsoft Edge", "Microsoft/Edge/Application/msedge.exe"),
        ("Microsoft Edge Beta", "Microsoft/Edge Beta/Application/msedge.exe"),
        ("Microsoft Edge Dev", "Microsoft/Edge Dev/Application/msedge.exe"),
        ("Microsoft Edge Canary", "Microsoft/Edge SxS/Application/msedge.exe"),
        ("Brave", "BraveSoftware/Brave-Browser/Application/brave.exe"),
        ("Chromium", "Chromium/Application/chrome.exe"),
    ]
    candidates.extend(
        (name, root / relative)
        for name, relative in relative_paths
        for root in roots
    )
    seen: set[str] = set()
    for name, candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        key = str(path).casefold()
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            _DETECTED_BROWSER = BrowserExecutable(name=name, path=path)
            return _DETECTED_BROWSER
    return None


def _find_chrome() -> Path:
    """Alias tương thích ngược cho caller/test cũ."""
    browser = detect_browser()
    if browser is not None:
        return browser.path
    raise FileNotFoundError(
        "Không tìm thấy Chrome, Edge, Brave hoặc Chromium. "
        "Hãy cài một trình duyệt Chromium hoặc đặt WFX_CHROME_PATH tới file .exe."
    )


def _chrome_is_ready() -> bool:
    try:
        with urlopen(f"{CDP_URL}/json/version", timeout=1) as response:
            info = json.load(response)
        return bool(info.get("webSocketDebuggerUrl"))
    except (OSError, URLError, ValueError):
        return False


def _wait_for_chrome_ready(timeout_s: float) -> bool:
    """Tolerate a temporarily busy CDP endpoint before launching Chrome."""
    deadline = time.monotonic() + max(0, timeout_s)
    while True:
        if _chrome_is_ready():
            return True
        if time.monotonic() >= deadline:
            return False
        _sleep(0.25)


def _configure_working_profile(profile_dir: Path) -> None:
    """Chuẩn bị profile làm việc trước khi Chrome mở, giữ các tính năng native."""
    preferences_path = profile_dir / "Default" / "Preferences"
    preferences_path.parent.mkdir(parents=True, exist_ok=True)
    preferences: dict[str, Any] = {}
    if preferences_path.is_file():
        try:
            loaded = json.loads(preferences_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                preferences = loaded
        except (OSError, json.JSONDecodeError):
            preferences = {}

    profile = preferences.setdefault("profile", {})
    if not isinstance(profile, dict):
        profile = {}
        preferences["profile"] = profile
    # Bản cũ ép tắt Password Manager. Gỡ đúng một lần để trả lại mặc định;
    # những lần mở sau phải tôn trọng lựa chọn người dùng trong Chrome.
    migration_path = profile_dir / "wfx-working-browser.json"
    if not migration_path.exists():
        profile.pop("password_manager_enabled", None)
        preferences.pop("credentials_enable_service", None)
        preferences.pop("password_manager_leak_detection", None)

    # WFX mở Article/report bằng window.open sau các request bất đồng bộ và
    # có thể tải nhiều file trong một thao tác. Chỉ cấp quyền cho origin WFX,
    # giữ nguyên cơ chế hỏi/chặn thông thường trên các website khác.
    origin = urlsplit(URL)
    port = origin.port or (443 if origin.scheme == "https" else 80)
    pattern = f"{origin.scheme}://{origin.hostname}:{port},*"
    content_settings = profile.setdefault("content_settings", {})
    if not isinstance(content_settings, dict):
        content_settings = {}
        profile["content_settings"] = content_settings
    exceptions = content_settings.setdefault("exceptions", {})
    if not isinstance(exceptions, dict):
        exceptions = {}
        content_settings["exceptions"] = exceptions
    for name in ("popups", "automatic_downloads"):
        rules = exceptions.setdefault(name, {})
        if not isinstance(rules, dict):
            rules = {}
            exceptions[name] = rules
        rules[pattern] = {"setting": 1}
    downloads_dir = _user_downloads_dir()
    try:
        downloads_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    download = preferences.setdefault("download", {})
    if not isinstance(download, dict):
        download = {}
        preferences["download"] = download
    download["default_directory"] = str(downloads_dir)
    download["directory_upgrade"] = True
    download["prompt_for_download"] = False

    write_json_atomic(preferences_path, preferences, separators=(",", ":"))
    if not migration_path.exists():
        write_json_atomic(migration_path, {"version": 1})


# Giữ hợp đồng import của login.py và các caller cũ.
_disable_password_manager = _configure_working_profile


def _start_persistent_chrome(
    log: Callable[[str], None],
    *,
    grace_checked: bool = False,
) -> None:
    """Mở Chrome độc lập để Chrome không đóng khi app hoặc Playwright kết thúc."""
    if (
        _chrome_is_ready()
        if grace_checked
        else _wait_for_chrome_ready(CHROME_READY_GRACE_SECONDS)
    ):
        return

    browser = detect_browser()
    if browser is None:
        raise FileNotFoundError(
            "Không tìm thấy trình duyệt Chromium tương thích. "
            "Cài Chrome/Edge/Brave/Chromium hoặc đặt WFX_CHROME_PATH."
        )
    chrome_path = browser.path
    local_app_data = Path(os.getenv("LOCALAPPDATA", str(Path.home())))
    profile_dir = local_app_data / "WFX-Automation" / "ChromeProfile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    _configure_working_profile(profile_dir)

    creation_flags = 0
    if os.name == "nt":
        # Chrome là ứng dụng GUI và vẫn sống độc lập sau khi panel thoát trên
        # Windows. Không dùng DETACHED_PROCESS: chạy như một ứng dụng desktop
        # bình thường để thao tác Recent Downloads có thể gọi Windows Shell.
        creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP

    subprocess.Popen(
        [
            str(chrome_path),
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            # Chromium 150+ chuyển ShellExecute qua Explorer. Trên một số phiên
            # Windows (đặc biệt app/RemoteApp) đường này im lặng không mở được
            # cả file lẫn "Hiện trong thư mục", dù file và History đều đúng.
            # Dùng lại đường ShellExecute trực tiếp chỉ ảnh hưởng thao tác mở
            # download; không đổi sandbox, profile hay lifecycle automation.
            "--disable-features=LaunchShellExecuteViaExplorer",
            URL,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
    )
    _write_log(
        log,
        f"Đang mở {browser.name} với hồ sơ làm việc riêng.",
    )

    if _wait_for_chrome_ready(CHROME_START_TIMEOUT_SECONDS):
        return
    raise TimeoutError(
        "Chrome không mở cổng điều khiển "
        f"{CDP_URL} sau {CHROME_START_TIMEOUT_SECONDS} giây."
    )


def start_chrome(log: Callable[[str], None] = print) -> dict[str, Any]:
    """Mở/focus Chrome automation mà không tự đăng nhập hay đổi trang WFX."""
    try:
        was_ready = _wait_for_chrome_ready(CHROME_READY_GRACE_SECONDS)
        browser = detect_browser()
        if not was_ready and browser is None:
            return _result(
                False,
                "BROWSER_NOT_FOUND",
                "Không tìm thấy Chrome, Edge, Brave hoặc Chromium. "
                "Cài một trình duyệt tương thích hoặc cấu hình WFX_CHROME_PATH.",
                chrome_alive=False,
                browser_available=False,
            )
        _start_persistent_chrome(log, grace_checked=True)
        return _result(
            True,
            "CHROME_ALREADY_OPEN" if was_ready else "CHROME_OPENED",
            (
                "Trình duyệt làm việc đã sẵn sàng."
                if was_ready
                else f"{browser.name} đã sẵn sàng để làm việc."
            ),
            chrome_alive=True,
            browser_available=True,
            browser_name=browser.name if browser else "Chromium",
        )
    except Exception as exc:
        message = f"Không mở được Chrome: {type(exc).__name__}: {exc}"
        _write_log(log, message)
        return _result(
            False,
            "CHROME_OPEN_FAILED",
            message,
            chrome_alive=False,
        )


def close_chrome(log: Callable[[str], None] = print) -> dict[str, Any]:
    """Đóng graceful đúng browser automation qua CDP, không kill theo tên."""
    if not _chrome_is_ready():
        return _result(
            True,
            "CHROME_ALREADY_CLOSED",
            "Trình duyệt làm việc đã đóng.",
            chrome_alive=False,
        )

    playwright: Playwright | None = None
    connected_browser: Browser | None = None
    try:
        playwright = sync_playwright().start()
        connected_browser, _page = _connect_to_chrome(
            playwright,
            bring_to_front=False,
        )
        session = connected_browser.new_browser_cdp_session()
        session.send("Browser.close")
        invalidate_browser(connected_browser)

        deadline = time.monotonic() + 8.0
        while time.monotonic() < deadline:
            if not _chrome_is_ready():
                _write_log(log, "Đã đóng trình duyệt làm việc để giải phóng RAM.")
                return _result(
                    True,
                    "CHROME_CLOSED",
                    "Đã đóng trình duyệt làm việc.",
                    chrome_alive=False,
                )
            time.sleep(0.1)
        return _result(
            False,
            "CHROME_CLOSE_TIMEOUT",
            "Trình duyệt làm việc chưa đóng sau 8 giây.",
            chrome_alive=True,
        )
    except Exception as exc:
        # CDP thường ngắt ngay khi nhận Browser.close; nếu endpoint đã biến mất
        # thì mục tiêu đã đạt, không biến việc disconnect thành lỗi giả.
        if not _chrome_is_ready():
            if connected_browser is not None:
                invalidate_browser(connected_browser)
            return _result(
                True,
                "CHROME_CLOSED",
                "Đã đóng trình duyệt làm việc.",
                chrome_alive=False,
            )
        return _result(
            False,
            "CHROME_CLOSE_FAILED",
            f"{type(exc).__name__}: {exc}",
            chrome_alive=True,
        )
    finally:
        if playwright is not None:
            try:
                playwright.stop()
            except Exception:
                pass


def browser_status() -> dict[str, Any]:
    browser = detect_browser()
    return {
        "chrome_alive": _chrome_is_ready(),
        "browser_available": browser is not None,
        "browser_name": browser.name if browser else None,
    }


def _connect_to_chrome(
    playwright: Playwright,
    *,
    bring_to_front: bool = True,
) -> tuple[Browser, Page]:
    browser = connect_browser(playwright, CDP_URL)
    try:
        contexts = browser.contexts
    except PlaywrightError:
        invalidate_browser(browser)
        browser = connect_browser(playwright, CDP_URL)
        contexts = browser.contexts
    if not contexts:
        raise RuntimeError("Đã kết nối Chrome nhưng không tìm thấy browser context.")

    context = contexts[0]
    context.set_default_timeout(DEFAULT_TIMEOUT_MS)
    # Luôn ưu tiên tab WFX chính, tránh bám nhầm popup Article Detail.
    page = next(
        (p for p in context.pages if "/wfx/default.aspx" in p.url.lower()),
        None,
    )
    if page is None:
        page = next(
            (p for p in context.pages if "worldfashionexchange.com" in p.url),
            None,
        )
    if page is None:
        page = next((p for p in context.pages if p.url in ("", "about:blank")), None)
    if page is None:
        page = open_work_page(context)
    if bring_to_front:
        activate_page(page)
    return browser, page


_LOGIN_EXPIRED_ALERT = "login expired"


def _is_login_expired_alert(dialog: Any) -> bool:
    return (
        getattr(dialog, "type", "") == "alert"
        and _LOGIN_EXPIRED_ALERT in str(dialog.message or "").casefold()
    )


def _close_alert(dialog: Any) -> None:
    """Bấm OK của đúng alert này; handler khác có thể đã bấm trước."""
    try:
        dialog.accept()
    except PlaywrightError:
        pass


def _attach_dialog_handler(page: Page, log: Callable[[str], None]) -> None:
    """Giữ alert WFX hiện trên Chrome để người dùng đọc và xác nhận.

    Playwright tự dismiss dialog khi không có listener. Listener cũ lại accept
    ngay lập tức, vì vậy system alert chỉ chớp hoặc hoàn toàn không nhìn thấy.
    Chỉ gắn một listener tại một thời điểm; không gọi accept/dismiss để Chrome
    giữ dialog native cho đến khi người dùng trực tiếp xử lý.

    Ngoại lệ duy nhất là alert ``Login expired please login again``: nó chỉ có
    nút OK, không hỏi gì, và để nó mở thì mọi lượt kết nối CDP sau đều treo tới
    khi có người bấm. Đóng đúng alert đó và báo runtime là phiên đã hết hạn.
    """
    def attach_to(target: Page) -> None:
        previous = getattr(target, "_wfx_dialog_handler", None)
        if previous is not None:
            try:
                target.remove_listener("dialog", previous)
            except Exception:
                pass

        def show_dialog(dialog: Any) -> None:
            if _is_login_expired_alert(dialog):
                note_login_expired()
                _write_log(
                    log,
                    "[WFX ALERT] WFX báo phiên đã hết hạn; đã đóng thông báo.",
                )
                _close_alert(dialog)
                return
            text = (dialog.message or "").strip().replace("\n", " ")
            _write_log(
                log,
                "[WFX ALERT] Chrome đang chờ bạn xác nhận"
                f"{f': {text[:100]}' if text else '.'}",
            )
            # Ngoại lệ duy nhất của luật chạy nền: WFX đứng yên tới khi chính
            # người dùng bấm, nên phải cho họ thấy tab đang hỏi.
            try:
                dialog.page.bring_to_front()
            except Exception:
                pass

        target.on("dialog", show_dialog)
        try:
            target._wfx_dialog_handler = show_dialog
        except Exception:
            pass

    context = getattr(page, "context", None)
    pages = list(getattr(context, "pages", ()) or ()) if context else []
    for target in pages or [page]:
        attach_to(target)

    # Article Detail và các popup mở sau đó cũng phải giữ được alert.
    if context is not None:
        previous_page_handler = getattr(context, "_wfx_page_dialog_handler", None)
        if previous_page_handler is not None:
            try:
                context.remove_listener("page", previous_page_handler)
            except Exception:
                pass
        context.on("page", attach_to)
        try:
            context._wfx_page_dialog_handler = attach_to
        except Exception:
            pass


def automation_browser_pid() -> int | None:
    """PID đang listen CDP, dùng để panel bám đúng browser automation."""
    if os.name != "nt" or CDP_HOST not in {"127.0.0.1", "localhost", "::1"}:
        return None
    try:
        completed = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for line in completed.stdout.splitlines():
            columns = line.split()
            if len(columns) < 5 or columns[-2].upper() != "LISTENING":
                continue
            local_address = columns[1].strip("[]")
            if local_address.rsplit(":", 1)[-1] == str(CDP_PORT):
                pid = int(columns[-1])
                return pid if pid > 0 else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None
