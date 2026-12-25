"""Upload một file vào folder CONSUMPTION REQUEST của nhiều Style.

Mỗi Style đi đúng màn upload của WFX: mở Style bằng cửa sổ riêng, vào folder
theo TÊN (vị trí và id folder khác nhau giữa các Style), gắn file, Save rồi đọc
lại bảng. Dòng vừa gắn chỉ nằm trong trang với ``ObjectAttachmentID`` âm; chỉ
khi WFX trả về id dương thì file mới thật sự được lưu.

File trùng tên đã có trong folder thì bỏ qua. Nhờ vậy chạy lại sau lỗi, sau Stop
hoặc sau một lượt Save chưa rõ kết quả không bao giờ tạo file thứ hai.
"""

from __future__ import annotations

import re
import time as _time
from collections.abc import Iterable
from pathlib import Path

from wfx_panel.automation._common import (
    Any,
    Callable,
    Frame,
    Page,
    Playwright,
    PlaywrightError,
    _first_line,
    _result,
    _wait,
    _write_log,
    sync_playwright,
)
from wfx_panel.automation.browser import (
    _chrome_is_ready,
    _close_alert,
    _connect_to_chrome,
    _is_login_expired_alert,
)
from wfx_panel.automation.catalog.article import _article_page_has_code
from wfx_panel.automation.catalog.quick_find import (
    _FIND_CODE_JS,
    _OPEN_ARTICLE_JS,
    GET_DATA_PATH,
    SERVER_ROW_LIMIT,
    _article_detail_url,
    _styles_from_api_rows,
)
from wfx_panel.automation.runtime import (
    AutomationCancelled,
    cancellation_deferred,
    checkpoint,
)
from wfx_panel.automation.session import _session_is_active

FOLDER_PREFIX = "CONSUMPTION REQ"
CODE_COLUMN = "lnkArticleCode"
SEASON_COLUMN = "lblSeason"
# Tab WFX chính không mang CatalogType trên URL; nút Code dùng được với "0".
DEFAULT_CATALOG_TYPE = "0"
CODE_PREFIXES = ("SWV", "SKN", "PSW", "PSK", "PSG")
MAX_SEASON_QUERIES = 160
FETCH_CONCURRENCY = 4
# WFX trả các truy vấn cùng phiên lần lượt, nên cả nhóm phải đủ thời gian xếp
# hàng (đo thật: 10 giây không đủ cho mùa trên 100 Style).
QUERY_TIMEOUT_MS = 60_000

OPEN_TIMEOUT_S = 25.0
FOLDER_TIMEOUT_S = 20.0
UPLOAD_TIMEOUT_S = 180.0
SAVE_TIMEOUT_S = 60.0
POLL_MS = 150

# WFX bỏ các ký tự này khỏi tên file trước khi đưa vào bảng.
_STRIPPED_NAME_CHARS = re.compile(r"[|\\{}()\[\]@^$+*?&,]")

# Hết phiên thì WFX đẩy cửa sổ Style về trang đăng nhập.
_LOGIN_PAGE = re.compile(r"^https?://[^/]+/(?:$|[?#]|wfx_home\.aspx)")

_FIND_MANY_JS = (
    "async jobs => Promise.all(jobs.map(job => (" + _FIND_CODE_JS + ")(job)))"
)

_FOLDERS_JS = r"""() => [...document.querySelectorAll('li[nodeid]')].map(item => {
  const action = item.querySelector('span[onclick]');
  return {
    id: item.getAttribute('nodeid') || '',
    name: (action?.textContent || '').replace(/\s+/g, ' ').trim(),
  };
}).filter(folder => folder.id && folder.name)"""

_OPEN_FOLDER_JS = r"""id => {
  const item = [...document.querySelectorAll('li[nodeid]')]
    .find(node => node.getAttribute('nodeid') === id);
  const action = item?.querySelector('span[onclick]');
  if (!action) return false;
  action.click();
  return true;
}"""

_FOLDER_STATE_JS = r"""() => {
  if (document.readyState !== 'complete') return null;
  const grid = typeof GetObjGrid === 'function'
    ? GetObjGrid('FileUploadDownloadTechpack')?.[0] : null;
  if (!grid?.rowTemplate?.[0]) return null;
  const visible = node => Boolean(node && node.getClientRects().length);
  const dialog = [...document.querySelectorAll('.dialogMessage')].find(visible);
  return {
    folder_id: String(grid.rowTemplate[0].ObjectID ?? ''),
    loading: Boolean(document.querySelector('#imgProgressBar')),
    can_upload: Boolean(document.querySelector('#divFileUpload input[type="file"]')),
    can_save: Boolean(document.querySelector(
      '#titlebarFileUploadDownloadTechpack .clsPageTitleBarToolSave')),
    rows: Array.from(grid.data || []).filter(Boolean).map(row => ({
      id: Number(row.ObjectAttachmentID),
      name: String(row.UserFileName ?? ''),
      comment: String(row.Comments ?? ''),
    })),
    dialog: dialog ? {
      error: Boolean(dialog.querySelector('.dialogContentleftError')),
      text: (dialog.querySelector('.dialogContentright')?.textContent || '')
        .replace(/\s+/g, ' ').trim(),
    } : null,
  };
}"""

# Ghi vào đúng dòng dữ liệu mà ô Comments của WFX ghi khi người dùng gõ xong.
_SET_COMMENT_JS = r"""comment => {
  const grid = GetObjGrid('FileUploadDownloadTechpack')[0];
  const row = Array.from(grid.data || [])
    .find(item => item && Number(item.ObjectAttachmentID) < 0);
  if (!row) return false;
  row.Comments = comment;
  row.Edited = '1';
  return true;
}"""

# setTimeout: Save gọi ajax đồng bộ và có thể alert, không được giữ evaluate.
_CLICK_SAVE_JS = r"""() => {
  const button = document.querySelector(
    '#titlebarFileUploadDownloadTechpack .clsPageTitleBarToolSave');
  if (!button) return false;
  setTimeout(() => button.click(), 0);
  return true;
}"""


class _StyleFailure(Exception):
    """Một Style không upload được; các Style sau vẫn chạy tiếp."""

    def __init__(
        self,
        message: str,
        *,
        technical: bool = False,
        unconfirmed: bool = False,
        detail: str = "",
    ) -> None:
        super().__init__(message)
        self.detail = detail  # chỉ ghi log, không đưa vào câu báo người dùng
        self.technical = technical
        self.unconfirmed = unconfirmed


class _SessionLost(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def stored_file_name(file_name: str) -> str:
    """Tên file sau khi WFX bỏ ký tự đặc biệt."""
    return _STRIPPED_NAME_CHARS.sub("", file_name)


def _same_name(left: str, right: str) -> bool:
    return " ".join(left.split()).casefold() == " ".join(right.split()).casefold()


# -- danh sách Style -------------------------------------------------------


def _query_catalog(
    page: Page,
    category_value: str,
    queries: list[dict[str, str]],
) -> list[dict[str, Any]]:
    """Hỏi datasource Catalog từ tab WFX chính; không cần mở Catalog."""
    checkpoint()
    responses = page.evaluate(
        _FIND_MANY_JS,
        [
            {
                "path": GET_DATA_PATH,
                "catCode": category_value,
                "filters": [
                    {"column": column, "value": value}
                    for column, value in query.items()
                ],
                "timeoutMs": QUERY_TIMEOUT_MS,
            }
            for query in queries
        ],
    )
    for response in responses or []:
        error = response.get("error") if isinstance(response, dict) else "?"
        if error == "SESSION_MISSING":
            raise _SessionLost("NOT_LOGGED_IN")
        if error:
            raise _StyleFailure(
                "WFX chưa trả danh sách Style. Hãy thử lại sau giây lát.",
                technical=True,
                detail=f"GetData: {error}",
            )
    return list(responses or [])


def _season_rows(
    page: Page,
    category_value: str,
    season: str,
) -> tuple[list[dict[str, Any]], bool]:
    """Mọi Style có Season chứa ``season`` và cờ đã lấy đủ hay chưa.

    Server cắt mỗi truy vấn ở 100 dòng mới nhất, nên truy vấn đầy được chia nhỏ
    theo đầu Code: SWV → SWV0…SWV9 → SWV00….
    """
    folded = season.casefold()
    found: dict[str, dict[str, Any]] = {}
    pending = [""]
    asked = 0
    complete = True
    while pending:
        if asked >= MAX_SEASON_QUERIES:
            complete = False
            break
        batch, pending = pending[:FETCH_CONCURRENCY], pending[FETCH_CONCURRENCY:]
        asked += len(batch)
        responses = _query_catalog(
            page,
            category_value,
            [
                {SEASON_COLUMN: season, **({CODE_COLUMN: prefix} if prefix else {})}
                for prefix in batch
            ],
        )
        for prefix, response in zip(batch, responses, strict=True):
            rows = [row for row in response.get("rows") or [] if isinstance(row, dict)]
            matching = [
                row for row in rows if folded in str(row.get("season") or "").casefold()
            ]
            if rows and not matching:
                raise _StyleFailure(
                    "WFX không lọc được theo Mùa vừa nhập.", technical=True
                )
            for style in _styles_from_api_rows(matching):
                found.setdefault(style["code"].casefold(), style)
            if len(rows) < SERVER_ROW_LIMIT:
                continue
            if prefix:
                pending.extend(f"{prefix}{digit}" for digit in range(10))
            else:
                seen = {
                    match.group(0).upper()
                    for row in matching
                    if (match := re.match(r"[A-Za-z]+", str(row.get("code") or "")))
                }
                pending.extend(sorted(seen | set(CODE_PREFIXES)))
    return sorted(found.values(), key=lambda style: style["code"].casefold()), complete


def list_catalog_styles_by_season(
    category_value: str,
    season: str,
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Danh sách Style theo Mùa. Chỉ đọc, không điều hướng tab nào."""
    playwright: Playwright | None = None
    try:
        if not _chrome_is_ready():
            return _result(False, "CHROME_CLOSED", "Trình duyệt làm việc chưa được mở.")
        playwright = sync_playwright().start()
        _browser, page = _connect_to_chrome(playwright, bring_to_front=False)
        if not _session_is_active(page):
            raise _SessionLost("NOT_LOGGED_IN")
        styles, complete = _season_rows(page, category_value, season)
        _write_log(
            log, f"[CONSUMPTION] Mùa: {len(styles)} Style, lấy đủ={complete}."
        )
        if not styles:
            return _result(
                False,
                "CONSUMPTION_SEASON_EMPTY",
                "Không có Style Apparel nào thuộc Mùa vừa nhập.",
                styles=[],
            )
        return _result(
            True,
            "CONSUMPTION_STYLES_READY",
            f"Đã lấy {len(styles)} Style theo Mùa."
            + ("" if complete else " WFX còn Style chưa lấy hết; hãy nhập Mùa cụ thể hơn."),
            styles=[
                {
                    "code": style["code"],
                    "name": style.get("article_name") or "",
                    "season": style.get("season") or "",
                }
                for style in styles
            ],
            truncated=not complete,
        )
    except _SessionLost as lost:
        return _lost_result(lost)
    except _StyleFailure as failure:
        _write_log(log, f"[CONSUMPTION] {failure} {failure.detail}")
        return _result(False, "CONSUMPTION_SEASON_FAILED", str(failure))
    except Exception as exc:
        _write_log(log, f"[CONSUMPTION] {type(exc).__name__}: {_first_line(exc)}")
        return _result(
            False,
            "CONSUMPTION_SEASON_FAILED",
            "Chưa lấy được danh sách Style theo Mùa từ WFX.",
        )
    finally:
        if playwright is not None:
            playwright.stop()


def _lost_result(lost: _SessionLost, **data: Any) -> dict[str, Any]:
    return _result(
        False,
        lost.code,
        "Trình duyệt làm việc đã đóng."
        if lost.code == "CHROME_CLOSED"
        else "Phiên WFX đã hết hạn. Hãy đăng nhập lại.",
        **data,
    )


# -- một Style ------------------------------------------------------------


class _StyleWindow:
    """Cửa sổ Style do chính app mở; đóng lại khi xong.

    Chỉ hộp thoại của cửa sổ này được app xử lý. Hộp thoại ở tab khác của người
    dùng giữ nguyên, trừ alert hết phiên (chỉ có nút OK).
    """

    def __init__(self, main: Page, log: Callable[[str], None]) -> None:
        self.main = main
        self.log = log
        self.page: Page | None = None
        self.alerts: list[str] = []
        self.expired = False
        self._held: list[Any] = []

    def __enter__(self) -> _StyleWindow:
        self.main.context.on("dialog", self._on_dialog)
        return self

    def __exit__(self, *_exc: object) -> None:
        try:
            if self.page is not None and not self.page.is_closed():
                self.page.close(run_before_unload=False)
        except PlaywrightError:
            pass
        finally:
            try:
                self.main.context.remove_listener("dialog", self._on_dialog)
            except Exception:
                pass

    def _on_dialog(self, dialog: Any) -> None:
        if _is_login_expired_alert(dialog):
            self.expired = True
            _close_alert(dialog)
            return
        if self.page is None:
            # Chưa biết cửa sổ nào là của mình: giữ lại, không bấm hộ.
            self._held.append(dialog)
            return
        if dialog.page != self.page:
            return
        self.alerts.append(" ".join(str(dialog.message or "").split()))
        try:
            if dialog.type in {"alert", "beforeunload"}:
                dialog.accept()
            else:
                dialog.dismiss()
        except PlaywrightError:
            pass

    def check(self) -> None:
        """Dừng đúng lý do khi phiên, trình duyệt hoặc cửa sổ không còn."""
        if self.expired:
            raise _SessionLost("NOT_LOGGED_IN")
        if self.main.is_closed():
            raise _SessionLost("CHROME_CLOSED")
        if self.page is not None and self.page.is_closed():
            raise _StyleFailure("Cửa sổ Style đã bị đóng khi đang xử lý.")

    def wait(self, milliseconds: int = POLL_MS) -> None:
        self.check()
        _wait(self.main, milliseconds)
        self.check()

    def open(self, style: dict[str, Any], url: str) -> None:
        context = self.main.context
        before = list(context.pages)
        # Tên cửa sổ riêng từng lượt: không tái dùng popup ArticleDetail của
        # người dùng, và CDP luôn thấy đây là một trang mới.
        name = f"WfxSmartConsumption{_time.monotonic_ns()}"
        if not self.main.evaluate(_OPEN_ARTICLE_JS, {"url": url, "name": name}):
            raise _StyleFailure("Trình duyệt chặn cửa sổ Style.", technical=True)
        marker = f"id={style['article_id']}&".casefold()
        deadline = _time.monotonic() + OPEN_TIMEOUT_S
        while _time.monotonic() < deadline:
            if self.page is None:
                self.page = next(
                    (
                        page
                        for page in context.pages
                        if page not in before and page.opener() == self.main
                    ),
                    None,
                )
                held, self._held = self._held, []
                for dialog in held:
                    self._on_dialog(dialog)
            if self.page is not None:
                address = str(self.page.url or "").casefold()
                if _LOGIN_PAGE.search(address):
                    raise _SessionLost("NOT_LOGGED_IN")
                if marker in address and _article_page_has_code(
                    self.page, style["code"]
                ):
                    return
            self.wait()
        raise _StyleFailure("WFX chưa mở được Style này.", technical=True)

    def _tree(self) -> Frame | None:
        assert self.page is not None
        for frame in self.page.frames:
            try:
                if frame.evaluate(_FOLDERS_JS):
                    return frame
            except PlaywrightError:
                continue
        return None

    def open_folder(self) -> tuple[Frame, dict[str, Any]]:
        """Vào folder CONSUMPTION REQUEST theo tên và chờ bảng file ổn định."""
        deadline = _time.monotonic() + FOLDER_TIMEOUT_S
        tree = self._tree()
        while tree is None:
            if _time.monotonic() >= deadline:
                raise _StyleFailure(
                    "Không đọc được cây folder của Style.", technical=True
                )
            self.wait()
            tree = self._tree()
        folder = pick_consumption_folder(tree.evaluate(_FOLDERS_JS))
        if not tree.evaluate(_OPEN_FOLDER_JS, folder["id"]):
            raise _StyleFailure("Không mở được folder CONSUMPTION.", technical=True)

        previous: dict[str, Any] | None = None
        deadline = _time.monotonic() + FOLDER_TIMEOUT_S
        while _time.monotonic() < deadline:
            self.wait(300)
            found = self._folder(folder["id"])
            if found is None or found[1]["loading"]:
                previous = None
                continue
            # Hai lần đọc giống nhau: bảng rỗng lúc này là rỗng thật.
            if previous == found[1]:
                return found
            previous = found[1]
        raise _StyleFailure("Bảng file CONSUMPTION chưa tải xong.", technical=True)

    def _folder(self, folder_id: str) -> tuple[Frame, dict[str, Any]] | None:
        assert self.page is not None
        for frame in self.page.frames:
            state = _folder_state(frame)
            if state is not None and state["folder_id"] == folder_id:
                return frame, state
        return None


def _folder_state(frame: Frame) -> dict[str, Any] | None:
    try:
        state = frame.evaluate(_FOLDER_STATE_JS)
    except PlaywrightError:
        return None
    return state if isinstance(state, dict) else None


def pick_consumption_folder(folders: Iterable[dict[str, str]]) -> dict[str, str]:
    matches = [
        folder
        for folder in folders
        if str(folder.get("name") or "").upper().startswith(FOLDER_PREFIX)
    ]
    if len(matches) == 1:
        return matches[0]
    common = [folder for folder in matches if folder["name"].upper().endswith("-ALL")]
    if len(common) == 1:
        return common[0]
    raise _StyleFailure(
        "Style có nhiều folder CONSUMPTION, app không tự chọn."
        if matches
        else "Style không có folder CONSUMPTION REQUEST."
    )


def _saved_row(state: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next(
        (row for row in state["rows"] if row["id"] > 0 and _same_name(row["name"], name)),
        None,
    )


def _attach_file(
    window: _StyleWindow,
    frame: Frame,
    file_path: Path,
) -> str:
    """Gắn file và trả về tên WFX đặt cho dòng tạm; chưa ghi gì vào Style."""
    frame.locator('#divFileUpload input[type="file"]').first.set_input_files(
        str(file_path)
    )
    deadline = _time.monotonic() + UPLOAD_TIMEOUT_S
    while _time.monotonic() < deadline:
        window.wait()
        state = _folder_state(frame)
        if state is None:
            continue
        pending = next((row for row in state["rows"] if row["id"] < 0), None)
        if pending is not None:
            return str(pending["name"])
        _raise_refusal(window, state, "WFX không nhận file")
    raise _StyleFailure("Quá thời gian chờ WFX nhận file.", technical=True)


def _raise_refusal(
    window: _StyleWindow, state: dict[str, Any] | None, prefix: str
) -> None:
    dialog = (state or {}).get("dialog") or {}
    text = window.alerts[-1] if window.alerts else ""
    if not text and (
        dialog.get("error") or "no record" in str(dialog.get("text")).casefold()
    ):
        text = str(dialog.get("text") or "không rõ lý do")
    if text:
        raise _StyleFailure(f"{prefix}: {text[:160]}")


def _save(window: _StyleWindow, frame: Frame, name: str) -> dict[str, Any]:
    """Bấm Save một lần rồi chờ dòng file có id thật."""
    if not frame.evaluate(_CLICK_SAVE_JS):
        raise _StyleFailure("Không thấy nút Save của WFX.", technical=True)
    try:
        deadline = _time.monotonic() + SAVE_TIMEOUT_S
        while _time.monotonic() < deadline:
            window.wait()
            state = _folder_state(frame)
            saved = _saved_row(state, name) if state else None
            if saved is not None:
                return saved
            _raise_refusal(window, state, "WFX không cho Save")
        # Không thấy phản hồi: mở lại folder để đọc dữ liệu từ server.
        _frame, state = window.open_folder()
        saved = _saved_row(state, name)
    except (_StyleFailure, PlaywrightError) as error:
        if isinstance(error, _StyleFailure) and str(error).startswith("WFX không cho Save"):
            raise
        raise _StyleFailure(
            "Đã bấm Save nhưng chưa đọc được kết quả. Chạy lại dòng này, app sẽ "
            "kiểm tra file trước khi upload.",
            technical=True,
            unconfirmed=True,
        ) from error
    if saved is None:
        raise _StyleFailure("WFX không lưu file sau khi bấm Save.", technical=True)
    return saved


def _upload_to_style(
    main: Page,
    style: dict[str, Any],
    url: str,
    file_path: Path,
    comment: str,
    log: Callable[[str], None],
    on_save: Callable[[], None],
) -> tuple[str, str]:
    """``(trạng thái, ghi chú)`` của một Style."""
    with _StyleWindow(main, log) as window:
        window.open(style, url)
        frame, state = window.open_folder()
        if _saved_row(state, stored_file_name(file_path.name)):
            return "exists", "Folder đã có file cùng tên."
        if not state["can_upload"] or not state["can_save"]:
            raise _StyleFailure("Tài khoản không có quyền upload vào folder này.")
        name = _attach_file(window, frame, file_path)
        # WFX có thể đổi tên khác dự đoán; đóng cửa sổ là bỏ dòng tạm.
        if _saved_row(_folder_state(frame) or state, name):
            return "exists", "Folder đã có file cùng tên."
        if comment and not frame.evaluate(_SET_COMMENT_JS, comment):
            raise _StyleFailure("Không ghi được Comment.", technical=True)
        window.check()
        checkpoint()
        with cancellation_deferred():
            on_save()
            saved = _save(window, frame, name)
        if comment and not _same_name(saved["comment"], comment):
            return "uploaded", "Đã upload nhưng Comment trên WFX chưa đúng."
        return "uploaded", ""


# -- cả danh sách ----------------------------------------------------------


def _find_style(page: Page, category_value: str, code: str) -> tuple[dict, str]:
    response = _query_catalog(page, category_value, [{CODE_COLUMN: code}])[0]
    folded = code.casefold()
    style = next(
        (
            row
            for row in _styles_from_api_rows(response.get("rows") or [])
            if row["code"].casefold() == folded
        ),
        None,
    )
    if style is None:
        raise _StyleFailure("Không tìm thấy Style Code này trên WFX.")
    if style.get("link_disabled"):
        raise _StyleFailure("WFX đang khóa Style này.")
    url = _article_detail_url(
        style,
        catalog_type=str(response.get("catalogType") or DEFAULT_CATALOG_TYPE),
        company=str(response.get("company") or ""),
        category_value=category_value,
    )
    if url is None:
        raise _StyleFailure("WFX thiếu thông tin để mở Style.", technical=True)
    return style, url


def _reload_expired_tab(page: Page, log: Callable[[str], None]) -> None:
    """Phiên đã chết nhưng menu cũ còn trên tab: tải lại để đăng nhập thật."""
    _write_log(log, "[CONSUMPTION] WFX báo hết phiên; tải lại tab WFX chính.")
    try:
        page.reload(wait_until="domcontentloaded", timeout=20_000)
    except PlaywrightError:
        pass


def _summary(rows: list[dict[str, Any]]) -> str:
    counts = {
        status: sum(row["status"] == status for row in rows)
        for status in ("uploaded", "exists", "failed", "unconfirmed")
    }
    parts = [f"{counts['uploaded']} đã upload"]
    if counts["exists"]:
        parts.append(f"{counts['exists']} đã có sẵn")
    if counts["failed"]:
        parts.append(f"{counts['failed']} lỗi")
    if counts["unconfirmed"]:
        parts.append(f"{counts['unconfirmed']} chưa rõ kết quả")
    return " · ".join(parts)


def upload_consumption_file(
    category_value: str,
    file_path: Path | str,
    codes: Iterable[str],
    comment: str = "",
    log: Callable[[str], None] = print,
    *,
    progress: Callable[..., None] | None = None,
    on_row: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Upload tuần tự; ``on_row`` nhận kết quả từng Style ngay khi xong."""
    source = Path(file_path)
    targets = list(codes)
    rows: list[dict[str, Any]] = []
    save_started = False
    playwright: Playwright | None = None

    def mark_save() -> None:
        nonlocal save_started
        save_started = True

    def finish(code: str, status: str, message: str, technical: bool = False) -> None:
        row = {"code": code, "status": status, "message": message, "technical": technical}
        rows.append(row)
        _write_log(log, f"[CONSUMPTION] {code}: {status}{f' · {message}' if message else ''}")
        if on_row is not None:
            on_row(dict(row))

    def outcome(ok: bool, code: str, message: str) -> dict[str, Any]:
        return _result(ok, code, message, rows=rows, total=len(targets))

    try:
        if not _chrome_is_ready():
            raise _SessionLost("CHROME_CLOSED")
        playwright = sync_playwright().start()
        _browser, main = _connect_to_chrome(playwright, bring_to_front=False)
        if not _session_is_active(main):
            raise _SessionLost("NOT_LOGGED_IN")
        for index, code in enumerate(targets, start=1):
            checkpoint()
            if progress is not None:
                progress(
                    "upload",
                    f"Đang upload vào {code} · {index}/{len(targets)}",
                    index,
                    len(targets),
                )
            try:
                style, url = _find_style(main, category_value, code)
                status, message = _upload_to_style(
                    main, style, url, source, comment, log, mark_save
                )
                finish(code, status, message)
            except _StyleFailure as failure:
                if failure.detail:
                    _write_log(log, f"[CONSUMPTION] {code}: {failure.detail}")
                finish(
                    code,
                    "unconfirmed" if failure.unconfirmed else "failed",
                    str(failure),
                    failure.technical,
                )
            except _SessionLost as lost:
                if lost.code == "NOT_LOGGED_IN":
                    _reload_expired_tab(main, log)
                raise
            except PlaywrightError as exc:
                _write_log(log, f"[CONSUMPTION] {code}: {_first_line(exc)}")
                if main.is_closed() or not _chrome_is_ready():
                    raise _SessionLost("CHROME_CLOSED") from exc
                finish(code, "failed", "WFX đổi màn khi đang xử lý Style.", True)
    except AutomationCancelled:
        return outcome(
            False,
            "ACTION_CANCELLED",
            f"Đã dừng sau {len(rows)}/{len(targets)} Style: {_summary(rows)}.",
        )
    except _SessionLost as lost:
        # Chưa Save gì thì để app tự đăng nhập lại và chạy lại cả lượt. Đã Save
        # rồi thì dừng, giữ tiến độ cho người dùng chạy tiếp.
        if not save_started:
            return _lost_result(lost, rows=rows, total=len(targets))
        reason = (
            "Trình duyệt làm việc đã đóng"
            if lost.code == "CHROME_CLOSED"
            else "Phiên WFX đã hết hạn"
        )
        return outcome(
            False,
            "CONSUMPTION_SESSION_LOST",
            f"{reason} sau {len(rows)}/{len(targets)} Style: {_summary(rows)}. "
            "Đăng nhập lại rồi bấm Chạy tiếp.",
        )
    except Exception as exc:
        _write_log(log, f"[CONSUMPTION] {type(exc).__name__}: {_first_line(exc)}")
        return outcome(
            False,
            "CONSUMPTION_UPLOAD_FAILED",
            f"Upload Consumption dừng giữa chừng: {_summary(rows)}.",
        )
    finally:
        if playwright is not None:
            playwright.stop()

    failed = [row for row in rows if row["status"] in {"failed", "unconfirmed"}]
    if not failed:
        return outcome(
            True, "CONSUMPTION_UPLOAD_COMPLETED", f"Đã xong: {_summary(rows)}."
        )
    # Mọi Style đều hỏng vì lý do kỹ thuật là app hoặc WFX có vấn đề, không
    # phải do danh sách người dùng chọn.
    broken = len(failed) == len(rows) and all(row["technical"] for row in failed)
    return outcome(
        False,
        "CONSUMPTION_UPLOAD_FAILED" if broken else "CONSUMPTION_UPLOAD_PARTIAL",
        f"Đã chạy {len(rows)} Style: {_summary(rows)}. Xem lý do ở từng dòng.",
    )
