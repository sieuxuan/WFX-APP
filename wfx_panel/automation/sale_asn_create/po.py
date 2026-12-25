"""Tìm và thêm PO trong popup Add Order Details.

Search PO của WFX là tìm chứa chuỗi nên kết quả phải lọc lại theo PO No. exact
trước khi chọn: 779 không được nhận 779A. PO cuối dùng link OK bên
trong cell action, các PO trước dùng Add & Continue."""

from __future__ import annotations

import re
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any

from wfx_panel.automation._common import (
    Frame,
    PlaywrightError,
    PlaywrightTimeoutError,
    _wait,
    _write_log,
    time,
)
from wfx_panel.automation.runtime import cancellation_deferred
from wfx_panel.automation.sale_asn_create.constants import (
    PO_CONTINUE_SELECTOR,
    PO_OK_SELECTOR,
    PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
    PO_POPUP_SELECTOR,
    PO_RESULTS_TABLE_SELECTOR,
    PO_SEARCH_SELECTOR,
    SALE_ASN_PO_SEARCH_FIELDS,
    SALE_ASN_PO_SEARCH_LABELS,
    STYLE_INPUT_SELECTORS,
)
from wfx_panel.automation.sale_asn_create.errors import (
    _is_transient_frame_error,
    _POAddUnconfirmed,
    _POFrameChanged,
)
from wfx_panel.automation.sale_asn_create.form import _frame_with_selector
from wfx_panel.automation.sale_asn_create.line_mapping import (
    _order_style_matches,
    _selection_identity,
)
from wfx_panel.automation.sale_asn_create.values import (
    _decimal_display,
    _decimal_or_none,
    _fold,
    _po_key,
)

_PO_RESULTS_JS = r"""root => {
    const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
    const fold = value => clean(value).toLocaleLowerCase('en');
    const shown = element => {
        if (!element || !element.isConnected) return false;
        const style = getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return style.display !== 'none' && style.visibility !== 'hidden'
            && rect.width > 0 && rect.height > 0;
    };
    const tables = (root.matches?.('table')
        ? [root]
        : [...root.querySelectorAll('div table, table')])
        .filter(table => shown(table) && table.querySelectorAll('tr').length > 1);
    let best = [];
    for (const table of tables) {
        const rows = [...table.querySelectorAll(':scope > tbody > tr, :scope > tr')];
        if (rows.length < 2) continue;
        let headers = [];
        let headerCells = [];
        let headerIndex = -1;
        rows.forEach((row, index) => {
            const cells = [...row.children];
            const texts = cells.map(cell => fold(cell.textContent));
            if (texts.some(text => /po\s*(no|number)|buyer order/.test(text))) {
                headers = texts; headerCells = cells; headerIndex = index;
            }
        });
        if (headerIndex < 0) continue;
        const indexFor = patterns => headers.findIndex(text =>
            patterns.some(pattern => pattern.test(text)));
        // Workbook dùng Buyer Order Ref (ví dụ 779), không phải mã PO/OC hệ
        // thống dạng PSW-BDG-.... Ưu tiên cột Buyer Order Ref dù bảng có một
        // cột "PO No." đứng trước; chỉ fallback khi tenant không có cột Ref.
        const buyerReferencePatterns = [
            /buyer\s*order\s*(ref|reference)/,
            /buyer.*(ref|reference)/,
        ];
        const buyerReferenceIndex = indexFor(buyerReferencePatterns);
        const poIndex = buyerReferenceIndex >= 0
            ? buyerReferenceIndex
            : indexFor([/po\s*(no|number)/, /buyer order/]);
        const styleIndex = indexFor([/style/, /article/]);
        const qtyIndex = indexFor([/dispatched\s*qty/, /dispatch\s*qty/, /^qty$/]);
        const valueFor = (cells, index, patterns, indexedCells) => {
            // Một số tenant thêm cột checkbox chỉ ở data row, làm index của
            // header lệch một ô. Ưu tiên semantic attributes, rồi ghép theo
            // tọa độ ngang của header/cell thay vì tin tuyệt đối vào index.
            for (const cell of cells) {
                const hint = fold([
                    cell.id,
                    cell.className,
                    cell.getAttribute('data-title'),
                    cell.getAttribute('headers'),
                    cell.getAttribute('aria-label'),
                    cell.getAttribute('colname'),
                ].filter(Boolean).join(' '));
                if (patterns.some(pattern => pattern.test(hint))) {
                    const value = clean(cell.textContent);
                    if (value) return value;
                }
            }
            if (indexedCells !== cells) return clean(indexedCells[index]?.textContent);
            const header = headerCells[index];
            if (header) {
                const headerRect = header.getBoundingClientRect();
                let aligned = null;
                let largestOverlap = 0;
                for (const cell of cells) {
                    const rect = cell.getBoundingClientRect();
                    const overlap = Math.min(headerRect.right, rect.right)
                        - Math.max(headerRect.left, rect.left);
                    if (overlap > largestOverlap) {
                        largestOverlap = overlap;
                        aligned = cell;
                    }
                }
                if (aligned && largestOverlap > 0) {
                    return clean(aligned.textContent);
                }
            }
            return cells.length === headerCells.length ? clean(cells[index]?.textContent) : '';
        };
        const candidates = [];
        rows.slice(headerIndex + 1).forEach((row, rowIndex) => {
            if (!shown(row)) return;
            const cells = [...row.children];
            const action = row.querySelector(
                'input[type="checkbox"][name="optShipmentId"], '
                + 'input[type="checkbox"], input[type="radio"]'
            );
            if (!action) return;
            const actionCell = action.closest('td');
            const indexedCells = cells.length === headerCells.length + 1
                && cells.includes(actionCell) && !clean(actionCell.textContent)
                ? cells.filter(cell => cell !== actionCell)
                : cells;
            candidates.push({
                row_index: headerIndex + 1 + rowIndex,
                selection_name: clean(action.name),
                selection_value: clean(action.value),
                selection_order_id: clean(action.getAttribute('orderid')),
                po_no: valueFor(cells, poIndex, buyerReferenceIndex >= 0
                    ? buyerReferencePatterns : [/po\s*(no|number)/, /buyer order/],
                    indexedCells),
                style_no: valueFor(cells, styleIndex, [/style/, /article/], indexedCells),
                dispatched_qty: valueFor(cells, qtyIndex, [
                    /dispatched\s*qty/, /dispatch\s*qty/, /^qty$/,
                ], indexedCells),
                cell_values: cells.map(cell => clean(cell.textContent)),
                text: clean(row.textContent),
            });
        });
        if (candidates.length > best.length) best = candidates;
    }
    return best;
}"""


_SELECT_PO_ROW_JS = r"""(root, spec) => {
    const selector =
        'input[type="checkbox"][name="optShipmentId"], '
        + 'input[type="checkbox"], input[type="radio"]';
    const matches = (control, identity) => Boolean(control)
        && control.isConnected
        && String(control.value || '') === String(identity.selection_value || '')
        && (!identity.selection_name || control.name === identity.selection_name)
        && (!identity.selection_order_id
            || control.getAttribute('orderid') === identity.selection_order_id);
    const matchesIdentity = control => matches(control, spec);
    const selectedRows = spec.selected_rows || [spec];
    const inSelectionGroup = control => selectedRows.some(identity =>
        !identity.selection_name || control.name === identity.selection_name);
    for (const control of root.querySelectorAll(selector)) {
        if (control.type === 'checkbox' && control.checked && inSelectionGroup(control)
            && !selectedRows.some(identity => matches(control, identity))) {
            control.click();
            if (control.checked) return {ok: false, reason: 'checkbox-not-cleared'};
        }
    }
    const rows = [...root.querySelectorAll(':scope > tbody > tr, :scope > tr')];
    const rowIndex = Number(spec.row_index);
    const expectedRow = Number.isInteger(rowIndex) ? rows[rowIndex] : null;
    let action = expectedRow?.querySelector(selector) || null;
    if (!matchesIdentity(action)) {
        const exact = [...root.querySelectorAll(selector)].filter(matchesIdentity);
        if (exact.length !== 1) {
            return {
                ok: false,
                reason: 'checkbox-identity-ambiguous',
                count: exact.length,
                row_index: rowIndex,
            };
        }
        action = exact[0];
    }
    action.scrollIntoView({block: 'center', inline: 'nearest'});
    if (!action.checked) action.click();
    if (spec.verify_selection && !selectedRows.every(identity =>
        [...root.querySelectorAll(selector)].some(control => control.checked && matches(control, identity)))) {
        return {ok: false, reason: 'checkbox-selection-incomplete'};
    }
    return {
        ok: Boolean(action.checked),
        reason: action.checked ? '' : 'checkbox-not-checked',
        value: String(spec.selection_value || ''),
        row_index: rowIndex,
    };
}"""


def _fill_popup_input(frame: Frame, selector: str, value: str) -> bool:
    locator = frame.locator(selector).first
    # Popup root chỉ được trả về sau khi đã render. Selector biến thể của Style
    # thường không tồn tại trên từng tenant; đừng chờ 12 giây cho mỗi selector
    # vắng mặt trước khi thử selector kế tiếp.
    if not locator.count():
        return False
    try:
        locator.wait_for(state="visible", timeout=3_000)
    except (PlaywrightError, PlaywrightTimeoutError):
        return False
    try:
        if locator.input_value(timeout=500) == value:
            return True
    except PlaywrightError:
        pass
    locator.fill(value, timeout=5_000)
    return locator.input_value(timeout=1_000) == value


def _select_popup_destination(frame: Frame, destination: str) -> bool:
    select = frame.locator("#wfx_GMPOAsnSearch select[name='cboDestination'], #wfx_GMPOAsnSearch #cboDestination")
    if not select.count() or not select.first.is_visible():
        return False
    # Danh sách quốc gia có thể hàng trăm option. Đọc/chọn toàn bộ ngay trong
    # DOM một lần thay vì gọi Playwright riêng cho từng option.
    return bool(
        select.first.evaluate(
            r"""(control, requested) => {
                const clean = value => String(value || '')
                    .replace(/\s+/g, ' ').trim();
                const fold = value => clean(value).toLocaleLowerCase('en');
                const wanted = clean(requested);
                const options = [...control.options];
                const matches = wanted
                    ? options.filter(item =>
                        fold(item.textContent || item.title) === fold(wanted)
                        || fold(item.value) === fold(wanted))
                    : options.filter(item =>
                        !clean(item.value)
                        || /^\[?select\]?$/i.test(clean(item.textContent)));
                const option = matches.length === 1
                    ? matches[0]
                    : (!wanted ? options[0] : null);
                if (!option) return false;
                if (control.value === option.value && option.selected) return true;
                control.value = option.value;
                option.selected = true;
                control.dispatchEvent(new Event('change', {bubbles: true}));
                return true;
            }""",
            str(destination or "").strip(),
        )
    )


def _click_dom_action(locator: Any, *, timeout: int = 8_000) -> dict[str, Any]:
    """Click action WFX mà không phụ thuộc scroll hoặc foreground của Chrome."""

    locator.wait_for(state="visible", timeout=timeout)
    result = locator.evaluate(
        r"""node => {
            const action = node.matches('a, button, input, [onclick]')
                ? node
                : node.querySelector('a, button, input, [onclick]') || node;
            if (action.disabled || action.getAttribute('aria-disabled') === 'true') {
                return {ok: false, reason: 'action-disabled'};
            }
            action.click();
            return {ok: true, tag: action.tagName, id: action.id || ''};
        }"""
    )
    if not result.get("ok"):
        raise RuntimeError(
            f"SALE_ASN_ACTION_NOT_READY:{result.get('reason') or 'unknown'}"
        )
    return result


def _click_search(frame: Frame) -> None:
    search = frame.locator(PO_SEARCH_SELECTOR).first
    if not search.count():
        search = frame.locator("xpath=//*[@id='wfx_GMPOAsnSearch']/table[3]/tbody/tr/td[2]/input").first
    monitor_installed = False
    try:
        monitor_installed = bool(
            frame.evaluate(
                r"""() => {
                    const root = document.querySelector('#wfx_GMPOAsnSearch');
                    if (!root) return false;
                    window.__wfxPoSearchMonitor?.observer?.disconnect();
                    const state = {
                        changed: false,
                        lastMutation: performance.now(),
                    };
                    const observer = new MutationObserver(() => {
                        state.changed = true;
                        state.lastMutation = performance.now();
                    });
                    observer.observe(root, {
                        subtree: true,
                        childList: true,
                        attributes: true,
                        characterData: true,
                    });
                    window.__wfxPoSearchMonitor = {state, observer};
                    return true;
                }"""
            )
        )
    except PlaywrightError:
        pass
    _click_dom_action(search)
    if not monitor_installed:
        _wait(frame, 700)
        return

    started = time.monotonic()
    deadline = started + 5
    try:
        while time.monotonic() < deadline:
            state = frame.evaluate(
                r"""() => {
                    const monitor = window.__wfxPoSearchMonitor;
                    const shown = element => {
                        if (!element || !element.isConnected) return false;
                        const style = getComputedStyle(element);
                        const rect = element.getBoundingClientRect();
                        return style.display !== 'none'
                            && style.visibility !== 'hidden'
                            && rect.width > 0 && rect.height > 0;
                    };
                    const busy = [
                        '.blockUI', '.ui-widget-overlay', '.loading',
                        '[id*="loading" i]', '[id*="progress" i]'
                    ].some(selector =>
                        [...document.querySelectorAll(selector)].some(shown));
                    return {
                        changed: Boolean(monitor?.state?.changed),
                        quietMs: monitor
                            ? performance.now() - monitor.state.lastMutation
                            : 0,
                        busy,
                    };
                }"""
            )
            elapsed_ms = (time.monotonic() - started) * 1_000
            # Response nhanh: DOM đã đổi và yên ít nhất 120 ms. Nếu WFX không
            # mutate DOM khi kết quả giống hệt, giữ fallback 700 ms như trước.
            if (
                not state.get("busy")
                and (
                    (state.get("changed") and state.get("quietMs", 0) >= 120)
                    or (not state.get("changed") and elapsed_ms >= 700)
                )
            ):
                return
            _wait(frame, 60)
    except PlaywrightError as error:
        if _is_transient_frame_error(error):
            # Click Search đã chạy. WFX thường thay cả document để hiển thị
            # kết quả; frame cũ mất context không có nghĩa tìm PO thất bại.
            raise _POFrameChanged(search_submitted=True) from error
        raise
    finally:
        try:
            frame.evaluate(
                """() => {
                    window.__wfxPoSearchMonitor?.observer?.disconnect();
                    delete window.__wfxPoSearchMonitor;
                }"""
            )
        except PlaywrightError:
            pass


def _search_po(
    frame: Frame,
    row: dict,
    *,
    fields: Sequence[str],
) -> list[dict]:
    search_submitted = False
    try:
        enabled = set(fields)
        po_no = str(row.get("po_no") or "") if "po" in enabled else ""
        if not _fill_popup_input(frame, "#txtOCNo", po_no):
            raise _POFrameChanged(fields=fields, search_submitted=False)
        destination = (
            str(row.get("destination") or "")
            if "destination" in enabled
            else ""
        )
        _select_popup_destination(frame, destination)
        style = str(row.get("style_no") or "") if "style" in enabled else ""
        for selector in STYLE_INPUT_SELECTORS:
            if _fill_popup_input(frame, selector, style):
                break
        _click_search(frame)
        search_submitted = True
        table = frame.locator(PO_RESULTS_TABLE_SELECTOR).first
        table.wait_for(state="visible", timeout=5_000)
        return list(table.evaluate(_PO_RESULTS_JS) or [])
    except _POFrameChanged as error:
        if not error.fields:
            error.fields = tuple(fields)
        raise
    except PlaywrightError as error:
        if _is_transient_frame_error(error):
            raise _POFrameChanged(
                fields=fields,
                search_submitted=search_submitted,
            ) from error
        raise


# Sau Search, WFX thay cả document của popup (log thật: mọi lượt tìm đều có
# "popup Add PO vừa tải lại"). Khi tìm ra 0 dòng, document mới không có dòng
# kết quả nào; trước đây phần phục hồi coi đó là "chưa render", tìm lại từ đầu
# và lặp tới hết 40 giây rồi báo SALE_ASN_PO_SEARCH_NOT_READY. Chỉ nhận "0 kết
# quả" khi đúng popup đang giữ PO vừa tìm, không còn lớp loading và trạng thái
# rỗng đứng yên đủ lâu.
#
# WFX lúc chậm trả kết quả sau hơn 8 giây (log 17/12/2026: 7 kết quả tới sau 8,5
# giây), nên "rỗng" còn phải qua hai chốt: document đã tải xong và không còn
# request nào của chính popup đang chạy; vòng retry cũng tìm lại một lần rồi mới
# nhận 0 kết quả.
PO_EMPTY_RESULTS_SETTLE_SECONDS = 1.5


class _PopupRequests:
    """Request document/xhr/fetch còn đang chạy trong popup Add Order Details.

    Context không có ``on`` (fake trong test, driver lỗi) thì không theo dõi và
    ``pending`` luôn là False.
    """

    _EVENTS = ("request", "requestfinished", "requestfailed")

    def __init__(self, context: Any) -> None:
        self._context = context
        self._pending: dict[int, Any] = {}
        self._handlers = (self._on_request, self._on_done, self._on_done)
        try:
            for event, handler in zip(self._EVENTS, self._handlers, strict=True):
                context.on(event, handler)
        except (AttributeError, PlaywrightError):
            self.close()

    def _on_request(self, request: Any) -> None:
        if request.resource_type in {"document", "xhr", "fetch"}:
            self._pending[id(request)] = request

    def _on_done(self, request: Any) -> None:
        self._pending.pop(id(request), None)

    def pending(self, frame: Frame) -> bool:
        for request in list(self._pending.values()):
            try:
                if request.frame == frame:
                    return True
            except PlaywrightError:
                # Request điều hướng chưa gắn frame: không phải bằng chứng.
                continue
        return False

    def close(self) -> None:
        for event, handler in zip(self._EVENTS, self._handlers, strict=True):
            try:
                self._context.remove_listener(event, handler)
            except (AttributeError, PlaywrightError, ValueError, KeyError):
                pass
        self._pending.clear()

_PO_POPUP_STATE_JS = r"""() => {
    const popup = document.querySelector('#wfx_GMPOAsnSearch');
    const input = popup?.querySelector('#txtOCNo');
    if (!input) return null;
    const shown = element => {
        if (!element || !element.isConnected) return false;
        const style = getComputedStyle(element);
        const rect = element.getBoundingClientRect();
        return style.display !== 'none'
            && style.visibility !== 'hidden'
            && rect.width > 0 && rect.height > 0;
    };
    const busy = document.readyState !== 'complete' || [
        '.blockUI', '.ui-widget-overlay', '.loading',
        '[id*="loading" i]', '[id*="progress" i]'
    ].some(selector => [...document.querySelectorAll(selector)].some(shown));
    return {value: String(input.value || '').trim(), busy};
}"""


def _settled_empty_po_popup(frame: Frame, expected_po: str) -> bool:
    """Popup của đúng lượt tìm ``expected_po`` đã render xong mà không có dòng."""
    state = frame.evaluate(_PO_POPUP_STATE_JS)
    if not state or state.get("busy"):
        return False
    if _fold(state.get("value")) != _fold(expected_po):
        return False
    table = frame.locator(PO_RESULTS_TABLE_SELECTOR).first
    if table.count() and table.is_visible():
        return not list(table.evaluate(_PO_RESULTS_JS) or [])
    return True


def _recover_submitted_po_results(
    context: Any,
    *,
    timeout_s: float,
    expected_po: str | None = None,
    requests: _PopupRequests | None = None,
    max_timeout_s: float | None = None,
) -> tuple[Frame, list[dict]] | None:
    """Nhận bảng kết quả mà WFX đã render sau khi Search đổi document.

    ``expected_po`` là PO vừa điền khi lượt tìm có tiêu chí PO; chỉ khi đó mới
    được kết luận 0 kết quả. Popup còn request đang chạy thì chờ tiếp tới
    ``max_timeout_s`` thay vì để caller bấm Search lại, vì bấm lại là bỏ lượt
    WFX sắp trả và bắt đầu chờ từ đầu.
    """

    started = time.monotonic()
    deadline = started + timeout_s
    hard_deadline = started + max(timeout_s, max_timeout_s or 0)
    empty_since: dict[int, float] = {}
    popup_pending = False
    while (now := time.monotonic()) < deadline or (popup_pending and now < hard_deadline):
        seen_empty: set[int] = set()
        popup_pending = False
        for page in reversed(context.pages):
            for frame in reversed(page.frames):
                try:
                    table = frame.locator(PO_RESULTS_TABLE_SELECTOR).first
                    if table.count() and table.is_visible():
                        candidates = list(table.evaluate(_PO_RESULTS_JS) or [])
                        if candidates:
                            return frame, candidates
                    if requests is not None and requests.pending(frame):
                        popup_pending = popup_pending or bool(
                            frame.locator(f"{PO_POPUP_SELECTOR} #txtOCNo").count()
                        )
                        continue
                    if expected_po and _settled_empty_po_popup(frame, expected_po):
                        key = id(frame)
                        seen_empty.add(key)
                        first_seen = empty_since.setdefault(key, time.monotonic())
                        if time.monotonic() - first_seen >= PO_EMPTY_RESULTS_SETTLE_SECONDS:
                            return frame, []
                except PlaywrightError:
                    continue
        # Trạng thái rỗng phải liên tục; một lượt thấy loading/khác PO là đếm lại.
        empty_since = {key: value for key, value in empty_since.items() if key in seen_empty}
        if context.pages:
            _wait(context.pages[0], 100)
    return None


def _recovery_window(deadline: float) -> float:
    """Thời gian còn lại để nhận lại popup, không vượt timeout cấu hình.

    ``deadline - now`` với ``deadline = now0 + 40`` có thể làm tròn thành
    40.000000000000014 khi đồng hồ chưa nhích giữa hai lần đọc."""
    return min(
        PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
        max(0.1, deadline - time.monotonic()),
    )


def _auto_add_po_with_frame_retry(
    context: Any,
    popup_frame: Frame,
    row: dict,
    log: Callable[[str], None],
    *,
    final: bool,
    search_fields: Sequence[str],
) -> tuple[bool, list[dict], str, Frame]:
    """Nhận lại popup/kết quả nếu WFX đổi document lúc Search."""

    requests = _PopupRequests(context)
    try:
        return _run_po_search_attempts(
            context,
            popup_frame,
            row,
            log,
            requests,
            final=final,
            search_fields=search_fields,
        )
    finally:
        requests.close()


def _run_po_search_attempts(
    context: Any,
    popup_frame: Frame,
    row: dict,
    log: Callable[[str], None],
    requests: _PopupRequests,
    *,
    final: bool,
    search_fields: Sequence[str],
) -> tuple[bool, list[dict], str, Frame]:
    deadline = time.monotonic() + PO_POPUP_RECOVERY_TIMEOUT_SECONDS
    recovered_search: tuple[tuple[str, ...], list[dict]] | None = None
    reported_reload = False
    # Số tiêu chí dài nhất đã nhận được kết quả. Mỗi lần dài thêm là WFX vẫn
    # đang trả lời, nên tính lại giờ: trước đây WFX chậm làm kết quả PO + Style
    # vừa về đã bị bỏ vì hết 40 giây chung. Tối đa bằng số tiêu chí nên vòng lặp
    # luôn có điểm dừng.
    furthest = 0
    empty_once: set[tuple[str, ...]] = set()
    while time.monotonic() < deadline:
        try:
            kwargs: dict[str, Any] = {
                "final": final,
                "search_fields": search_fields,
            }
            if recovered_search is not None:
                kwargs["recovered_search"] = recovered_search
            added, candidates, reason = _auto_add_po(
                popup_frame, row, log, **kwargs
            )
            return added, candidates, reason, popup_frame
        except _POFrameChanged as changed:
            if not reported_reload:
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: popup Add PO vừa tải lại; đang nhận kết quả từ frame mới.",
                )
                reported_reload = True
            remaining = _recovery_window(deadline)
            if changed.search_submitted:
                recovered = _recover_submitted_po_results(
                    context,
                    timeout_s=min(8, remaining),
                    max_timeout_s=remaining,
                    requests=requests,
                    expected_po=(
                        str(row.get("po_no") or "").strip()
                        if "po" in tuple(changed.fields or ())
                        else None
                    ),
                )
                searched = tuple(changed.fields)
                if recovered is not None and not recovered[1] and searched not in empty_once:
                    empty_once.add(searched)
                    _write_log(
                        log,
                        f"[SALE ASN] Dòng {row.get('source_row')}: WFX chưa hiện kết quả PO; tìm lại một lần để xác nhận.",
                    )
                    recovered = None
                if recovered is not None:
                    popup_frame, candidates = recovered
                    recovered_search = (searched, candidates)
                    if len(searched) > furthest:
                        furthest = len(searched)
                        deadline = time.monotonic() + PO_POPUP_RECOVERY_TIMEOUT_SECONDS
                    _write_log(
                        log,
                        f"[SALE ASN] Dòng {row.get('source_row')}: đã nhận {len(candidates)} kết quả PO từ frame mới.",
                    )
                    continue
            recovered_search = None
            remaining = _recovery_window(deadline)
            _popup_page, popup_frame = _frame_with_selector(
                context,
                f"{PO_POPUP_SELECTOR} #txtOCNo",
                timeout_s=remaining,
            )
    raise RuntimeError("SALE_ASN_PO_SEARCH_NOT_READY")


def _add_selected_po_candidates(
    frame: Frame,
    row: dict,
    candidates: Sequence[dict],
    log: Callable[[str], None],
    *,
    final: bool,
) -> None:
    if not candidates:
        raise RuntimeError("SALE_ASN_PO_SELECTION_REQUIRED")
    selected_values: list[str] = []
    selected_rows = [{key: str(candidate.get(key) or "") for key in (
        "selection_name", "selection_value", "selection_order_id",
    )} for candidate in candidates]
    for index, chosen in enumerate(candidates):
        selected = frame.locator(PO_RESULTS_TABLE_SELECTOR).first.evaluate(
            _SELECT_PO_ROW_JS,
            {
                "row_index": chosen.get("row_index"),
                "selection_name": str(chosen.get("selection_name") or ""),
                "selection_value": str(chosen.get("selection_value") or ""),
                "selection_order_id": str(chosen.get("selection_order_id") or ""),
                "selected_rows": selected_rows,
                "verify_selection": index == len(candidates) - 1,
            },
        )
        if not selected.get("ok"):
            raise RuntimeError(
                "SALE_ASN_PO_SELECTION_NOT_CONFIRMED:"
                f"{selected.get('reason') or 'unknown'}"
            )
        selected_values.append(str(selected.get("value") or ""))
    _write_log(
        log,
        (
            f"[SALE ASN] Dòng {row.get('source_row')}: đã chọn "
            f"{len(selected_values)} dòng ({', '.join(selected_values)})."
        ),
    )
    action_selector = PO_OK_SELECTOR if final else PO_CONTINUE_SELECTOR
    button = frame.locator(action_selector).first
    button.wait_for(state="visible", timeout=5_000)
    try:
        clicked = button.evaluate(
            """container => {
                const action = container.matches('a, button, input, [onclick]')
                    ? container
                    : container.querySelector('a, button, input, [onclick]');
                if (!action) return {ok: false, reason: 'action-not-found'};
                action.click();
                return {ok: true, tag: action.tagName, id: action.id || ''};
            }"""
        )
    except PlaywrightError as error:
        raise _POAddUnconfirmed(row, candidates) from error
    if not clicked.get("ok"):
        raise RuntimeError(
            f"SALE_ASN_PO_SELECTION_NOT_CONFIRMED:{clicked.get('reason')}"
        )
    if final:
        _write_log(
            log,
            (
                "[SALE ASN] PO cuối: đã bấm link OK để thêm PO và đóng "
                f"Add Order Details ({clicked.get('tag') or 'node'})."
            ),
        )
        return
    try:
        with cancellation_deferred():
            _wait(frame, 250)
    except PlaywrightError as error:
        raise _POAddUnconfirmed(row, candidates) from error


def _unique_dispatched_qty_subset(
    candidates: Sequence[dict],
    expected_qty: Decimal | None,
) -> list[dict] | None:
    """Trả tập dòng duy nhất có tổng Dispatched Qty bằng Qty file.

    ``None`` nghĩa là thiếu Qty, không có đáp án, có nhiều đáp án hoặc số trạng
    thái vượt ngưỡng an toàn. Không đoán khi hai tổ hợp cùng cho một tổng.
    """

    if expected_qty is None or expected_qty <= 0 or not candidates:
        return None
    quantities = [
        _decimal_or_none(candidate.get("dispatched_qty"))
        for candidate in candidates
    ]
    if any(value is None or value <= 0 for value in quantities):
        return None

    states = _qty_subsets(quantities, expected_qty)
    selected = states.get(expected_qty) if states is not None else None
    return [dict(candidates[index]) for index in selected] if selected else None


def _qty_subsets(
    quantities: Sequence[Decimal], max_qty: Decimal,
) -> dict[Decimal, tuple[int, ...] | None] | None:
    # value None đánh dấu tổng này có từ hai tổ hợp trở lên.
    states: dict[Decimal, tuple[int, ...] | None] = {Decimal("0"): ()}
    for index, quantity in enumerate(quantities):
        updated = dict(states)
        for total, subset in states.items():
            combined = total + quantity
            if combined > max_qty:
                continue
            proposed = None if subset is None else (*subset, index)
            if combined not in updated:
                updated[combined] = proposed
            elif updated[combined] != proposed:
                updated[combined] = None
        states = updated
        if len(states) > 4096:
            return None

    return states


def _combined_po_candidates(
    row: dict, candidates: Sequence[dict], expected_qty: Decimal, *, searched_style: bool,
) -> list[dict]:
    wanted_po, wanted_style = _po_key(row.get("po_no")), _fold(row.get("style_no"))
    quantities = [
        _decimal_or_none(candidate.get("dispatched_qty"))
        for candidate in candidates
    ]
    if any(qty is None or qty <= 0 for qty in quantities):
        return []
    single_line_states = _qty_subsets(quantities, expected_qty)
    if single_line_states is None or expected_qty in single_line_states:
        return []
    totals = {}
    total = expected_qty
    for member, qty in row["_remaining_group_quantities"].items():
        total += qty
        totals[total] = member
    return [
        {
            **candidate,
            "_combined_members": [member for member in row["_remaining_group_quantities"] if member <= totals[qty]],
            "_combined_is_last": bool(row.get("_remaining_group_is_last") and qty == total),
        }
        for candidate, qty in zip(candidates, quantities, strict=True)
        if qty in totals
        and _po_reference_matches(candidate.get("po_no"), wanted_po)
        and (
            _order_style_matches(wanted_style, _fold(candidate.get("style_no")))
            or (searched_style and not _fold(candidate.get("style_no")))
        )
    ]


def _match_separate_po_group(
    row: dict, exact: Sequence[dict], expected_qty: Decimal, *, searched_style: bool,
) -> list[dict]:
    """Match toàn bộ các dòng còn lại của nhóm, mỗi dòng Excel một dòng WFX."""
    sources_by_qty: dict[Decimal, deque[int]] = defaultdict(deque)
    sources_by_qty[expected_qty].append(int(row["source_row"]))
    for source_row, qty in row["_remaining_group_quantities"].items():
        sources_by_qty[qty].append(source_row)

    wanted_style = _fold(row.get("style_no"))
    candidates = [
        item for item in exact if (
            _order_style_matches(wanted_style, _fold(item.get("style_no")))
            or (searched_style and not _fold(item.get("style_no")))
        )
    ]
    eligible = []
    for item in candidates:
        qty = _decimal_or_none(item.get("dispatched_qty"))
        if qty is None or qty <= 0:
            return []
        if qty in sources_by_qty:
            eligible.append((item, qty))
    expected_counts = {qty: len(sources) for qty, sources in sources_by_qty.items()}
    if Counter(qty for _, qty in eligible) != expected_counts:
        return []
    identities = {_selection_identity(item) for item, _ in eligible}
    if len(identities) != len(eligible) or any(not value for _, value, _ in identities):
        return []
    return [
        {**item, "_matched_source_row": sources_by_qty[qty].popleft()}
        for item, qty in eligible
    ]


def _po_reference(value: object) -> str:
    """Tách Buyer Ref khỏi mã OC WFX, giữ nguyên hậu tố ADD."""
    text = str(value or "").strip()
    system_no, separator, reference = text.partition("/")
    if separator and re.fullmatch(r"PS[WKG]-[^/]+", system_no.strip(), flags=re.IGNORECASE):
        return " ".join(reference.split())
    return text


def _po_reference_matches(value: object, requested_po: str) -> bool:
    if not requested_po:
        return False
    return _po_key(value) == requested_po or _po_key(_po_reference(value)) == requested_po


def _candidate_po_reference(item: dict) -> str:
    """Đọc Buyer Ref từ cột PO hoặc một ô ghép OC/Buyer Ref xác định được."""
    parsed = str(item.get("po_no") or "").strip()
    if parsed and not re.fullmatch(r"PS[WKG]-[^/]+", parsed, flags=re.IGNORECASE):
        return _po_reference(parsed)
    cells = item.get("cell_values")
    if not isinstance(cells, (list, tuple)):
        return ""
    references = {
        _po_key(reference): reference
        for value in cells
        if (reference := _po_reference(value)) and reference != str(value or "").strip()
    }
    return next(iter(references.values())) if len(references) == 1 else ""


def _po_search_row(row: dict, source_rows: Sequence[dict]) -> dict:
    """Dành các mã PO và ADD có trong file cho đúng dòng Excel."""
    reserved = {_po_key(source.get("po_no")) for source in source_rows}
    return {**row, "_reserved_po_refs": reserved}


def _auto_add_po(
    frame: Frame,
    row: dict,
    log: Callable[[str], None],
    *,
    final: bool = False,
    search_fields: Sequence[str] = SALE_ASN_PO_SEARCH_FIELDS,
    recovered_search: tuple[tuple[str, ...], list[dict]] | None = None,
) -> tuple[bool, list[dict], str]:
    configured = tuple(
        field for field in SALE_ASN_PO_SEARCH_FIELDS if field in set(search_fields)
    ) or SALE_ASN_PO_SEARCH_FIELDS
    # Destination là tùy chọn.  Không để một giá trị đang chọn từ PO trước trong
    # popup vô tình trở thành điều kiện lọc cho dòng hiện tại khi ô Excel trống.
    enabled = tuple(
        field
        for field in configured
        if field != "destination" or str(row.get("destination") or "").strip()
    )
    if "destination" in configured and "destination" not in enabled:
        _write_log(
            log,
            f"[SALE ASN] Dòng {row.get('source_row')}: Destination trống, bỏ qua tiêu chí Destination.",
        )
    if not enabled:
        # PO No là khóa bắt buộc của mỗi dòng workbook, nên là điểm tựa an toàn
        # khi người dùng chỉ bật Destination nhưng dòng hiện tại để trống.
        enabled = ("po",)
    active: list[str] = []
    last: list[dict] = []
    label = ""
    expected_qty = _decimal_or_none(row.get("qty"))
    group_quantities = row.get("_remaining_group_quantities", {})
    requested_po = _po_key(row.get("po_no"))
    reserved_refs = row.get("_reserved_po_refs", set())
    wanted_style = _fold(row.get("style_no"))
    for field in enabled:
        exact: list[dict] = []
        related_add: list[dict] = []
        nearby: list[dict] = []
        qty_fallback = False
        active.append(field)
        label = " + ".join(SALE_ASN_PO_SEARCH_LABELS[item] for item in active)
        active_fields = tuple(active)
        if recovered_search is not None:
            recovered_fields = tuple(recovered_search[0])
            if (
                len(active_fields) < len(recovered_fields)
                and recovered_fields[: len(active_fields)] == active_fields
            ):
                # Search của các prefix này đã chạy trước khi popup thay document.
                # Đi thẳng tới đúng bộ tiêu chí đã submit để không reset kết quả
                # vừa phục hồi (ví dụ PO + Style = 1) về Search chỉ theo PO.
                continue
            if recovered_fields == active_fields:
                last = list(recovered_search[1])
                recovered_search = None
            else:
                recovered_search = None
                last = _search_po(frame, row, fields=active_fields)
        else:
            last = _search_po(frame, row, fields=active_fields)
        excluded = {tuple(identity) for identity in row.get("_used_line_selections", ())}
        if excluded:
            last = [candidate for candidate in last if _selection_identity(candidate) not in excluded]
        if row.get("_require_style"):
            # Không chọn nhanh theo PO/Qty khi cùng PO có nhiều Style.
            if "style" not in active_fields and "style" in enabled and any(
                not _fold(item.get("style_no")) for item in last
            ):
                continue
            last = [
                item for item in last
                if _order_style_matches(wanted_style, _fold(item.get("style_no")))
                or ("style" in active_fields and wanted_style and not _fold(item.get("style_no")))
            ]
        elif "style" in active_fields and wanted_style:
            last = [
                item for item in last
                if not (style := _fold(item.get("style_no"))) or _order_style_matches(wanted_style, style)
            ]
        if requested_po:
            raw_count = len(last)
            unreadable = []
            for item in last:
                reference = _candidate_po_reference(item)
                reference_key = _po_key(reference)
                if reference_key == requested_po:
                    if _po_key(item.get("po_no")) != requested_po:
                        item = {**item, "po_no": str(row.get("po_no") or "")}
                    exact.append(item)
                elif (
                    not requested_po.endswith(" add")
                    and reference_key == f"{requested_po} add"
                    and reference_key not in reserved_refs
                ):
                    related_add.append({**item, "po_no": reference})
                elif not reference_key:
                    unreadable.append(item)
                elif (
                    "po" in active_fields
                    and not row.get("_file_po_no")
                    and requested_po in reference_key
                    and reference_key not in reserved_refs
                    and reference_key.endswith(" add") == requested_po.endswith(" add")
                    and (
                        not wanted_style
                        or not (candidate_style := _fold(item.get("style_no")))
                        or _order_style_matches(wanted_style, candidate_style)
                    )
                ):
                    nearby.append({**item, "po_no": reference, "_wfx_po_no": reference})
            if exact or related_add:
                last = exact + related_add
                # Một PO gốc duy nhất đã đúng Qty thì vẫn thêm ngay, không để
                # các dòng ADD làm mất đường nhanh cũ hoặc tạo mơ hồ giả.
                needs_style = field == "po" and "style" in enabled and len(last) > 1
                if not needs_style and len(exact) == 1 and (
                    expected_qty is None
                    or _decimal_or_none(exact[0].get("dispatched_qty")) == expected_qty
                ):
                    last = exact
                    related_add = []
            elif nearby:
                last = nearby
            elif "po" in active_fields and unreadable:
                last = unreadable
                qty_fallback = True
                _write_log(
                    log,
                    (
                        f"[SALE ASN] Dòng {row.get('source_row')}: chưa đọc được "
                        f"Buyer Order Ref exact {row.get('po_no')} trong "
                        f"{raw_count} kết quả; tiếp tục đối chiếu Qty với "
                        "Dispatched Qty."
                    ),
                )
            else:
                last = []
            if (exact or related_add) and len(last) != raw_count:
                _write_log(
                    log,
                    (
                        f"[SALE ASN] Dòng {row.get('source_row')}: đã loại "
                        f"{raw_count - len(last)} kết quả PO gần đúng không "
                        f"khớp exact {row.get('po_no')}."
                    ),
                )
        _write_log(log, f"[SALE ASN] Dòng {row.get('source_row')}: {label} → {len(last)} kết quả.")
        if not last:
            # Mỗi lượt chỉ thêm điều kiện nên 0 kết quả không thể tăng lại.
            break
        if last is nearby:
            if field != enabled[-1]:
                continue
            chosen = _unique_dispatched_qty_subset(last, expected_qty)
            if chosen and len({_po_key(item["_wfx_po_no"]) for item in chosen}) == 1:
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: WFX trả PO {chosen[0]['po_no']} "
                    f"cho PO Excel {row.get('po_no')}, khớp Qty {_decimal_display(expected_qty)}.",
                )
                _add_selected_po_candidates(frame, row, chosen, log, final=final)
                return True, chosen, label
            return False, last, "nearby_po"
        two_valid_po_rows = field == "po" and len(last) == 2 and len(exact) + len(related_add) == 2
        styles = {_fold(item.get("style_no")) for item in last} - {""}
        style_needed = field == "po" and "style" in enabled and wanted_style and (
            len(styles) > 1
            or (styles and not any(_order_style_matches(wanted_style, style) for style in styles))
            or (two_valid_po_rows and _unique_dispatched_qty_subset(last, expected_qty) is None)
        )
        if two_valid_po_rows and expected_qty is None and not style_needed:
            return False, last, "qty_unavailable:thiếu Qty file để đối chiếu hai dòng PO"
        if style_needed and len(last) == 1:
            continue
        more_filters = field != enabled[-1] and (not two_valid_po_rows or style_needed)
        if row.get("_match_separate_group") and expected_qty is not None and not more_filters:
            group_matches = _match_separate_po_group(
                row, exact, expected_qty, searched_style="style" in active_fields,
            )
            if group_matches:
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: khớp {len(group_matches)} dòng "
                    "Excel với các dòng WFX cùng PO, Style và Qty; thêm cùng một lượt.",
                )
                _add_selected_po_candidates(
                    frame, row, group_matches, log, final=bool(row["_remaining_group_is_last"]),
                )
                return True, group_matches, label
        if group_quantities and expected_qty is not None and expected_qty > 0:
            if field == "po" and "style" in enabled and len(last) == 1:
                dispatched = _decimal_or_none(last[0].get("dispatched_qty"))
                if dispatched is not None and dispatched != expected_qty:
                    continue
            if not more_filters or field == "style":
                combined_matches = _combined_po_candidates(
                    row, last, expected_qty, searched_style="style" in active_fields,
                )
                if len(combined_matches) == 1:
                    combined = combined_matches[0]
                    members = combined["_combined_members"]
                    source_rows = ", ".join(str(source) for source in (row.get("source_row"), *members))
                    _write_log(
                        log,
                        f"[SALE ASN] Dòng {source_rows}: "
                        f"khớp một dòng WFX có Dispatched Qty {combined['dispatched_qty']}; thêm một lần.",
                    )
                    _add_selected_po_candidates(frame, row, [combined], log, final=final or combined["_combined_is_last"])
                    return True, [combined], label
                if combined_matches and not more_filters:
                    return False, combined_matches, "ambiguous"
        if len(last) > 1 and more_filters and field != "style":
            continue

        if len(last) >= 2:
            qty_subset = _unique_dispatched_qty_subset(exact or last, expected_qty)
            if qty_subset is None and related_add:
                qty_subset = _unique_dispatched_qty_subset(last, expected_qty)
            # Sau Style, chỉ bỏ qua Destination nếu Qty xác định đúng một dòng.
            if more_filters and len(qty_subset or ()) != 1:
                continue
            if qty_subset is not None and len(qty_subset) < len(last):
                last = qty_subset
                _write_log(
                    log,
                    (
                        f"[SALE ASN] Dòng {row.get('source_row')}: Qty file "
                        f"{_decimal_display(expected_qty)} chỉ khớp một tập "
                        f"{len(last)} dòng theo Dispatched Qty; tự chọn."
                    ),
                )
        if related_add and expected_qty is None:
            return False, last, "qty_unavailable:thiếu Qty file để chọn cả PO gốc và ADD"
        all_dispatched_qty = [
            _decimal_or_none(item.get("dispatched_qty")) for item in last
        ]
        if qty_fallback and (expected_qty is None or None in all_dispatched_qty):
            return False, last, "qty_unavailable:chưa đọc được Buyer Order Ref và thiếu Qty để đối chiếu"
        if expected_qty is not None and len(last) >= 2:
            if not all(value is not None for value in all_dispatched_qty):
                detail = (
                    f"có {len(last)} dòng nhưng WFX không cung cấp đủ "
                    "Dispatched Qty để đối chiếu Qty file"
                )
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: {detail}; chờ user xác nhận.",
                )
                return False, last, f"qty_unavailable:{detail}"
            if row.get("_separate_line") and all_dispatched_qty.count(expected_qty) > 1:
                return False, last, "ambiguous"
            total_dispatched_qty = sum(all_dispatched_qty, Decimal("0"))
            if abs(expected_qty - total_dispatched_qty) > Decimal("0.0001"):
                detail = (
                    f"có {len(last)} dòng, tổng Dispatched Qty "
                    f"{_decimal_display(total_dispatched_qty)} khác Qty file "
                    f"{_decimal_display(expected_qty)}"
                )
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: {detail}; chờ user xác nhận.",
                )
                return False, last, f"qty_mismatch:{detail}"
            _write_log(
                log,
                f"[SALE ASN] Dòng {row.get('source_row')}: tổng Dispatched Qty {_decimal_display(total_dispatched_qty)} khớp Qty file; tự thêm {len(last)} dòng.",
            )
        if expected_qty is not None and len(last) == 1:
            actual_qty = _decimal_or_none(last[0].get("dispatched_qty"))
            if actual_qty is not None:
                if abs(expected_qty - actual_qty) > Decimal("0.0001"):
                    raise RuntimeError(
                        "SALE_ASN_PO_QTY_MISMATCH:"
                        f"Dòng {row.get('source_row')} · file Qty "
                        f"{_decimal_display(expected_qty)} khác WFX "
                        f"{_decimal_display(actual_qty)}."
                    )
                _write_log(
                    log,
                    f"[SALE ASN] Dòng {row.get('source_row')}: Qty {_decimal_display(expected_qty)} khớp Dispatched Qty trước khi thêm PO.",
                )

        _add_selected_po_candidates(frame, row, last, log, final=final)
        return True, last, label
    reason = "not_found" if not last else "ambiguous"
    return False, last, reason
