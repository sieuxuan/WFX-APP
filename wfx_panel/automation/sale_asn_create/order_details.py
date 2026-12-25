"""Điền các cột Order Details và giữ grid đồng bộ với file."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from typing import Any

from playwright.sync_api import Locator

from wfx_panel.automation._common import (
    Frame,
    PlaywrightError,
    PlaywrightTimeoutError,
    _domain_error_code,
    _first_line,
    _result,
    _wait,
    _write_log,
    sync_playwright,
    time,
)
from wfx_panel.automation.modules import _active_wfx_page
from wfx_panel.automation.sale_asn_create.constants import (
    ADD_ORDER_XPATH,
    ORDER_FIELD_COLUMNS,
    ORDER_GRID_SELECTOR,
    ORDER_GRID_SYNC_TIMEOUT_SECONDS,
    PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
    PO_POPUP_SELECTOR,
    SALE_ASN_PO_SEARCH_FIELDS,
)
from wfx_panel.automation.sale_asn_create.errors import (
    _filling_cell,
    _POSelectionRequired,
    _row_label,
)
from wfx_panel.automation.sale_asn_create.form import _frame_with_selector
from wfx_panel.automation.sale_asn_create.line_mapping import (
    _combined_line_owners,
    _line_group,
    _order_style_matches,
    _selection_row_ids,
    _separate_line_groups,
)
from wfx_panel.automation.sale_asn_create.po import (
    _auto_add_po_with_frame_retry,
    _click_dom_action,
    _po_search_row,
    _unique_dispatched_qty_subset,
)
from wfx_panel.automation.sale_asn_create.progress import _emit_stage_progress
from wfx_panel.automation.sale_asn_create.values import (
    _date_for_wfx,
    _decimal_display,
    _decimal_or_none,
    _fold,
    _number_for_wfx,
    _po_key,
    _table_value_matches,
)

_MARK_ORDER_GRID_CELL_JS = r"""spec => {
    const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
    const fold = value => clean(value).toLocaleLowerCase('en')
        .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
        .replace(/[^a-z0-9]+/g, ' ').trim();
    const poKey = value => fold(clean(value).replace(/^po ([0-9]+(?: *- *add| +add)?)$/i, '$1'));
    const table = document.querySelector(spec.table);
    if (!table) return {ok: false, reason: 'order-grid-not-found'};
    const cellText = cell => clean(
        cell?.querySelector('.clsGridLabelContent, span')?.getAttribute('title')
        || cell?.getAttribute('title')
        || cell?.textContent
    );
    const matchesStyle = (wantedStyle, actualStyle) => {
        if (!wantedStyle || !actualStyle) return false;
        if (wantedStyle === actualStyle) return true;
        return (` ${actualStyle} `).includes(` ${wantedStyle} `)
            || (` ${wantedStyle} `).includes(` ${actualStyle} `);
    };
    const wanted = poKey(spec.po_no);
    const wantedStyle = fold(spec.style_no);
    const rowMatchesStyle = row => matchesStyle(wantedStyle, fold(cellText(row.querySelector(
        'td#colStyle, td#colStyleNo, td#colBuyerStyleRef, td[id*="Style"]'
    ))));
    const rows = [...table.querySelectorAll('tr.trContent')]
        .filter(row => !spec.require_style || rowMatchesStyle(row));
    const rowPoKey = row => poKey(cellText(row.querySelector('#colOrderRefNum')));
    let poCandidates = rows.filter(row =>
        rowPoKey(row) === wanted
    );
    if (!poCandidates.length && spec.allow_add && !wanted.endsWith(' add')) {
        poCandidates = rows.filter(row =>
            rowPoKey(row) === `${wanted} add`
        );
    }
    let candidates = !spec.require_style && poCandidates.length > 1 && wantedStyle
        ? poCandidates.filter(rowMatchesStyle)
        : poCandidates;
    if (spec.row_id) candidates = candidates.filter(row => row.id === spec.row_id);
    if (spec.first_match && candidates.length > 1) {
        candidates = candidates.slice(0, 1);
    }
    if (candidates.length !== 1) {
        return {ok: false, reason: 'row-ambiguous', count: candidates.length};
    }
    const cell = [...candidates[0].children]
        .find(item => item.id === spec.column_id);
    if (!cell) return {ok: false, reason: 'cell-not-found'};
    document.querySelectorAll('[data-wfx-sale-asn-target]').forEach(item =>
        item.removeAttribute('data-wfx-sale-asn-target'));
    cell.setAttribute('data-wfx-sale-asn-target', '1');
    return {ok: true, row_id: candidates[0].id, column_id: cell.id};
}"""


_ORDER_CONTAINER_SEAL_LABEL = "Container/ Seal no"
_ORDER_COLUMN_BY_HEADER_JS = r"""(table, label) => {
    const gridId = table.id.replace(/_tblGridContent$/, '');
    const header = document.getElementById(gridId + '_trHeader');
    if (!header) return '';
    const prefix = gridId + '_tblGridHeader_trHeader_td_';
    const key = value => String(value || '').toLowerCase().replace(/[^a-z0-9]/g, '');
    const wanted = key(label);
    const matches = [...header.cells].filter(cell =>
        cell.id.startsWith(prefix) &&
        (key(cell.title) === wanted || key(cell.textContent) === wanted)
    );
    return matches.length === 1 ? matches[0].id.slice(prefix.length) : '';
}"""


_READ_ORDER_DETAILS_JS = r"""spec => {
    const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
    const strip = value => String(value || '').trim();
    const table = document.querySelector(spec.table);
    if (!table) return [];
    const columnForHeader = """ + _ORDER_COLUMN_BY_HEADER_JS + r""";
    const containerColumn = spec.container_seal_label
        ? columnForHeader(table, spec.container_seal_label) : '';
    const readCell = (cell, normalize = clean) => {
        if (!cell) return '';
        const editor = cell.querySelector(
            'input:not([type="hidden"]), textarea, [contenteditable="true"]'
        );
        if (editor) return normalize(editor.value || editor.textContent);
        const label = cell.querySelector(
            '.lblEditable, .lblEditDatePicker, .clsGridLabelContent, span'
        );
        return normalize(
            label?.getAttribute('title') || label?.textContent || cell.textContent
        );
    };
    return [...table.querySelectorAll('tr.trContent')].map(row => {
        const output = {
            po_no: readCell(row.querySelector('td#colOrderRefNum')),
        };
        if (spec.line_details) Object.assign(output, {
            row_id: row.id,
            style_no: readCell(row.querySelector('td#colStyle, td#colStyleNo, td#colBuyerStyleRef, td[id*="Style"]')),
            qty: readCell(row.querySelector('td#colTotalShippingQty')),
            oc_no: readCell(row.querySelector('td#colProformaInvoiceNum')),
        });
        Object.entries(spec.columns || {}).forEach(([key, columnId]) => {
            output[key] = readCell(
                [...row.children].find(cell => cell.id === columnId)
            );
        });
        if (containerColumn) {
            output.container_seal_no = readCell(
                [...row.children].find(cell => cell.id === containerColumn), strip
            );
        }
        return output;
    }).filter(row => row.po_no);
}"""


_MARK_CARGO_READY_DATE_CELL_JS = r"""cell => {
    const row = cell.closest('tr.trContent');
    if (!row || !cell.isConnected) return {ok: false, reason: 'cell-not-found'};
    const read = selector => {
        const target = row.querySelector(selector);
        return String(target?.querySelector('.clsGridLabelContent, span')
            ?.getAttribute('title') || target?.getAttribute('title')
            || target?.textContent || '').trim();
    };
    document.querySelectorAll('[data-wfx-sale-asn-target]').forEach(item =>
        item.removeAttribute('data-wfx-sale-asn-target'));
    cell.setAttribute('data-wfx-sale-asn-target', '1');
    return {
        ok: true,
        row_id: row.id,
        po_no: read('td#colOrderRefNum'),
        style_no: read('td#colStyle, td#colStyleNo, td#colBuyerStyleRef, td[id*="Style"]'),
    };
}"""


_READ_TABLE_CELL_JS = """cell => {
    const editor = cell.querySelector(
        'input:not([type="hidden"]), textarea, [contenteditable="true"]'
    );
    if (editor) return editor.value || editor.textContent || '';
    const label = cell.querySelector('.lblEditable, .lblEditDatePicker, .clsGridLabelContent');
    return label?.getAttribute('title') || label?.textContent || cell.textContent || '';
}"""

_ORDER_FIELD_LABELS = {
    "carton": "Carton", "nw": "NW", "gw": "GW", "cbm": "CBM",
    "fob_price": "FOB Price", "service_price": "Service Price",
    "container_seal_no": _ORDER_CONTAINER_SEAL_LABEL,
}


ORDER_CELL_EDITOR_WAIT_SECONDS = 2.0
ORDER_TABLE_VISIBLE_SECONDS = 15.0


def _edit_marked_table_cell(
    frame: Frame, value: str, *, exact_text: bool = False
) -> str:
    target = frame.locator("[data-wfx-sale-asn-target='1']").first
    target.scroll_into_view_if_needed(timeout=3_000)
    editor = target.locator(
        "input:not([type='hidden']), textarea, [contenteditable='true']"
    ).first
    if not editor.count():
        action = target.locator(
            ".lblEditable, .lblEditDatePicker, [contenteditable='true']"
        ).first
        # Ngay sau Copy Below hoặc lượt ghi trước, WFX vẽ lại ô: có lúc ô chưa
        # có nhãn sửa. Chỉ kết luận "không cho sửa" khi vẫn vậy sau 2 giây.
        deadline = time.monotonic() + ORDER_CELL_EDITOR_WAIT_SECONDS
        while not action.count() and not editor.count():
            if time.monotonic() >= deadline:
                raise RuntimeError("SALE_ASN_FIELD_NOT_EDITABLE:editor-not-found")
            _wait(frame, 120)
        if not editor.count():
            action.click(timeout=3_000)
        editor = target.locator(
            "input:not([type='hidden']), textarea, [contenteditable='true']"
        ).first
    editor.wait_for(state="visible", timeout=3_000)
    editor.fill(value, timeout=3_000)
    editor.press("Tab", timeout=3_000)

    deadline = time.monotonic() + 3
    actual = ""
    while time.monotonic() < deadline:
        actual = str(target.evaluate(_READ_TABLE_CELL_JS) or "").strip()
        if (value == actual if exact_text else _table_value_matches(value, actual)):
            return actual
        _wait(frame, 120)
    raise RuntimeError(f"SALE_ASN_FIELD_VALUE_NOT_CONFIRMED:{actual}")


ORDER_CELL_EDIT_ATTEMPTS = 3


def _set_order_grid_cell(
    frame: Frame,
    po_no: str,
    style_no: str,
    column_id: str,
    value: str,
    *,
    allow_add: bool = False,
    first_match: bool = False,
    require_style: bool = False,
    row_id: str = "",
    exact_text: bool = False,
) -> None:
    # Ngay sau OK của PO cuối, WFX có thể vẽ lại bảng và làm mất dấu ô vừa chọn;
    # ô cũ khi đó chờ hết 3 giây rồi hỏng cả lượt. Tìm lại đúng ô rồi ghi lại cùng
    # một giá trị là an toàn vì chưa có thao tác Save nào.
    for attempt in range(1, ORDER_CELL_EDIT_ATTEMPTS + 1):
        marked = frame.evaluate(
            _MARK_ORDER_GRID_CELL_JS,
            {
                "table": ORDER_GRID_SELECTOR,
                "po_no": po_no,
                "style_no": style_no,
                "column_id": column_id,
                **({"allow_add": True} if allow_add else {}),
                **({"first_match": True} if first_match else {}),
                **({"require_style": True} if require_style else {}),
                **({"row_id": row_id} if row_id else {}),
            },
        )
        if not marked.get("ok"):
            reason = marked.get("reason")
            if reason == "row-ambiguous" and marked.get("count") == 0:
                reason = "row-not-found"
            raise RuntimeError(f"SALE_ASN_TABLE_MAPPING_FAILED:{reason}")
        try:
            _edit_marked_table_cell(frame, value, exact_text=exact_text)
            return
        except PlaywrightTimeoutError:
            if attempt == ORDER_CELL_EDIT_ATTEMPTS:
                raise
            _wait(frame, 500)


def _order_row_identity(row: dict) -> tuple[str, str]:
    return _po_key(row.get("po_no")), _fold(row.get("style_no"))


def _order_row_is_present(
    row: dict,
    present: set[str | tuple[str, str]],
) -> bool:
    po_key, style_key = _order_row_identity(row)
    if (po_key, style_key) in present or (not row.get("_require_style") and po_key in present):
        return True
    if not style_key:
        return any(
            isinstance(item, tuple) and item[0] == po_key
            for item in present
        )
    return any(
        isinstance(item, tuple)
        and item[0] == po_key
        and _order_style_matches(style_key, item[1])
        for item in present
    )


def _missing_order_rows(
    rows: Sequence[dict],
    present: set[str | tuple[str, str]],
) -> list[dict]:
    separate_pos = {_po_key(row.get("po_no")) for row in rows}
    return [
        dict(row)
        for row in rows
        if (po_key := _po_key(row.get("po_no")))
        and not _order_row_is_present(row, present)
        and not (
            not po_key.endswith(" add")
            and f"{po_key} add" not in separate_pos
            and _order_row_is_present(
                {**row, "po_no": f"{row.get('po_no')} ADD"}, present,
            )
        )
    ]


def _wait_order_grid(
    frame: Frame,
    rows: Sequence[dict],
    timeout_s: float = ORDER_GRID_SYNC_TIMEOUT_SECONDS,
    *,
    allow_incomplete: bool = False,
) -> set[tuple[str, str]]:
    table = frame.locator(ORDER_GRID_SELECTOR).first
    # Log thật: bấm Tiếp tục ngay sau một lượt lỗi, WFX còn đang vẽ lại bảng nên
    # chờ 3 giây là hụt; bấm lại lần nữa thì chạy hết. Bảng có sẵn thì không tốn
    # thêm thời gian nào.
    table.wait_for(
        state="visible",
        timeout=int(max(timeout_s, ORDER_TABLE_VISIBLE_SECONDS) * 1_000),
    )
    expected = [dict(row) for row in rows if _po_key(row.get("po_no"))]
    deadline = time.monotonic() + timeout_s
    present: set[tuple[str, str]] = set()
    while time.monotonic() < deadline:
        try:
            present = {
                _order_row_identity(item)
                for item in (
                    table.evaluate(
                        """root => [...root.querySelectorAll('tr.trContent')]
                            .map(row => {
                                const read = cell => String(
                                    cell?.querySelector('.clsGridLabelContent, span')
                                        ?.getAttribute('title')
                                    || cell?.getAttribute('title')
                                    || cell?.textContent || ''
                                ).trim();
                                return {
                                    po_no: read(row.querySelector('#colOrderRefNum')),
                                    style_no: read(row.querySelector(
                                        'td#colStyle, td#colStyleNo, '
                                        + 'td#colBuyerStyleRef, td[id*="Style"]'
                                    )),
                                };
                            })"""
                    )
                    or []
                )
                if _po_key(item.get("po_no"))
            }
        except PlaywrightError:
            # Grid WFX có thể thay tbody khi request Add Order hoàn tất. Locator
            # vẫn resolve lại được ở vòng poll kế tiếp.
            present = set()
        if expected and not _missing_order_rows(expected, present):
            return present
        _wait(frame, 120)
    if allow_incomplete:
        return present
    raise RuntimeError("SALE_ASN_ORDER_GRID_NOT_READY")


def _ensure_po_popup_for_next_row(
    context: Any,
    added_rows: Sequence[dict],
    log: Callable[[str], None],
    *,
    main_frame: Frame | None = None,
) -> Frame:
    """Giữ flow chạy tiếp nếu WFX tự đóng popup sau Add & Continue."""

    try:
        _popup_page, popup_frame = _frame_with_selector(
            context,
            PO_POPUP_SELECTOR,
            timeout_s=2,
        )
        return popup_frame
    except PlaywrightTimeoutError:
        pass

    if main_frame is None:
        _main_page, main_frame = _frame_with_selector(
            context, "#sectionOrderDetails", timeout_s=PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
        )
    # Chỉ mở lại sau khi các dòng vừa chọn đã thật sự vào grid; nếu request WFX
    # còn chạy thì bước chờ này ngăn click Add chồng lên postback cũ.
    _write_log(
        log,
        "[SALE ASN] Add & Continue đang được WFX ghi nhận; "
        "đang chờ Order Details cập nhật...",
    )
    if added_rows:
        _wait_order_grid(main_frame, added_rows, timeout_s=ORDER_GRID_SYNC_TIMEOUT_SECONDS)
    add = main_frame.locator(f"xpath={ADD_ORDER_XPATH}").first
    _click_dom_action(add)
    _popup_page, popup_frame = _frame_with_selector(
        context,
        PO_POPUP_SELECTOR,
        timeout_s=PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
    )
    _write_log(
        log,
        (
            "[SALE ASN] WFX đã đóng popup sau Add & Continue; đã xác nhận "
            f"{len(added_rows)} dòng và đã mở lại Add Order Details."
        ),
    )
    return popup_frame


def _ensure_order_grid_rows(
    context: Any,
    main_frame: Frame,
    rows: Sequence[dict],
    log: Callable[[str], None],
    search_fields: Sequence[str] = SALE_ASN_PO_SEARCH_FIELDS,
) -> Frame:
    """Xác nhận PO đã vào grid và phục hồi đúng các dòng bị rơi khi đóng popup."""

    _write_log(
        log,
        "[SALE ASN] Đang chờ WFX xác nhận các PO trong Order Details...",
    )
    present = _wait_order_grid(
        main_frame,
        rows,
        timeout_s=ORDER_GRID_SYNC_TIMEOUT_SECONDS,
        allow_incomplete=True,
    )
    missing = _missing_order_rows(rows, present)
    if not missing:
        return main_frame

    _write_log(
        log,
        (
            f"[SALE ASN] Order Details còn thiếu {len(missing)} PO sau khi đóng "
            "Add Order Details; đang thêm lại đúng các PO còn thiếu."
        ),
    )
    try:
        _popup_page, popup_frame = _frame_with_selector(
            context,
            PO_POPUP_SELECTOR,
            timeout_s=0.8,
        )
    except PlaywrightTimeoutError:
        add = main_frame.locator(f"xpath={ADD_ORDER_XPATH}").first
        _click_dom_action(add)
        _popup_page, popup_frame = _frame_with_selector(
            context,
            PO_POPUP_SELECTOR,
            timeout_s=PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
        )

    for index, row in enumerate(missing):
        final = index == len(missing) - 1
        added, candidates, reason, popup_frame = _auto_add_po_with_frame_retry(
            context,
            popup_frame,
            _po_search_row(row, rows),
            log,
            final=final,
            search_fields=search_fields,
        )
        if not added:
            # Popup vẫn đang mở và đang chờ user chọn dòng. Trả đúng trạng thái
            # chờ thay vì lỗi kỹ thuật; lượt Tiếp tục sẽ tự dò lại PO còn thiếu.
            raise _POSelectionRequired(row, candidates, reason, final=final)

    _main_page, refreshed_frame = _frame_with_selector(
        context,
        "#sectionOrderDetails",
        timeout_s=PO_POPUP_RECOVERY_TIMEOUT_SECONDS,
    )
    present = _wait_order_grid(
        refreshed_frame,
        rows,
        timeout_s=ORDER_GRID_SYNC_TIMEOUT_SECONDS,
        allow_incomplete=True,
    )
    if missing := _missing_order_rows(rows, present):
        raise RuntimeError(
            "SALE_ASN_ORDER_ROWS_NOT_FOUND:" + ", ".join(_row_label(row) for row in missing[:10])
        )
    _write_log(log, "[SALE ASN] Đã xác nhận đủ PO trong Order Details.")
    return refreshed_frame


def _combined_order_rows(rows: Sequence[dict], bindings: dict) -> Sequence[dict]:
    """Chuẩn bị một dòng Order Details cho mỗi dòng tổng WFX đã thêm."""
    owners = _combined_line_owners(bindings)
    if not owners:
        return rows
    members_by_owner: dict[int, list[dict]] = {}
    for row in rows:
        if (owner := owners.get(row.get("source_row"))) is not None:
            members_by_owner.setdefault(owner, []).append(row)
    result = []
    for row in rows:
        source_row = row.get("source_row")
        if source_row in owners:
            continue
        if not (members := members_by_owner.get(source_row)):
            result.append(row)
            continue
        combined = {**row, "_combined_order_line": True}
        parts = [row, *members]
        for field in ("qty", "carton", "nw", "gw", "cbm"):
            values = [
                value for item in parts
                if (value := _decimal_or_none(item.get(field))) is not None
            ]
            combined[field] = _decimal_display(sum(values)) if values else ""
        for field in ("fob_price", "service_price", "cargo_ready_date", "container_seal_no"):
            values = {item[field] for item in parts if item.get(field)}
            combined[field] = next(iter(values)) if len(values) == 1 else ""
            if field == "cargo_ready_date" and len(values) > 1:
                combined["_skip_cargo_ready_date"] = True
        result.append(combined)
    return result


def _matching_order_lines(
    row: dict, records: Sequence[dict], separate_pos: set[str],
) -> list[dict]:
    wanted_po, wanted_style = _line_group(row)
    po_keys = {wanted_po}
    add_key = f"{wanted_po} add"
    if add_key not in separate_pos:
        po_keys.add(add_key)
    return [
        record for record in records
        if record.get("row_id") and _po_key(record.get("po_no")) in po_keys
        and (not wanted_style or _order_style_matches(wanted_style, _fold(record.get("style_no"))))
    ]


def _resolve_separate_order_lines(
    frame: Frame, rows: Sequence[dict], bindings: dict
) -> tuple[Sequence[dict], dict]:
    """Gắn các dòng Excel với OC đã chọn hoặc với Qty trên form đang mở."""
    repeated_groups = _separate_line_groups(rows)
    if not repeated_groups:
        return rows, {}
    records = (
        frame.evaluate(
            _READ_ORDER_DETAILS_JS,
            {
                "table": ORDER_GRID_SELECTOR,
                "columns": ORDER_FIELD_COLUMNS,
                "line_details": True,
            },
        )
        or []
    )
    separate_pos = {_po_key(row.get("po_no")) for row in rows}
    source_groups = defaultdict(list)
    for row in rows:
        if _line_group(row) in repeated_groups:
            source_groups[_line_group(row)].append(row)
    for parts in source_groups.values():
        if any(part.get("source_row") in bindings for part in parts):
            continue
        first, *members = parts
        matches = _matching_order_lines(first, records, separate_pos)
        quantities = [_decimal_or_none(part.get("qty")) for part in parts]
        if (
            len(matches) == 1 and all(qty is not None and qty > 0 for qty in quantities)
            and sum(quantities) == _decimal_or_none(matches[0].get("qty"))
        ):
            owner = first["source_row"]
            bindings[owner] = {"targets": matches}
            for member in members:
                bindings[member["source_row"]] = {"combined_into": owner}

    rows = _combined_order_rows(rows, bindings)
    groups = _separate_line_groups(rows)
    targets: dict[int, list[dict]] = {}
    used: set[str] = set()
    for row in rows:
        if _line_group(row) not in groups and not row.get("_combined_order_line"):
            continue
        source_row = int(row["source_row"])
        matches = [
            record for record in _matching_order_lines(row, records, separate_pos)
            if str(record["row_id"]) not in used
        ]
        binding = bindings.get(source_row) or {}
        chosen_ids = {
            row_id
            for candidate in binding.get("candidates", ())
            for row_id in _selection_row_ids(candidate)
        }
        stored_ids = {str(target["row_id"]) for target in binding.get("targets", ())}
        chosen_quantities = [
            _decimal_or_none(item.get("qty")) for item in matches if str(item["row_id"]) in chosen_ids
        ]
        expected = _decimal_or_none(row.get("qty"))
        known_ids = (
            chosen_ids
            if chosen_ids
            and chosen_ids.issubset({str(item["row_id"]) for item in matches})
            and all(qty is not None for qty in chosen_quantities)
            and sum(chosen_quantities) == expected
            else stored_ids
        )
        refs = set(binding.get("oc_refs") or ())
        if known_ids:
            chosen = [item for item in matches if str(item["row_id"]) in known_ids]
            if {str(item["row_id"]) for item in chosen} != known_ids:
                chosen = []
        elif refs:
            chosen = [item for item in matches if _fold(item.get("oc_no")) in refs]
            if {_fold(item.get("oc_no")) for item in chosen} != refs:
                chosen = []
        else:
            candidates = [
                {**item, "dispatched_qty": item.get("qty")} for item in matches
            ]
            chosen = _unique_dispatched_qty_subset(
                candidates, _decimal_or_none(row.get("qty"))
            )
            if chosen is None and row.get("fob_price"):
                priced = [
                    item
                    for item in candidates
                    if _table_value_matches(
                        str(row["fob_price"]), str(item.get("fob_price") or "")
                    )
                ]
                chosen = _unique_dispatched_qty_subset(
                    priced, _decimal_or_none(row.get("qty"))
                )
        quantities = [_decimal_or_none(item.get("qty")) for item in chosen or ()]
        if (
            not chosen
            or expected is None
            or any(value is None for value in quantities)
            or sum(quantities) != expected
        ):
            raise RuntimeError(
                f"SALE_ASN_TABLE_MAPPING_FAILED:Dòng {source_row} · {row.get('po_no')} + {row.get('style_no')}: "
                "chưa xác định được các dòng WFX riêng có tổng Qty khớp; không ghi đè lên dòng màu khác."
            )
        targets[source_row] = chosen
        used.update(str(item["row_id"]) for item in chosen)
    for source_row, chosen in targets.items():
        bindings.setdefault(source_row, {})["targets"] = chosen
    return rows, targets


def _set_cargo_ready_date(frame: Frame, cell: Locator, value: str) -> None:
    """Ghi ngày vào đúng ô; bảng vẽ lại giữa chừng thì đánh dấu lại ô đó."""
    row_id = None
    for attempt in range(1, ORDER_CELL_EDIT_ATTEMPTS + 1):
        if _table_value_matches(value, cell.evaluate(_READ_TABLE_CELL_JS)):
            return
        marked = cell.evaluate(_MARK_CARGO_READY_DATE_CELL_JS)
        if not marked.get("ok"):
            raise RuntimeError(f"SALE_ASN_TABLE_MAPPING_FAILED:{marked.get('reason')}")
        if row_id is not None and marked.get("row_id") != row_id:
            # Ô được chỉ bằng thứ tự dòng: thứ tự đổi thì không được ghi tiếp.
            raise RuntimeError("SALE_ASN_TABLE_MAPPING_FAILED:row-not-found")
        row_id = marked.get("row_id")
        try:
            _edit_marked_table_cell(frame, value)
            return
        except PlaywrightTimeoutError:
            if attempt == ORDER_CELL_EDIT_ATTEMPTS:
                raise
            _wait(frame, 500)


def _copy_cargo_ready_date(frame: Frame, cells: Locator, value: str, count: int) -> Sequence[int]:
    """Trả về chỉ số các ô còn cần điền sau khi thử Copy Below."""
    all_rows = range(count)
    first = cells.first
    copy_below = first.locator("a#imgCopyBelowFFDate1:visible:not([aria-disabled='true'])")
    if not copy_below.count():
        return all_rows
    marked = first.evaluate(_MARK_CARGO_READY_DATE_CELL_JS)
    if not marked.get("ok"):
        return all_rows
    with _filling_cell(marked, "Cargo Ready Date"):
        _set_cargo_ready_date(frame, first, value)
    if not copy_below.count():
        return all_rows
    _click_dom_action(copy_below)

    # WFX cập nhật đồng bộ và chỉ copy vào các dòng ParentRow.
    actual = cells.evaluate_all(f"cells => cells.map({_READ_TABLE_CELL_JS})")
    if len(actual) != count:
        raise RuntimeError("SALE_ASN_TABLE_MAPPING_FAILED:cargo-ready-date-cell-not-found")
    return [index for index, date in enumerate(actual) if not _table_value_matches(value, date)]


def _fill_order_cargo_ready_dates(
    frame: Frame,
    rows: Sequence[dict],
    log: Callable[[str], None],
    *,
    line_targets: dict | None = None,
) -> None:
    dates = [
        (_po_key(row.get("po_no")), _fold(row.get("style_no")), _date_for_wfx(value))
        for row in rows
        if (value := str(row.get("cargo_ready_date") or "").strip())
    ]
    if not dates:
        return
    default_date = dates[0][2]
    dates_by_target = {
        str(target["row_id"]): _date_for_wfx(str(row["cargo_ready_date"]))
        for row in rows if row.get("cargo_ready_date")
        for target in (line_targets or {}).get(int(row.get("source_row") or 0), ())
    }
    skipped_targets = {
        str(target["row_id"])
        for row in rows if row.get("_skip_cargo_ready_date")
        for target in (line_targets or {}).get(int(row["source_row"]), ())
    }
    grid_rows = frame.locator(f"{ORDER_GRID_SELECTOR} tr.trContent")
    cells = grid_rows.locator(f"td#{ORDER_FIELD_COLUMNS['cargo_ready_date']}")
    count = grid_rows.count()
    if not count or cells.count() != count:
        raise RuntimeError("SALE_ASN_TABLE_MAPPING_FAILED:cargo-ready-date-cell-not-found")
    indexes: Sequence[int] = range(count)
    if count > 1 and not skipped_targets and all(date == default_date for _, _, date in dates):
        indexes = _copy_cargo_ready_date(frame, cells, default_date, count)
    for index in indexes:
        cell = cells.nth(index)
        marked = cell.evaluate(_MARK_CARGO_READY_DATE_CELL_JS)
        if not marked.get("ok"):
            raise RuntimeError(f"SALE_ASN_TABLE_MAPPING_FAILED:{marked.get('reason')}")
        po_key = _po_key(marked.get("po_no"))
        style_key = _fold(marked.get("style_no"))
        if str(marked.get("row_id") or "") in skipped_targets:
            continue
        if (specific := dates_by_target.get(str(marked.get("row_id") or ""))):
            with _filling_cell(marked, "Cargo Ready Date"):
                _set_cargo_ready_date(frame, cell, specific)
            continue
        matches = [item for item in dates if item[0] == po_key]
        if not matches:
            # PO hậu tố ADD kế thừa ngày của PO gốc nếu file không ghi ngày riêng.
            matches = [item for item in dates if item[0] == po_key.removesuffix(" add")]
        if rows and rows[0].get("_require_style"):
            matches = [item for item in matches if _order_style_matches(item[1], style_key)]
        elif len(matches) > 1 and style_key:
            matches = [item for item in matches if not item[1] or _order_style_matches(item[1], style_key)]
        specific_dates = {item[2] for item in matches}
        with _filling_cell(marked, "Cargo Ready Date"):
            if len(specific_dates) > 1:
                raise RuntimeError("SALE_ASN_TABLE_MAPPING_FAILED:cargo-ready-date-ambiguous")
            value = next(iter(specific_dates), default_date)
            _set_cargo_ready_date(frame, cell, value)
    if skipped_targets:
        _write_log(
            log,
            f"[SALE ASN] Đã điền Cargo Ready Date cho {count - len(skipped_targets)} dòng Order Details; "
            "giữ ngày trên các dòng tổng có ngày Excel khác nhau.",
        )
    else:
        _write_log(log, f"[SALE ASN] Đã điền Cargo Ready Date cho toàn bộ {count} dòng Order Details.")


def _fill_order_details(
    frame: Frame,
    rows: Sequence[dict],
    log: Callable[[str], None],
    progress: Callable[..., None] | None = None,
    *,
    line_bindings: dict | None = None,
) -> None:
    separate_pos = {_po_key(row.get("po_no")) for row in rows}
    bindings = line_bindings if line_bindings is not None else {}
    combined_rows, targets = _resolve_separate_order_lines(frame, rows, bindings)
    source_rows = {row.get("source_row"): row for row in rows}
    combined_parts = defaultdict(list)
    owners = _combined_line_owners(bindings)
    for row in rows:
        if (owner := owners.get(row.get("source_row"))) is not None:
            combined_parts[owner].append(row)
    fill_rows = []
    for row in combined_rows:
        if not row.get("_combined_order_line"):
            fill_rows.append(row)
            continue
        source_row = int(row["source_row"])
        chosen = targets[source_row]
        if len(chosen) == 1:
            fill_rows.append(row)
            continue
        # Một checkbox có thể bung thành các dòng riêng sau khi thêm vào WFX.
        # Ghi riêng khi xác định được đích theo Qty của mỗi dòng Excel.
        parts = [source_rows[source_row], *combined_parts[source_row]]
        candidates = [{**item, "dispatched_qty": item.get("qty")} for item in chosen]
        split_targets: dict[int, list[dict]] = {}
        for part in parts:
            chosen_part = _unique_dispatched_qty_subset(candidates, _decimal_or_none(part.get("qty")))
            if not chosen_part:
                split_targets = {}
                break
            split_targets[part["source_row"]] = chosen_part
            used_ids = {item["row_id"] for item in chosen_part}
            candidates = [item for item in candidates if item["row_id"] not in used_ids]
        if split_targets:
            targets.update(split_targets)
            fill_rows.extend(parts)
            continue
        # WFX tách theo shipment line chứ không theo màu (log thật: 3 dòng màu,
        # 2 dòng WFX): không có cách chia theo Qty. Áp đúng luật của một dòng
        # file ứng với nhiều dòng WFX: số liệu tổng chỉ ghi vào dòng trên cùng,
        # không phân bổ, các dòng WFX còn lại giữ nguyên.
        _write_log(
            log,
            f"[SALE ASN] {_row_label(parts[0])}: WFX tách nhóm {len(parts)} dòng "
            f"thành {len(chosen)} dòng không khớp Qty từng dòng; ghi số liệu tổng "
            "vào dòng WFX trên cùng.",
        )
        targets[source_row] = chosen[:1]
        fill_rows.append(row)
    columns = ORDER_FIELD_COLUMNS
    if first_container_row := next(
        (row for row in fill_rows if str(row.get("container_seal_no") or "").strip()), None
    ):
        with _filling_cell(first_container_row, _ORDER_CONTAINER_SEAL_LABEL):
            container_column = frame.locator(ORDER_GRID_SELECTOR).first.evaluate(
                _ORDER_COLUMN_BY_HEADER_JS, _ORDER_CONTAINER_SEAL_LABEL
            )
            if not container_column:
                raise RuntimeError("SALE_ASN_TABLE_MAPPING_FAILED:cell-not-found")
        columns = {**ORDER_FIELD_COLUMNS, "container_seal_no": container_column}

    for index, row in enumerate(fill_rows, 1):
        _emit_stage_progress(
            progress,
            "order_details",
            f"Order Details {index}/{len(fill_rows)}",
        )
        for key, column_id in columns.items():
            if key == "cargo_ready_date":
                continue
            value = str(row.get(key) or "").strip()
            if not value:
                continue
            exact_text = key == "container_seal_no"
            if not exact_text:
                value = _number_for_wfx(value, integer=key == "carton")
            with _filling_cell(row, _ORDER_FIELD_LABELS[key]):
                _set_order_grid_cell(
                    frame,
                    str(row.get("po_no") or ""),
                    str(row.get("style_no") or ""),
                    column_id,
                    value,
                    allow_add=f"{_po_key(row.get('po_no'))} add" not in separate_pos,
                    first_match=True,
                    **({"require_style": True} if row.get("_require_style") else {}),
                    **({"exact_text": True} if exact_text else {}),
                    **({"row_id": str(targets[int(row["source_row"])][0]["row_id"])}
                       if int(row.get("source_row") or 0) in targets else {}),
                )
        _write_log(log, f"[SALE ASN] Đã điền Order Details cho {row.get('po_no')}.")
    _fill_order_cargo_ready_dates(frame, fill_rows, log, **({"line_targets": targets} if targets else {}))


def scan_sale_asn_order_details(
    log: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Đọc các PO và giá trị Order Details trên form Sale ASN đang mở."""

    playwright = None
    try:
        playwright = sync_playwright().start()
        _browser, page = _active_wfx_page(playwright, log)
        _main_page, frame = _frame_with_selector(
            page.context,
            ORDER_GRID_SELECTOR,
            timeout_s=15,
        )
        rows = frame.evaluate(
            _READ_ORDER_DETAILS_JS,
            {
                "table": ORDER_GRID_SELECTOR,
                "columns": ORDER_FIELD_COLUMNS,
                "container_seal_label": _ORDER_CONTAINER_SEAL_LABEL,
            },
        )
        if not rows:
            raise RuntimeError("SALE_ASN_ORDER_GRID_EMPTY")
        _write_log(
            log,
            f"[SALE ASN] Đã đọc {len(rows)} PO từ Order Details đang mở.",
        )
        return _result(
            True,
            "SALE_ASN_ORDER_DETAILS_SCANNED",
            f"Đã đọc {len(rows)} PO. Chọn nơi lưu form Order Details.",
            rows=rows,
            po_count=len(rows),
        )
    except RuntimeError as error:
        code = _domain_error_code(error, "SALE_ASN_ORDER_SCAN_FAILED")
        message = f"Không xuất được Order Details: {_first_line(error)}"
        _write_log(log, message)
        return _result(False, code, message)
    except (PlaywrightError, PlaywrightTimeoutError) as error:
        message = f"Order Details chưa sẵn sàng: {_first_line(error)}"
        _write_log(log, message)
        return _result(False, "SALE_ASN_ORDER_SCAN_FAILED", message)
    finally:
        if playwright is not None:
            playwright.stop()
