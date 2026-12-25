"""Nhận diện và chờ frame của Sourcing ASN / GRN Pending / Tìm GRN."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any
from urllib.parse import urlsplit

from wfx_panel.automation._common import (
    Frame,
    Page,
    PlaywrightError,
    PlaywrightTimeoutError,
    _click,
    _document_changed,
    _mark_document,
    _result,
    _wait,
    _write_log,
    time,
)
from wfx_panel.automation.focus import activate_page
from wfx_panel.automation.modules import search_rmpo_list


def _fold(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def rmpo_receipt_refusal(order_no: str, status: object) -> dict[str, Any] | None:
    """Status RMPO nào không được bắt đầu nhập kho.

    ``Received`` đã nhập hết; ``Waiting…`` chưa được duyệt nên WFX chưa cho
    nhận hàng. ``Part Received`` vẫn nhập tiếp phần còn lại."""
    folded = _fold(status)
    if folded == "received":
        return _result(
            False,
            "GRN_ALREADY_RECEIVED",
            f"RMPO {order_no} đã nhập kho hết, không thể nhập thêm.",
        )
    if folded.startswith("waiting"):
        label = " ".join(str(status or "").split())
        return _result(
            False,
            "GRN_RMPO_WAITING",
            f"RMPO {order_no} đang ở trạng thái {label}, chưa nhập kho được.",
        )
    return None


def _resolve_rmpo(
    rmpo_xpath: str,
    rmpo_no: str,
    log: Callable[[str], None],
) -> tuple[str | None, str | None, dict[str, Any] | None]:
    result = search_rmpo_list(rmpo_xpath, "", rmpo_no, log)
    if not result.get("ok"):
        if result.get("code") == "RMPO_NO_RESULTS":
            return None, None, _result(
                False,
                "GRN_RMPO_NOT_FOUND",
                "Không tìm thấy RMPO để lấy Supplier.",
            )
        return None, None, result
    matching_rows = [
        row
        for row in result.get("rmpo_rows") or []
        if isinstance(row, dict)
        and _fold(rmpo_no) in _fold(row.get("order_no"))
    ]
    exact_rows = [
        row
        for row in matching_rows
        if _fold(row.get("order_no")) == _fold(rmpo_no)
    ]
    candidates = exact_rows or matching_rows
    if len(candidates) != 1:
        code = "GRN_RMPO_NOT_FOUND" if not candidates else "GRN_RMPO_AMBIGUOUS"
        message = (
            "Không tìm thấy RMPO phù hợp để lấy Supplier."
            if not candidates
            else "Có nhiều RMPO chứa số đã nhập; hãy nhập thêm ký tự để xác định đúng PO."
        )
        return None, None, _result(False, code, message)
    selected = candidates[0]
    canonical_rmpo = " ".join(str(selected.get("order_no") or "").split())
    supplier = " ".join(str(selected.get("supplier") or "").split())
    if not supplier:
        _write_log(
            log,
            "[GRN] Đã tìm thấy đúng RMPO nhưng chưa đọc được Supplier ở dòng đó.",
        )
        return None, None, _result(
            False,
            "GRN_RMPO_SUPPLIER_NOT_FOUND",
            f"Đã tìm thấy RMPO {canonical_rmpo}, nhưng chưa đọc được Supplier.",
        )
    refusal = rmpo_receipt_refusal(canonical_rmpo, selected.get("status"))
    if refusal is not None:
        return None, None, refusal
    _write_log(
        log,
        "[GRN] Đã xác định RMPO đầy đủ và Supplier từ kết quả duy nhất.",
    )
    return canonical_rmpo, supplier, None


def _context_frames(context: Any) -> list[Frame]:
    return [
        frame
        for page in reversed(context.pages)
        for frame in reversed(page.frames)
    ]


def _frame_has_context(frame: Frame, selectors: Sequence[str]) -> bool:
    try:
        return all(frame.locator(selector).count() for selector in selectors)
    except PlaywrightError:
        return False


def _snapshot_context(
    context: Any,
    prefix: str,
) -> tuple[set[int], dict[int, tuple[Frame | None, str]]]:
    page_ids = {id(page) for page in context.pages}
    snapshots: dict[int, tuple[Frame | None, str]] = {}
    for page_index, page in enumerate(context.pages):
        for frame_index, frame in enumerate(page.frames):
            snapshots[id(frame)] = _mark_document(
                frame,
                f"{prefix}-{page_index}-{frame_index}",
            )
    return page_ids, snapshots


def _wait_new_context_frame(
    context: Any,
    page_ids: set[int],
    snapshots: dict[int, tuple[Frame | None, str]],
    selectors: Sequence[str],
    *,
    timeout_s: float = 40,
    failure: str = "WFX chưa mở đúng màn hình sau khi click menu.",
) -> Frame:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for frame in _context_frames(context):
            if not _frame_has_context(frame, selectors):
                continue
            snapshot = snapshots.get(id(frame))
            if (
                id(frame.page) not in page_ids
                or snapshot is None
                or _document_changed(frame, snapshot)
            ):
                return frame
        frames = _context_frames(context)
        _wait(frames[0] if frames else context.pages[0], 150)
    raise PlaywrightTimeoutError(failure)


def _describe_open_frames(
    context: Any,
    page_ids: set[int],
    snapshots: dict[int, tuple[Frame | None, str]],
    selector: str,
) -> str:
    """Tên trang của các frame đã đổi, để log nói được WFX đang mở gì.

    Chỉ ghi tên file ``.aspx``: phần còn lại của URL mang mã chứng từ.
    """
    parts: list[str] = []
    for frame in _context_frames(context):
        name = urlsplit(str(frame.url or "")).path.rsplit("/", 1)[-1]
        if not name.casefold().endswith(".aspx"):
            continue
        snapshot = snapshots.get(id(frame))
        changed = (
            id(frame.page) not in page_ids
            or snapshot is None
            or _document_changed(frame, snapshot)
        )
        has_section = _frame_has_context(frame, (selector,))
        if changed or has_section:
            parts.append(
                f"{name}({'mới' if changed else 'cũ'}"
                f"{', có bảng' if has_section else ''})"
            )
    return ", ".join(parts[:12]) or "không có màn nào thay đổi"


def _find_context_frame(
    context: Any,
    selectors: Sequence[str],
    *,
    timeout_s: float = 15,
) -> Frame:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for frame in _context_frames(context):
            if _frame_has_context(frame, selectors):
                return frame
        frames = _context_frames(context)
        _wait(frames[0] if frames else context.pages[0], 150)
    raise PlaywrightTimeoutError("Không tìm thấy màn hình WFX đang thao tác.")


def _open_menu_form(
    context: Any,
    page: Page,
    xpath: str,
    selectors: Sequence[str],
    label: str,
    log: Callable[[str], None],
) -> Frame:
    page_ids, snapshots = _snapshot_context(context, f"grn-{label}")
    target = page.locator(f"xpath={xpath}")
    target.wait_for(state="attached", timeout=8_000)
    _write_log(log, f"[GRN] Đang mở {label}...")
    _click(target)
    frame = _wait_new_context_frame(
        context,
        page_ids,
        snapshots,
        selectors,
        timeout_s=45,
    )
    try:
        activate_page(frame.page)
    except PlaywrightError:
        pass
    return frame
