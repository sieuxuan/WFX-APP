"""Đăng nhập, phiên, division và điều phối run() cho automation WFX.

Tách nguyên văn từ login.py — không đổi logic.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from wfx_panel.automation._common import (
    CATALOG_XPATH,
    COMPANY_ID,
    DIVISIONS,
    URL,
    Any,
    Callable,
    Page,
    Path,
    Playwright,
    PlaywrightError,
    PlaywrightTimeoutError,
    _click,
    _result,
    _wait,
    _write_log,
    os,
    sync_playwright,
    time,
)
from wfx_panel.automation.browser import (
    _attach_dialog_handler,
    _chrome_is_ready,
    _close_alert,
    _connect_to_chrome,
    _start_persistent_chrome,
)
from wfx_panel.automation.runtime import CDPConnectTimeout

ACCOUNT_SWITCH_WAIT_SECONDS = 12
DIVISION_CONFIRM_TIMEOUT_SECONDS = 8
DIVISION_RETRY_AFTER_SECONDS = 2.5
DIVISION_ROUTE_SETTLE_SECONDS = 0.75
DIVISION_MENU_WAIT_SECONDS = 2
DIVISION_CLICK_TIMEOUT_MS = 2_000
LOGIN_PAGE_TIMEOUT_MS = 45_000
AUTH_SURFACE_WAIT_SECONDS = 15
CHROME_CLOSED_MESSAGE = "Trình duyệt làm việc đã đóng."
_BROWSER_CLOSED_MARKERS = (
    "target page, context or browser has been closed",
    "browser has been closed",
    "target closed",
    "connection closed",
    # Cổng CDP từ chối kết nối: không còn Chrome nào lắng nghe (vừa bị tắt,
    # thường do Windows đang shutdown). Chưa hề chạm tới mật khẩu WFX.
    "connect_over_cdp: connect econnrefused",
)


def _is_browser_closed_error(exc: BaseException, page: Page | None = None) -> bool:
    """Lỗi do người dùng đóng trình duyệt/tab, không phải do WFX hay mật khẩu.

    Phân biệt rõ để không trả ``LOGIN_FAILED`` (khóa credential đang lưu) hoặc
    ``SESSION_CHECK_FAILED`` khi thực chất chỉ là Chrome đã đóng.
    """
    message = str(exc).casefold()
    if any(marker in message for marker in _BROWSER_CLOSED_MARKERS):
        return True
    if page is not None:
        try:
            if page.is_closed():
                return True
        except Exception:
            return False
    return False


NETWORK_UNAVAILABLE_MESSAGE = (
    "Không kết nối được tới WFX: máy đang mất mạng hoặc mạng chập chờn. "
    "Kiểm tra kết nối rồi thử lại; mật khẩu đã lưu vẫn được giữ."
)


def _is_network_error(exc: BaseException) -> bool:
    """Lỗi mạng của Chromium (``net::ERR_*``), không phải WFX từ chối mật khẩu.

    Trả ``LOGIN_FAILED`` cho lỗi này làm app khóa bộ credential đang lưu, nên
    chỉ một lần mất mạng là app ngừng tự đăng nhập dù mật khẩu vẫn đúng.
    """
    return "net::err_" in str(exc).casefold()


class LoginRejected(Exception):
    """WFX trả lời lượt đăng nhập bằng một trạng thái không phải phiên mới.

    ``reason`` là định danh ngắn để ghi log; không bao giờ chứa User ID.
    """

    def __init__(self, code: str, reason: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.reason = reason
        self.message = message


# Trang đăng nhập WFX báo kết quả bằng cách chuyển về ``wfx_home.aspx?<mã>``
# rồi bật alert (đọc từ script của chính trang). Trước đây app không đọc mã
# này mà chờ menu Catalog đủ 45 giây rồi báo "WFX phản hồi chậm": sai mật khẩu
# không bị khóa lại nên app cứ tự đăng nhập tiếp, mỗi lượt thêm một lần sai,
# cho tới khi WFX khóa tài khoản.
_LOGIN_REDIRECT_REJECTIONS: dict[str, tuple[str, str, str]] = {
    "error": (
        "LOGIN_FAILED",
        "invalid_user",
        "WFX báo sai User ID hoặc mật khẩu (Invalid User). Kiểm tra lại rồi "
        "lưu mật khẩu đúng trong Cài đặt.",
    ),
    "unsuccessfullattempts": (
        "LOGIN_ACTION_REQUIRED",
        "account_locked",
        "WFX đã tạm khóa tài khoản 15 phút vì nhập sai mật khẩu nhiều lần. "
        "Chờ hết thời gian khóa, kiểm tra lại mật khẩu rồi bấm Đăng nhập.",
    ),
    "passwordexpired": (
        "LOGIN_ACTION_REQUIRED",
        "password_expired",
        "Mật khẩu WFX đã hết hạn. Liên hệ quản trị viên WFX để đặt lại, rồi "
        "lưu mật khẩu mới trong Cài đặt.",
    ),
    "error=invalidip": (
        "LOGIN_ACTION_REQUIRED",
        "ip_restricted",
        "WFX chặn đăng nhập từ mạng hiện tại (giới hạn IP). Liên hệ quản trị "
        "viên WFX.",
    ),
    "multiplelogin": (
        "SESSION_USER_MISMATCH",
        "multiple_login",
        "Trình duyệt làm việc đang đăng nhập WFX bằng tài khoản khác. Hãy "
        "đăng xuất WFX trong trình duyệt rồi thử lại.",
    ),
}
_FAILED_COUNT_RE = re.compile(r"^failedcount\^(\d+)and[^^]*\^(\d+)$")

# Các bước xác thực thêm WFX dựng ngay trên wfx_home.aspx (không đổi URL,
# không alert). App không được tự làm thay người dùng.
_LOGIN_CHALLENGES: tuple[tuple[str, str, str], ...] = (
    (
        "#txtMFA",
        "mfa_required",
        "WFX đang yêu cầu mã OTP. Nhập mã OTP trên trình duyệt làm việc, "
        "xong rồi bấm Đăng nhập trong ứng dụng.",
    ),
    (
        "#txtCaptcha",
        "captcha_required",
        "WFX đang yêu cầu nhập mã captcha. Hoàn tất đăng nhập trên trình "
        "duyệt làm việc, xong rồi bấm Đăng nhập trong ứng dụng.",
    ),
    (
        "#txtCnfrmPassword",
        "password_change_required",
        "WFX yêu cầu đổi mật khẩu. Đổi mật khẩu trên trình duyệt làm việc, "
        "rồi lưu mật khẩu mới trong Cài đặt.",
    ),
)
_LOGIN_PROBE_MS = 150
# WFX còn báo sai mật khẩu bằng alert ngay trên trang, KHÔNG đổi URL: log thật
# (1.3.2) có "Invalid user credentials." sau 1,5 giây rồi app chờ tiếp tới 160
# giây và trả LOGIN_TIMEOUT, nên mật khẩu sai vẫn được tự thử lại.
_LOGIN_ALERT_REJECTED = "invalid user"
# Sau khi đóng alert, chờ ngắn xem WFX có chuyển sang ``?FailedCount^n`` không:
# câu đó cho biết còn mấy lần thử.
_LOGIN_ALERT_REDIRECT_SECONDS = 1.5


def _login_redirect_rejection(url: str | None) -> LoginRejected | None:
    """Đọc mã lỗi WFX đặt trên ``wfx_home.aspx?<mã>&UserID=…``.

    Chỉ đọc phần trước dấu ``&`` đầu tiên giống script của WFX; phần sau mang
    User ID nên không bao giờ được đưa vào message hay log.
    """
    try:
        parsed = urlparse(str(url or ""))
    except ValueError:
        return None
    if not parsed.path.casefold().endswith("/wfx_home.aspx"):
        return None
    head = parsed.query.split("&", 1)[0].strip().casefold()
    if not head:
        return None
    known = _LOGIN_REDIRECT_REJECTIONS.get(head)
    if known is not None:
        return LoginRejected(*known)
    counted = _FAILED_COUNT_RE.match(head)
    if counted:
        failed, allowed = counted.groups()
        return LoginRejected(
            "LOGIN_FAILED",
            "wrong_password",
            f"WFX báo sai mật khẩu: đã sai {failed} lần, sai tới {allowed} "
            "lần thì tài khoản bị khóa. Kiểm tra lại rồi lưu mật khẩu đúng "
            "trong Cài đặt.",
        )
    return None


def _shown_within(page: Page, selector: str, state: str = "visible") -> bool:
    """Probe có trần thời gian.

    ``count()`` không có timeout và treo khi WFX đang mở alert (JavaScript của
    trang bị chặn), còn ``wait_for`` luôn trả về sau ``_LOGIN_PROBE_MS``.
    """
    try:
        page.locator(selector).first.wait_for(state=state, timeout=_LOGIN_PROBE_MS)
        return True
    except PlaywrightTimeoutError:
        return False
    except PlaywrightError as error:
        if _is_browser_closed_error(error, page):
            raise
        return False


class _LoginAlerts:
    """Nghe alert WFX từ chối đăng nhập trong lúc ``login()`` đang chạy.

    Đóng đúng alert đó: nội dung đã được app báo lại, còn để nó mở thì lượt
    đăng nhập kế tiếp (với mật khẩu đúng) không kết nối được trình duyệt.
    Alert khác giữ nguyên cho người dùng đọc.
    """

    def __init__(self, page: Page) -> None:
        self._page = page
        self.rejected = False

    def _on_dialog(self, dialog: Any) -> None:
        text = str(dialog.message or "").casefold()
        if dialog.type == "alert" and _LOGIN_ALERT_REJECTED in text:
            self.rejected = True
            _close_alert(dialog)

    def __enter__(self) -> _LoginAlerts:
        self._page.on("dialog", self._on_dialog)
        return self

    def __exit__(self, *_exc: object) -> None:
        try:
            self._page.remove_listener("dialog", self._on_dialog)
        except PlaywrightError:
            pass


def _alert_rejection(page: Page) -> LoginRejected:
    """Lý do cụ thể nhất cho một alert sai mật khẩu vừa được đóng."""
    deadline = time.monotonic() + _LOGIN_ALERT_REDIRECT_SECONDS
    while time.monotonic() < deadline:
        rejection = _login_redirect_rejection(page.url)
        if rejection is not None:
            return rejection
        _wait(page, 100)
    return LoginRejected(*_LOGIN_REDIRECT_REJECTIONS["error"])


def _await_login_step(
    page: Page,
    selector: str,
    state: str,
    label: str,
    timeout_ms: int = LOGIN_PAGE_TIMEOUT_MS,
    alerts: _LoginAlerts | None = None,
) -> None:
    """Chờ bước đăng nhập kế tiếp, dừng ngay khi WFX đã trả lời khác đi."""
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        rejection = _login_redirect_rejection(page.url)
        if rejection is not None:
            raise rejection
        if alerts is not None and alerts.rejected:
            raise _alert_rejection(page)
        if _shown_within(page, selector, state):
            return
        for challenge, reason, message in _LOGIN_CHALLENGES:
            if _shown_within(page, challenge):
                raise LoginRejected("LOGIN_ACTION_REQUIRED", reason, message)
        if time.monotonic() >= deadline:
            raise PlaywrightTimeoutError(
                f"{label}: Timeout {timeout_ms}ms exceeded."
            )
        _wait(page, 250)


def login(
    page: Page,
    user_id: str,
    password: str,
    company_id: str = COMPANY_ID,
) -> None:
    page.goto(
        URL,
        wait_until="domcontentloaded",
        timeout=LOGIN_PAGE_TIMEOUT_MS,
    )
    with _LoginAlerts(page) as alerts:
        user_input = page.locator("#txtUserID")
        user_input.wait_for(state="visible", timeout=LOGIN_PAGE_TIMEOUT_MS)
        user_input.fill(user_id)
        page.locator("#txtCompany").fill(company_id)
        _click(page.locator("#btlLogin[value='Next']"))

        _await_login_step(
            page,
            "#txtPassword",
            "visible",
            "Chờ ô mật khẩu sau khi bấm Next",
            alerts=alerts,
        )
        page.locator("#txtPassword").fill(password)
        _click(page.locator("#btlLogin[value='Log In']"))

        # Catalog là menu phổ thông. Không dùng một menu Admin làm điều kiện
        # login: tài khoản thường có thể đăng nhập hợp lệ nhưng không có System
        # Coding.
        _await_login_step(
            page,
            f"xpath={CATALOG_XPATH}",
            "attached",
            "Chờ menu WFX sau khi bấm Log In",
            alerts=alerts,
        )


def _session_is_active(page: Page) -> bool:
    try:
        return page.locator('xpath=//*[@id="0003_6200"]/a').count() > 0
    except PlaywrightError:
        return False


def _wait_for_auth_surface(page: Page, timeout_s: float) -> str:
    """Wait through a cold Chrome restore for session menu or login form."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if _session_is_active(page):
            return "session"
        try:
            user_input = page.locator("#txtUserID")
            if user_input.count() and user_input.first.is_visible():
                return "login"
        except PlaywrightError:
            pass
        _wait(page, 250)
    return "unknown"


def _division_for_text(value: str | None) -> dict[str, str] | None:
    normalized = " ".join(str(value or "").split()).casefold()
    if not normalized:
        return None
    for division in DIVISIONS.values():
        if str(division["name"]).casefold() in normalized:
            return {
                "current_division": str(division["key"]),
                "division_label": str(division["label"]),
                "division_name": str(division["name"]),
            }
    return None


def _division_for_base_setting_url(value: str | None) -> dict[str, str] | None:
    """Nhận diện Division từ route Base Setting bằng query exact.

    WFX điều hướng riêng frame ``body`` khi đổi Division. Trong một số lần tải
    chậm, route đã đổi và server đã nhận lựa chọn nhưng ``#CompanyName`` trên
    frame cha chưa refresh, khiến flow cũ chờ đủ 25 giây rồi báo lỗi giả.
    """
    try:
        parsed = urlparse(str(value or ""))
        if not parsed.path.casefold().endswith("/wfx_basesetting.aspx"):
            return None
        query = {
            key.casefold(): values[-1]
            for key, values in parse_qs(parsed.query).items()
            if values
        }
        if query.get("changebasesetting") != "1":
            return None
        member = query.get("membercompanycode")
        folder = query.get("folderid")
        for division in DIVISIONS.values():
            if (
                member == str(division["member_company_code"])
                and folder == str(division["folder_id"])
            ):
                return {
                    "current_division": str(division["key"]),
                    "division_label": str(division["label"]),
                    "division_name": str(division["name"]),
                }
    except (TypeError, ValueError):
        return None
    return None


def _division_route_state_for_page(page: Page) -> dict[str, str] | None:
    """Đọc route Base Setting hiện tại từ frame ``body`` của WFX."""
    for frame in page.frames:
        try:
            if str(frame.name or "").casefold() != "body":
                continue
            matched = _division_for_base_setting_url(frame.url)
            if matched:
                return matched
        except PlaywrightError:
            continue
    return None


def _division_state_for_page(page: Page) -> dict[str, str | None]:
    """Đọc Division từ CompanyName ở bất kỳ frame nào của WFX."""
    for frame in page.frames:
        try:
            company = frame.locator("#CompanyName")
            if company.count() == 0:
                continue
            value = " ".join(
                (
                    company.first.get_attribute("title")
                    or company.first.inner_text(timeout=700)
                    or ""
                ).split()
            )
            matched = _division_for_text(value)
            if matched:
                return matched
        except PlaywrightError:
            continue
    return {
        "current_division": None,
        "division_label": None,
        "division_name": None,
    }


def get_division_state(
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Đọc Division hiện tại mà không điều hướng trang WFX."""
    if not _chrome_is_ready():
        return _result(
            False,
            "CHROME_CLOSED",
            "Trình duyệt làm việc chưa được mở.",
            **_division_state_for_page_placeholder(),
        )
    playwright: Playwright | None = None
    try:
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(
            playwright,
            bring_to_front=False,
        )
        if not _session_is_active(page):
            return _result(
                False,
                "NOT_LOGGED_IN",
                "Chưa có phiên WFX đăng nhập.",
                **_division_state_for_page_placeholder(),
            )
        state = _division_state_for_page(page)
        _write_log(
            log,
            f"[DIVISION] Hiện tại: {state.get('division_label') or 'không xác định'}.",
        )
        return _result(
            True,
            "DIVISION_DETECTED",
            "Đã nhận diện Division hiện tại.",
            **state,
        )
    except Exception as exc:
        return _result(
            False,
            "DIVISION_DETECT_FAILED",
            f"{type(exc).__name__}: {exc}",
            **_division_state_for_page_placeholder(),
        )
    finally:
        if playwright is not None:
            playwright.stop()


def _division_state_for_page_placeholder() -> dict[str, None]:
    return {
        "current_division": None,
        "division_label": None,
        "division_name": None,
    }


def switch_division(
    division_key: str,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Chuyển Base Setting bằng đúng bookmark Division của WFX."""
    key = str(division_key or "").strip().casefold()
    target = DIVISIONS.get(key)
    if target is None:
        return _result(
            False,
            "DIVISION_UNKNOWN",
            f"Division không hỗ trợ: {division_key}",
            **_division_state_for_page_placeholder(),
        )
    if not _chrome_is_ready():
        return _result(
            False,
            "CHROME_CLOSED",
            "Trình duyệt làm việc chưa được mở.",
            **_division_state_for_page_placeholder(),
        )

    playwright: Playwright | None = None
    page: Page | None = None
    try:
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(playwright)
        _attach_dialog_handler(page, log)
        if not _session_is_active(page):
            return _result(
                False,
                "NOT_LOGGED_IN",
                "Phiên chưa đăng nhập hoặc đã hết hạn.",
                **_division_state_for_page_placeholder(),
            )

        current = _division_state_for_page(page)
        if current.get("current_division") == key:
            return _result(
                True,
                "DIVISION_ALREADY_ACTIVE",
                f"Bạn đang ở Division {target['label']}.",
                **current,
            )

        selector = (
            'a.hasbookmark[href*="ChangeBaseSetting=1"]'
            f'[href*="MemberCompanyCode={target["member_company_code"]}"]'
            f'[href*="folderID={target["folder_id"]}"]'
        )
        # Menu Division do WFX cấp theo tài khoản đang đăng nhập. Chỉ kết
        # luận thiếu quyền khi đọc được menu, không suy từ frame đang reload.
        menu_deadline = time.monotonic() + DIVISION_MENU_WAIT_SECONDS
        while True:
            actionable = None
            menu_ready = False
            menu_error = False
            for frame in page.frames:
                try:
                    candidate = frame.locator(selector)
                    if candidate.count() > 0:
                        actionable = candidate.first
                        break
                    if frame.locator(
                        'a.hasbookmark[href*="ChangeBaseSetting=1"]'
                    ).count() > 0:
                        menu_ready = True
                except PlaywrightError:
                    menu_error = True
            if actionable is not None or time.monotonic() >= menu_deadline:
                break
            _wait(page, 250)
        if actionable is None:
            if not _chrome_is_ready() or page.is_closed():
                return _result(
                    False, "CHROME_CLOSED", "Trình duyệt làm việc đã đóng.",
                    **_division_state_for_page_placeholder(),
                )
            if not _session_is_active(page):
                return _result(
                    False, "NOT_LOGGED_IN", "Phiên WFX đã hết hạn. Hãy đăng nhập lại.",
                    **_division_state_for_page_placeholder(),
                )
            if menu_ready and not menu_error:
                message = (
                    f"Tài khoản WFX hiện tại không có quyền truy cập Division {target['label']}. "
                    "Vui lòng liên hệ quản trị viên WFX để được cấp quyền hoặc chọn Division khác."
                )
                _write_log(log, f"[DIVISION] {message}")
                return _result(False, "DIVISION_ACCESS_DENIED", message, **current)
            return _result(
                False,
                "DIVISION_OPTION_NOT_FOUND",
                f"Chưa đọc được menu Division {target['label']} trên WFX. "
                "Chờ trang tải xong rồi thử lại.",
                **current,
            )

        _write_log(log, f"[DIVISION] Đang chuyển sang {target['label']}...")
        actionable.evaluate("element => element.click()", timeout=DIVISION_CLICK_TIMEOUT_MS)
        started_wait = time.monotonic()
        deadline = started_wait + DIVISION_CONFIRM_TIMEOUT_SECONDS
        retry_at = started_wait + DIVISION_RETRY_AFTER_SECONDS
        route_observed_at: float | None = None
        retried = False
        while time.monotonic() < deadline:
            state = _division_state_for_page(page)
            if state.get("current_division") == key:
                _write_log(log, f"[DIVISION] Đã chuyển sang {target['label']}.")
                return _result(
                    True,
                    "DIVISION_CHANGED",
                    f"Đã chuyển sang Division {target['label']}.",
                    **state,
                )
            now = time.monotonic()
            route_state = _division_route_state_for_page(page)
            if route_state and route_state.get("current_division") == key:
                if route_observed_at is None:
                    route_observed_at = now
                elif now - route_observed_at >= DIVISION_ROUTE_SETTLE_SECONDS:
                    _write_log(
                        log,
                        f"[DIVISION] Đã xác nhận {target['label']} qua Base Setting.",
                    )
                    return _result(
                        True,
                        "DIVISION_CHANGED",
                        f"Đã chuyển sang Division {target['label']}.",
                        **route_state,
                    )
            else:
                route_observed_at = None
                if not retried and now >= retry_at:
                    _write_log(
                        log,
                        f"[DIVISION] WFX phản hồi chậm, thử lại {target['label']}...",
                    )
                    actionable.evaluate("element => element.click()", timeout=DIVISION_CLICK_TIMEOUT_MS)
                    retried = True
            _wait(page, 250)
        return _result(
            False,
            "DIVISION_CHANGE_NOT_CONFIRMED",
            f"WFX chưa xác nhận Division {target['label']}.",
            **_division_state_for_page(page),
        )
    except Exception as exc:
        if isinstance(exc, PlaywrightError):
            _write_log(log, f"[DIVISION] {type(exc).__name__}: {exc}")
            if not _chrome_is_ready() or (page is not None and page.is_closed()):
                return _result(
                    False, "CHROME_CLOSED", "Trình duyệt làm việc đã đóng.",
                    **_division_state_for_page_placeholder(),
                )
            if page is not None and not _session_is_active(page):
                return _result(
                    False, "NOT_LOGGED_IN", "Phiên WFX đã hết hạn. Hãy đăng nhập lại.",
                    **_division_state_for_page_placeholder(),
                )
        return _result(
            False,
            "DIVISION_CHANGE_FAILED",
            f"{type(exc).__name__}: {exc}",
            **_division_state_for_page_placeholder(),
        )
    finally:
        if playwright is not None:
            playwright.stop()


def check_session(log: Callable[[str], None] = print) -> dict[str, Any]:
    """Kiểm tra Chrome hiện tại mà không điều hướng hoặc login lại."""
    if not _chrome_is_ready():
        return _result(False, "CHROME_CLOSED", "Trình duyệt làm việc chưa được mở.")
    playwright: Playwright | None = None
    try:
        playwright = sync_playwright().start()
        # Keepalive gọi hàm này mỗi 4 phút. Không activate tab WFX chính vì
        # user có thể đang xem popup/tab Costing.
        _browser, page = _connect_to_chrome(
            playwright,
            bring_to_front=False,
        )
        if _session_is_active(page):
            _write_log(log, "[SESSION] Đang sử dụng phiên WFX đã login.")
            return _result(
                True,
                "SESSION_ACTIVE",
                "Đã kết nối phiên WFX đang mở.",
                **_division_state_for_page(page),
            )
        return _result(False, "NOT_LOGGED_IN", "Chưa có phiên WFX đăng nhập.")
    except CDPConnectTimeout as exc:
        return _result(False, "CDP_CONNECT_TIMEOUT", str(exc), failed_stage="connect_browser")
    except Exception as exc:
        if _is_browser_closed_error(exc):
            _write_log(log, f"[SESSION] {type(exc).__name__}: {exc}")
            return _result(False, "CHROME_CLOSED", CHROME_CLOSED_MESSAGE)
        return _result(False, "SESSION_CHECK_FAILED", f"{type(exc).__name__}: {exc}")
    finally:
        if playwright is not None:
            playwright.stop()


def check_module_access(
    module_specs: list[dict[str, str]],
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Đọc menu WFX thực tế để xác định module nào tài khoản được cấp quyền.

    Chỉ kiểm tra anchor menu đang tồn tại trong trang home, không click và
    không làm thay đổi màn hình đang làm việc.
    """
    if not _chrome_is_ready():
        return _result(
            False,
            "CHROME_CLOSED",
            "Trình duyệt làm việc chưa được mở.",
            accessible_module_ids=[],
        )
    playwright: Playwright | None = None
    try:
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(
            playwright,
            bring_to_front=False,
        )
        if not _session_is_active(page):
            return _result(
                False,
                "NOT_LOGGED_IN",
                "Chưa có phiên WFX đăng nhập.",
                accessible_module_ids=[],
            )
        accessible: list[str] = []
        for spec in module_specs:
            module_id = str(spec.get("id") or "")
            xpath = str(spec.get("xpath") or "")
            if not module_id or not xpath:
                continue
            try:
                if page.locator(f"xpath={xpath}").count() > 0:
                    accessible.append(module_id)
            except PlaywrightError:
                continue
        _write_log(
            log,
            f"[ACCESS] Đã xác minh {len(accessible)}/{len(module_specs)} module Admin.",
        )
        return _result(
            True,
            "MODULE_ACCESS_CHECKED",
            "Đã xác minh quyền module WFX.",
            accessible_module_ids=accessible,
        )
    except Exception as exc:
        return _result(
            False,
            "MODULE_ACCESS_CHECK_FAILED",
            f"{type(exc).__name__}: {exc}",
            accessible_module_ids=[],
        )
    finally:
        if playwright is not None:
            playwright.stop()


def capture_failure_screenshot(
    path: str | Path,
    log: Callable[[str], None] = print,
) -> bool:
    """Chụp tab WFX hiện tại sau lỗi; không đọc cookie/storage."""
    if not _chrome_is_ready():
        return False
    playwright: Playwright | None = None
    try:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(
            playwright,
            bring_to_front=False,
        )
        page.screenshot(path=str(destination), full_page=False)
        _write_log(log, "[DIAGNOSTIC] Đã lưu ảnh lỗi cục bộ.")
        return destination.is_file()
    except Exception as error:
        _write_log(
            log,
            f"[DIAGNOSTIC] Không chụp được ảnh lỗi: {type(error).__name__}",
        )
        return False
    finally:
        if playwright is not None:
            playwright.stop()


def _same_user(left: str | None, right: str | None) -> bool:
    return str(left or "").strip().casefold() == str(right or "").strip().casefold()


def _reopen_login_form(page: Page, log: Callable[[str], None]) -> bool:
    """Đưa Chrome về màn đăng nhập WFX để đổi sang tài khoản khác.

    Trả ``False`` khi WFX giữ nguyên phiên cũ (server bỏ qua điều hướng tới
    trang đăng nhập). Khi đó app KHÔNG được âm thầm dùng tiếp phiên đó.
    """
    try:
        page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=LOGIN_PAGE_TIMEOUT_MS,
        )
    except PlaywrightError as error:
        _write_log(
            log,
            f"[SESSION] Không mở lại được màn đăng nhập: {type(error).__name__}",
        )
        return False
    return _wait_for_auth_surface(page, ACCOUNT_SWITCH_WAIT_SECONDS) == "login"


def run(
    user_id: str | None = None,
    password: str | None = None,
    company_id: str = COMPANY_ID,
    log: Callable[[str], None] = print,
    session_owner: str | None = None,
) -> dict[str, Any]:
    """Chỉ đăng nhập WFX. Không tự mở module và không đóng Chrome.

    ``session_owner`` là User ID mà app tin rằng đang sở hữu phiên Chrome
    hiện tại (``None`` = không biết). WFX không cho đọc chắc chắn User ID
    đang đăng nhập, nên đây là nguồn duy nhất để biết một phiên còn sống có
    đúng là của tài khoản người dùng vừa lưu hay không. Thiếu nó thì
    "Đổi tài khoản" chỉ đổi mỗi cái tên hiển thị.
    """
    user_id = (user_id or os.getenv("WFX_USER_ID", "")).strip()
    password = password or os.getenv("WFX_PASSWORD", "")
    playwright: Playwright | None = None
    page: Page | None = None
    # Lỗi trước khi bám được tab WFX là lỗi trình duyệt, không bao giờ là WFX
    # từ chối mật khẩu: trả LOGIN_FAILED ở đây sẽ khóa nhầm credential đúng.
    browser_connected = False
    try:
        _start_persistent_chrome(log)
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(playwright)
        browser_connected = True
        _attach_dialog_handler(page, log)
        _write_log(log, "[SESSION] Đang chờ trang WFX sẵn sàng...")
        auth_surface = _wait_for_auth_surface(
            page,
            AUTH_SURFACE_WAIT_SECONDS,
        )
        mismatched = (
            auth_surface == "session"
            and bool(user_id)
            and bool(str(session_owner or "").strip())
            and not _same_user(session_owner, user_id)
        )
        if mismatched:
            _write_log(
                log,
                "[SESSION] Trình duyệt đang giữ phiên của tài khoản khác; "
                "đang mở lại màn đăng nhập...",
            )
            if not password:
                return _result(
                    False,
                    "MISSING_CREDENTIALS",
                    "Chưa lưu User ID và Password trong Settings.",
                )
            if not _reopen_login_form(page, log):
                return _result(
                    False,
                    "SESSION_USER_MISMATCH",
                    "Trình duyệt làm việc vẫn đang đăng nhập tài khoản WFX "
                    "khác. Hãy đăng xuất WFX trong trình duyệt rồi thử lại.",
                    session_user_id=str(session_owner or "").strip(),
                )
            auth_surface = "login"
        elif auth_surface == "session":
            _write_log(log, "[SESSION] Phiên WFX vẫn còn hiệu lực, không login lại.")
            return _result(
                True,
                "SESSION_REUSED",
                "Đã dùng lại phiên WFX đang đăng nhập.",
                url=page.url,
                session_user_id=str(session_owner or "").strip() or None,
                **_division_state_for_page(page),
            )
        if not user_id or not password:
            return _result(
                False,
                "MISSING_CREDENTIALS",
                "Chưa lưu User ID và Password trong Settings.",
            )
        if auth_surface == "unknown":
            _write_log(
                log,
                "[SESSION] Trang cũ không phản hồi; đang tải lại màn đăng nhập...",
            )
        login(page, user_id, password, company_id)
        _write_log(log, "Đăng nhập thành công.")
        return _result(
            True,
            "LOGGED_IN",
            "Đăng nhập thành công. Chrome vẫn đang mở.",
            url=page.url,
            session_user_id=user_id,
            **_division_state_for_page(page),
        )
    except CDPConnectTimeout as exc:
        return _result(False, "CDP_CONNECT_TIMEOUT", str(exc), failed_stage="connect_browser")
    except LoginRejected as exc:
        _write_log(log, f"[SESSION] WFX không cho đăng nhập: {exc.reason}")
        return _result(False, exc.code, exc.message, login_rejection=exc.reason)
    except PlaywrightTimeoutError as exc:
        try:
            delayed_surface = (
                _wait_for_auth_surface(page, 10) if page is not None else "unknown"
            )
        except Exception as wait_error:
            # Lỗi trong nhánh xử lý timeout không được thoát khỏi run(): trước
            # đây nó thành PANEL_ERROR và mất luôn lý do timeout ban đầu.
            _write_log(log, f"[SESSION] {type(wait_error).__name__}: {wait_error}")
            if _is_browser_closed_error(wait_error, page):
                return _result(False, "CHROME_CLOSED", CHROME_CLOSED_MESSAGE)
            delayed_surface = "unknown"
        if delayed_surface == "session":
            _write_log(
                log,
                "[SESSION] WFX phản hồi trễ nhưng đã xác nhận đăng nhập.",
            )
            return _result(
                True,
                "LOGGED_IN_AFTER_DELAY",
                "Đăng nhập thành công sau khi WFX tải chậm.",
                url=page.url,
                session_user_id=user_id or None,
                **_division_state_for_page(page),
            )
        detail = str(exc).splitlines()[0][:160]
        message = (
            "Đăng nhập không thành công hoặc trang WFX phản hồi quá chậm."
            f" Chi tiết: {detail}"
        )
        _write_log(log, message)
        return _result(False, "LOGIN_TIMEOUT", message)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        _write_log(log, message)
        stage = {} if browser_connected else {"failed_stage": "connect_browser"}
        if _is_browser_closed_error(exc, page):
            # Không phải WFX từ chối mật khẩu: trả LOGIN_FAILED ở đây sẽ làm app
            # khóa nhầm bộ credential đang lưu.
            return _result(False, "CHROME_CLOSED", CHROME_CLOSED_MESSAGE, **stage)
        if _is_network_error(exc):
            return _result(False, "NETWORK_UNAVAILABLE", NETWORK_UNAVAILABLE_MESSAGE)
        if not browser_connected:
            if isinstance(exc, FileNotFoundError):
                return _result(False, "BROWSER_NOT_FOUND", str(exc), **stage)
            return _result(
                False,
                "CHROME_OPEN_FAILED",
                f"Không mở được trình duyệt làm việc: {message}",
                **stage,
            )
        return _result(False, "LOGIN_FAILED", message)
    finally:
        # Chỉ ngắt Playwright; Chrome là tiến trình độc lập và tiếp tục chạy.
        if playwright is not None:
            playwright.stop()
