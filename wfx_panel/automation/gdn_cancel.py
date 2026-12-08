"""Cancel GDN rồi GDI cùng dòng trên Dispatch List cổ điển của WFX."""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

from wfx_panel.automation._common import (
    Frame,
    Page,
    PlaywrightError,
    _browser_boundary_result,
    _result,
    _wait,
    _write_log,
    sync_playwright,
)
from wfx_panel.automation.modules.menu import _active_wfx_page, _open_module_menu
from wfx_panel.automation.runtime import (
    AutomationCancelled,
    cancellation_deferred,
    checkpoint,
)
from wfx_panel.constants import GDN_CANCEL_XPATH

SEARCH_URL = (
    "https://prosports.worldfashionexchange.com/wfx/wfx_BaseSetting.aspx"
    "?MenuName=mnuGDNSearch&RedirURL=wfx_StockGDISearch.aspx%3FType=GDNList"
)


class GdnCancelError(Exception):
    def __init__(self, message: str, *, unconfirmed: bool = False) -> None:
        super().__init__(message)
        self.unconfirmed = unconfirmed


def validate_range(site: str, first: str, last: str) -> tuple[str, int, int]:
    """Không cho phép tìm/hủy với khoảng mở hoặc hai tiền tố khác nhau."""
    start = re.fullmatch(r"(D-[A-Z0-9]+-\d{2}-)(\d+)", first)
    end = re.fullmatch(r"(D-[A-Z0-9]+-\d{2}-)(\d+)", last)
    if not site or not start or not end or start[1] != end[1]:
        raise ValueError("Hãy chọn Site và nhập đủ From, To cùng tiền tố GDN.")
    if int(start[2]) > int(end[2]):
        raise ValueError("GDN From phải nhỏ hơn hoặc bằng GDN To.")
    return start[1], int(start[2]), int(end[2])


def _poll(page: Page, probe: Callable, message: str, seconds: float = 25):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        checkpoint()
        try:
            value = probe()
            if value:
                return value
        except PlaywrightError:
            pass  # document/frame đang chuyển trang
        _wait(page, 100)
    raise GdnCancelError(message)


def _find_frame(page: Page, kind: str) -> Frame | None:
    for frame in page.frames:
        url = urlsplit(frame.url)
        params = parse_qs(url.query)
        if kind == "search":
            matches = params.get("MenuName") == ["mnuGDNSearch"] or (
                url.path.lower().endswith("/wfx_stockgdisearch.aspx")
                and params.get("Type") == ["GDNList"]
            )
            ready = "#txtFromGDNNum"
        else:
            matches = url.path.lower().endswith(
                "/wfx_stockgdilist.aspx"
            ) and params.get("Type") == ["GDNList"]
            ready = "#cboDefaultSiteCode"
        if matches and frame.locator(ready).count():
            return frame
    return None


def _search_frame(page: Page, log: Callable) -> Frame:
    frame = _find_frame(page, "search")
    if frame is None:
        if page.locator(f"xpath={GDN_CANCEL_XPATH}").count():
            _open_module_menu(page, "GDN", GDN_CANCEL_XPATH, log)
        else:
            # Hỗ trợ cả tab Search/List độc lập, ngoài vỏ menu WFX.
            frame = _find_frame(page, "list")
            if frame is not None:
                frame.get_by_role("link", name="Search", exact=True).click(timeout=3000)
            else:
                page.goto(SEARCH_URL, wait_until="domcontentloaded", timeout=25000)
        frame = _poll(
            page, lambda: _find_frame(page, "search"), "Không mở được màn tìm GDN."
        )
    # Undo trả mọi điều kiện cũ về mặc định trước khi chọn Site/khoảng mới.
    frame.locator('a[href*="document.forms[0].reset"]').click(timeout=3000)
    frame.locator("#chk_6").set_checked(False, timeout=3000)
    frame.locator("#chk_8").set_checked(False, timeout=3000)
    return frame


def _sites(frame: Frame) -> list[dict]:
    return frame.locator("#cboDefaultSiteCode").evaluate("""s => [...s.options]
        .filter(o => o.value && o.textContent.trim() && !o.disabled)
        .map(o => ({value: o.value, label: o.textContent.trim()}))""")


def _submit_search(page: Page, frame: Frame, site: str, first: str, last: str) -> Frame:
    if site not in {item["value"] for item in _sites(frame)}:
        raise GdnCancelError("Site đã thay đổi. Hãy tải lại danh sách Site.")
    frame.locator("#cboDefaultSiteCode").select_option(site, timeout=3000)
    frame.locator("#chk_0").set_checked(True, timeout=3000)
    # WFX tự bỏ tick khi cả hai ô trống; tick cũng xóa To. Điền From trước,
    # bật điều kiện rồi mới điền To để không mất một đầu khoảng.
    frame.locator("#txtFromGDNNum").fill(first, timeout=3000)
    frame.locator("#txtFromGDNNum").press("Tab", timeout=3000)
    frame.locator("#chk_7").set_checked(True, timeout=3000)
    frame.locator("#txtToGDNNum").fill(last, timeout=3000)
    frame.locator("#txtToGDNNum").press("Tab", timeout=3000)
    frame.locator("a[onclick*=\"SelectAll('chkStatus'\"]").click(timeout=3000)
    actual = frame.evaluate("""() => ({
        site: document.querySelector('#cboDefaultSiteCode').value,
        first: document.querySelector('#txtFromGDNNum').value,
        last: document.querySelector('#txtToGDNNum').value,
        checked: ['chk_0','chk_7','chk_27'].every(id => document.getElementById(id).checked),
        dates: ['chk_6','chk_8'].some(id => document.getElementById(id).checked),
        statuses: [...document.querySelector('#chkStatus').options].every(o => o.selected)
    })""")
    if actual != {
        "site": site,
        "first": first,
        "last": last,
        "checked": True,
        "dates": False,
        "statuses": True,
    }:
        raise GdnCancelError(
            "WFX chưa nhận đủ Site, From, To hoặc điều kiện ngày/trạng thái. Đã dừng trước khi Search."
        )
    frame.get_by_role("link", name="Search", exact=True).click(timeout=3000)
    return _poll(page, lambda: _find_frame(page, "list"), "WFX chưa trả danh sách GDN.")


# Mỗi GDI có thể rowspan nhiều GDN. Giữ đúng GDI của nhóm, không tìm link
# bằng textContent của một hàng tổ tiên chứa cả bảng.
_LIST_JS = r"""() => {
    const norm = v => String(v || '').replace(/\s+/g, ' ').trim();
    const rows = [];
    for (const table of document.querySelectorAll('table')) {
        let owner = null, remaining = 0;
        for (const tr of table.rows) {
            const gdi = [...tr.querySelectorAll('a[onclick]')].find(a =>
                a.closest('tr') === tr && /^GDIView\s*\(/.test(a.getAttribute('onclick')));
            if (gdi) {
                const cell = gdi.closest('td');
                const id = gdi.getAttribute('onclick').match(/^GDIView\s*\(\s*(\d+)/)?.[1];
                owner = {gdi_id: id, gdi_no: norm(gdi.textContent),
                    gdi_click: gdi.getAttribute('onclick'),
                    status: norm(cell.previousElementSibling?.textContent)};
                remaining = cell.rowSpan || 1;
            }
            if (owner && remaining > 0) {
                for (const a of tr.querySelectorAll('a[onclick]')) {
                    if (a.closest('tr') !== tr) continue;
                    const id = a.getAttribute('onclick').match(/^GDNView\s*\(\s*(\d+)/)?.[1];
                    if (id) rows.push({...owner, gdn_id: id, gdn_no: norm(a.textContent),
                        gdn_click: a.getAttribute('onclick'),
                        cancelled: a.classList.contains('clsDeleted')});
                }
            }
            if (--remaining <= 0) owner = null;
        }
    }
    const text = norm(document.body.innerText);
    const pager = text.match(/Showing\s*\(\s*(\d+)\s*-\s*(\d+)\s*\)\s*of\s*(\d+)/i);
    return {rows, total: pager ? Number(pager[3]) : null,
        start: pager ? Number(pager[1]) : null,
        site: document.querySelector('#cboDefaultSiteCode')?.value,
        next: [...document.querySelectorAll('a')].some(a =>
            /^Next\s*\(/.test(a.getAttribute('onclick') || '') && a.getClientRects().length > 0)};
}"""


def _read_list(frame: Frame) -> dict:
    return frame.evaluate(_LIST_JS)


def _go_page(page: Page, frame: Frame, number: int) -> Frame:
    # GDI tự đóng và submit List trước khi CDP nhận đủ navigation event.
    # Chỉ thao tác tải List (idempotent) được thử lại khi document vừa đổi;
    # tuyệt đối không áp dụng retry này cho Cancel/OK của chứng từ.
    marker = str(time.monotonic_ns())

    def submit():
        target = _find_frame(page, "list")
        if target is None:
            return False
        target.evaluate(
            """({number, marker}) => {
        document.documentElement.dataset.wfxGdnNavigation = marker;
        const form = document.forms[0], url = new URL(form.action, location.href);
        url.searchParams.set('Page', String(number));
        url.searchParams.set('FromGDNView', '1');
        form.action = url.href; form.submit();
    }""",
            {"number": number, "marker": marker},
        )
        return True

    _poll(page, submit, f"Chưa mở được trang {number} của danh sách GDN.")
    stable = None

    def loaded():
        nonlocal stable
        target = _find_frame(page, "list")
        if target is None:
            stable = None
            return None
        state = target.evaluate(
            """marker => {
            if (document.readyState !== 'complete'
                || document.documentElement.dataset.wfxGdnNavigation === marker) return null;
            const url = new URL(document.forms[0].action, location.href);
            return {page: Number(url.searchParams.get('Page') || 1), text: document.body.innerText};
        }""",
            marker,
        )
        if not state or state["page"] != number or state != stable:
            stable = state
            return None
        return target

    return _poll(page, loaded, f"Chưa tải được trang {number} của danh sách GDN.")


def _collect(
    page: Page, frame: Frame, site: str, bounds: tuple, progress: Callable
) -> list[dict]:
    prefix, lower, upper = bounds
    records, seen = [], set()
    number = 1
    while True:
        checkpoint()
        state = _read_list(frame)
        if state["site"] != site or state["total"] is None:
            raise GdnCancelError(
                "Không xác nhận được Site hoặc số dòng của danh sách GDN."
            )
        if state["total"] and not state["rows"]:
            raise GdnCancelError(
                "WFX có kết quả nhưng chưa đọc được cặp GDN/GDI. Đã dừng trước khi hủy."
            )
        for row in state["rows"]:
            match = re.fullmatch(re.escape(prefix) + r"(\d+)", row["gdn_no"])
            if not match or not lower <= int(match[1]) <= upper or not row["gdi_id"]:
                raise GdnCancelError(
                    "Danh sách chứa chứng từ ngoài khoảng GDN hoặc thiếu GDI cùng dòng. Đã dừng trước khi hủy."
                )
            if row["gdn_id"] in seen:
                raise GdnCancelError(
                    "Danh sách GDN bị lặp khi chuyển trang. Đã dừng trước khi hủy."
                )
            seen.add(row["gdn_id"])
            records.append({**row, "page": number})
        progress(f"Đã đọc trang {number}: {len(records)} GDN.")
        if not state["next"]:
            return records
        if not state["rows"] or number >= state["total"]:
            raise GdnCancelError("Không xác nhận được phân trang GDN.")
        old_start = state["start"]
        frame.locator('a[onclick="Next();return false;"]').first.click(timeout=3000)
        frame = _poll(
            page,
            lambda: _find_frame(page, "list"),
            "Không mở được trang GDN tiếp theo.",
        )
        _poll(
            page,
            lambda frame=frame, old_start=old_start: (
                _read_list(frame)["start"] != old_start
            ),
            "WFX chưa chuyển trang GDN.",
        )
        number += 1


def _row(frame: Frame, record: dict) -> dict | None:
    return next(
        (
            row
            for row in _read_list(frame)["rows"]
            if row["gdn_id"] == record["gdn_id"] and row["gdi_id"] == record["gdi_id"]
        ),
        None,
    )


def _detail_matches(popup: Page, record: dict, kind: str) -> bool:
    url = urlsplit(popup.url)
    expected = "StockGDNID" if kind == "gdn" else "StockGDIID"
    return (
        url.path.lower().endswith(f"/wfx_stock{kind}view.aspx")
        and parse_qs(url.query).get(expected) == [record[f"{kind}_id"]]
        and bool(
            re.search(
                r"(?<![\w-])" + re.escape(record[f"{kind}_no"]) + r"(?![\w-])",
                popup.locator("body").inner_text(timeout=1000),
            )
        )
    )


def _cancel_one(
    page: Page, frame: Frame, record: dict, kind: str, log: Callable
) -> None:
    checkpoint()
    current = _row(frame, record)
    if current is None:
        raise GdnCancelError(
            "Dòng GDN/GDI đã thay đổi. Đã dừng để tránh hủy nhầm chứng từ."
        )
    if (kind == "gdn" and current["cancelled"]) or (
        kind == "gdi" and current["status"].casefold() in {"cancel", "cancelled"}
    ):
        return
    before = set(page.context.pages)
    link = frame.locator("a[onclick]").filter(
        has_text=re.compile(r"^\s*" + re.escape(record[f"{kind}_no"]) + r"\s*$")
    )
    if link.count() != 1 or link.get_attribute("onclick") != record[f"{kind}_click"]:
        raise GdnCancelError("Liên kết GDN/GDI không còn khớp dòng đã đọc.")
    link.click(timeout=3000)
    popup = _poll(
        page,
        lambda: next(
            (p for p in page.context.pages if _detail_matches(p, record, kind)), None
        ),
        "Không xác nhận được cửa sổ chứng từ GDN/GDI.",
    )
    previous_handler = getattr(popup, "_wfx_dialog_handler", None)
    if previous_handler is not None:
        popup.remove_listener("dialog", previous_handler)
    alerts = []
    confirms = []

    def dialog_handler(dialog):
        if dialog.type == "confirm" and not confirms:
            confirms.append(True)
            dialog.accept()
        elif dialog.type == "prompt" and confirms:
            dialog.accept("x")
        else:
            alerts.append(dialog.message)
            dialog.dismiss()

    popup.on("dialog", dialog_handler)
    submitted = False
    saved_ok = False
    try:
        button = popup.get_by_role("link", name=f"Cancel {kind.upper()}", exact=True)
        if not button.count():
            raise GdnCancelError(
                f"WFX chưa cho Cancel {kind.upper()}. Hãy kiểm tra trạng thái chứng từ."
            )
        # Không ngắt giữa xác nhận, nhập lý do và phản hồi ghi từ WFX.
        with cancellation_deferred():
            button.click(timeout=5000)

            def remarks_frame():
                if alerts:
                    raise GdnCancelError(
                        f"WFX từ chối Cancel {kind.upper()}. {alerts[-1][:200]}"
                    )
                return next(
                    (f for f in popup.frames if f.locator("#txtRemarks").count()), None
                )

            remarks = _poll(
                popup, remarks_frame, "Không mở được ô Remarks để nhập lý do hủy.", 12
            )
            remarks.locator("#txtRemarks").fill("x", timeout=3000)
            submitted = True
            try:
                remarks.get_by_role("link", name="OK", exact=True).click(timeout=5000)
            except PlaywrightError:
                if not popup.is_closed():
                    raise

            def saved():
                if alerts:
                    raise GdnCancelError(
                        f"WFX chưa xác nhận Cancel {kind.upper()}. Kiểm tra chứng từ trước khi chạy tiếp.",
                        unconfirmed=True,
                    )
                if popup.is_closed():
                    return True  # GDI tự đóng; caller còn xác nhận Status trên List.
                return (
                    _detail_matches(popup, record, kind)
                    and not popup.get_by_role(
                        "link", name=f"Cancel {kind.upper()}", exact=True
                    ).count()
                    and not popup.locator(f"#frameStock{kind.upper()}View").count()
                )

            _poll(
                page,
                saved,
                f"Chưa xác nhận kết quả Cancel {kind.upper()}; hãy kiểm tra WFX trước khi chạy lại.",
            )
            saved_ok = True
        _write_log(log, f"[GDN CANCEL] Đã gửi Cancel {kind.upper()} và lý do x.")
    except (PlaywrightError, GdnCancelError) as error:
        if submitted:
            raise GdnCancelError(
                f"Chưa xác nhận kết quả Cancel {kind.upper()}. Kiểm tra WFX trước khi chạy lại.",
                unconfirmed=True,
            ) from error
        raise
    finally:
        for alert in alerts:
            _write_log(log, f"[GDN CANCEL] WFX: {alert}")
        if not popup.is_closed():
            popup.remove_listener("dialog", dialog_handler)
            if previous_handler is not None:
                popup.on("dialog", previous_handler)
            if popup not in before and (saved_ok or not submitted):
                popup.close(run_before_unload=False)


def prepare_gdn_cancel(log: Callable = print) -> dict:
    playwright = None
    try:
        playwright = sync_playwright().start()
        _, page = _active_wfx_page(playwright, log)
        frame = _search_frame(page, log)
        return _result(
            True,
            "GDN_CANCEL_READY",
            "Đã tải Site. Chọn Site và nhập GDN From, To.",
            sites=_sites(frame),
        )
    except Exception as error:
        _write_log(log, f"[GDN CANCEL] {type(error).__name__}: {error}")
        return _browser_boundary_result(error) or _result(
            False,
            "GDN_CANCEL_FAILED",
            "Không mở được màn tìm GDN. Kiểm tra WFX rồi tải Site lại.",
        )
    finally:
        if playwright is not None:
            playwright.stop()


def run_gdn_cancel(
    site: str,
    first: str,
    last: str,
    log: Callable = print,
    progress: Callable | None = None,
) -> dict:
    site, first, last = site.strip(), first.strip().upper(), last.strip().upper()
    try:
        bounds = validate_range(site, first, last)
    except ValueError as error:
        return _result(False, "GDN_CANCEL_INPUT_INVALID", str(error))
    playwright = None
    counts = {"gdn_cancelled": 0, "gdi_cancelled": 0, "rows_completed": 0, "total": 0}
    current = None
    stage = "search"

    def emit(message):
        _write_log(log, f"[GDN CANCEL] {message}")
        if progress:
            progress({"message": message, **counts})

    try:
        playwright = sync_playwright().start()
        _, page = _active_wfx_page(playwright, log)
        frame = _submit_search(page, _search_frame(page, log), site, first, last)
        records = _collect(page, frame, site, bounds, emit)
        counts["total"] = len(records)
        if not records:
            return _result(
                True,
                "GDN_CANCEL_COMPLETED",
                "Không có GDN trong khoảng đã chọn.",
                **counts,
            )
        pending = Counter(row["gdi_id"] for row in records)
        active_page = records[-1]["page"]
        for current in records:
            checkpoint()
            if current["page"] != active_page:
                frame = _go_page(page, frame, current["page"])
                active_page = current["page"]
            if _read_list(frame)["site"] != site:
                raise GdnCancelError("Site trên danh sách đã thay đổi. Đã dừng xử lý.")
            stage = "gdn"
            emit(
                f"{counts['rows_completed'] + 1}/{len(records)} · Cancel {current['gdn_no']}"
            )
            checkpoint()
            with cancellation_deferred():
                _cancel_one(page, frame, current, "gdn", log)
                frame = _go_page(page, frame, current["page"])
                found = _row(frame, current)
                if not found or not found["cancelled"]:
                    raise GdnCancelError(
                        "Chưa thấy GDN đã hủy trên danh sách. Kiểm tra WFX trước khi chạy tiếp.",
                        unconfirmed=True,
                    )
                counts["gdn_cancelled"] += 1
            checkpoint()
            pending[current["gdi_id"]] -= 1
            # Nhiều GDN chung một GDI: chỉ hủy GDI sau GDN cuối trong khoảng.
            if pending[current["gdi_id"]] == 0:
                stage = "gdi"
                emit(
                    f"{counts['rows_completed'] + 1}/{len(records)} · Cancel {current['gdi_no']}"
                )
                checkpoint()
                with cancellation_deferred():
                    _cancel_one(page, frame, current, "gdi", log)
                    frame = _go_page(page, frame, current["page"])
                    found = _row(frame, current)
                    if not found or found["status"].casefold() not in {
                        "cancel",
                        "cancelled",
                    }:
                        raise GdnCancelError(
                            "Chưa thấy Status Cancelled của GDI. Kiểm tra WFX trước khi chạy tiếp.",
                            unconfirmed=True,
                        )
                    counts["gdi_cancelled"] += 1
            counts["rows_completed"] += 1
        return _result(
            True,
            "GDN_CANCEL_COMPLETED",
            f"Đã xác nhận hủy {counts['gdn_cancelled']} GDN và {counts['gdi_cancelled']} GDI.",
            **counts,
        )
    except AutomationCancelled:
        return _result(
            False,
            "ACTION_CANCELLED",
            f"Đã dừng. Đã xác nhận {counts['gdn_cancelled']} GDN và {counts['gdi_cancelled']} GDI; kiểm tra dòng đang làm trước khi chạy lại.",
            **counts,
            current_document=(current or {}).get(f"{stage}_no", ""),
        )
    except Exception as error:
        _write_log(log, f"[GDN CANCEL] {type(error).__name__}: {error}")
        # Chỉ được tự khôi phục phiên trước khi bắt đầu ghi chứng từ đầu tiên.
        boundary = _browser_boundary_result(error) if stage == "search" else None
        return boundary or _result(
            False,
            "GDN_CANCEL_UNCONFIRMED"
            if getattr(error, "unconfirmed", False)
            else "GDN_CANCEL_FAILED",
            f"{error if isinstance(error, GdnCancelError) else 'Không hoàn tất được Cancel GDN.'} Đã xác nhận {counts['gdn_cancelled']} GDN và {counts['gdi_cancelled']} GDI.",
            **counts,
            current_document=(current or {}).get(f"{stage}_no", ""),
        )
    finally:
        if playwright is not None:
            playwright.stop()
