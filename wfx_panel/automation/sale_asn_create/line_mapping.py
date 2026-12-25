"""Định danh từng dòng Excel khi nhiều màu dùng chung PO và Style."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from decimal import Decimal

from wfx_panel.automation.sale_asn_create.values import _decimal_or_none, _fold, _po_key


def _require_order_style(buyer: str) -> bool:
    return " ".join(buyer.casefold().split()) in {
        "j.lindeberg", "jld", "puma", "pum", "tw", "truewerk", "corporate office - truewerk",
    }


def _line_group(row: dict) -> tuple[str, str]:
    return _po_key(row.get("po_no")), _fold(row.get("style_no"))


def _order_style_matches(wanted: str, actual: str) -> bool:
    if not wanted or not actual:
        return False
    return f" {wanted} " in f" {actual} " or f" {actual} " in f" {wanted} "


def _separate_line_groups(rows: Sequence[dict]) -> set[tuple[str, str]]:
    return {
        key
        for key, count in Counter(_line_group(row) for row in rows).items()
        if count > 1
    }


def _selection_identity(candidate: dict) -> tuple[str, str, str]:
    return tuple(
        str(candidate.get(key) or "")
        for key in (
            "selection_name",
            "selection_value",
            "selection_order_id",
        )
    )


def _selection_row_ids(candidate: dict) -> set[str]:
    """Các row id Order Details mà một dòng popup Add PO sẽ tạo ra.

    Checkbox của popup có value ``<OrderId>_<rowId>``. Một dòng popup gộp nhiều
    shipment line thì WFX nối các cặp bằng ``|`` (log thật 11/12/2026:
    ``7740027014_31937|7740027014_31938``). Chỉ lấy phần sau ``_`` cuối của cả
    chuỗi thì mất ``31937`` và Order Details báo không ghép được dòng.
    """
    value = str(candidate.get("selection_value") or "")
    return {
        part.strip().rpartition("_")[2]
        for part in value.split("|")
        if part.strip()
    } - {""}


def _can_match_po_group(rows: Sequence[dict]) -> bool:
    """Cho phép dùng thứ tự WFX khi các dòng trùng Qty không có dữ liệu mâu thuẫn."""
    if len({_fold(row.get("destination")) for row in rows}) != 1:
        return False
    by_qty: dict[Decimal, list[dict]] = defaultdict(list)
    for row in rows:
        qty = _decimal_or_none(row.get("qty"))
        if qty is None or qty <= 0:
            return False
        by_qty[qty].append(row)
    if len(by_qty) == len(rows):
        return False
    return all(
        len({row.get(field) or "" for row in equal_qty}) == 1
        for equal_qty in by_qty.values()
        for field in ("price", "fob_price", "service_price", "cargo_ready_date", "container_seal_no")
    ) and all(
        len({row[field] for row in equal_qty if row.get(field)}) <= 1
        for equal_qty in by_qty.values()
        for field in ("carton", "nw", "gw", "cbm")
    )


def _remember_line_selection(
    bindings: dict, row: dict, candidates: Sequence[dict]
) -> None:
    if candidates and all("_matched_source_row" in candidate for candidate in candidates):
        for candidate in candidates:
            source_row = candidate["_matched_source_row"]
            _remember_line_selection(bindings, {**row, "source_row": source_row}, [
                {key: value for key, value in candidate.items() if key != "_matched_source_row"}
            ])
            bindings[source_row]["matched_as_group"] = True
        return

    source_row = int(row["source_row"])
    wfx_po = next(
        (candidate["_wfx_po_no"] for candidate in candidates if candidate.get("_wfx_po_no")),
        bindings.get(source_row, {}).get("wfx_po_no"),
    )
    references: set[str] = set()
    wanted_po = _po_key(wfx_po or row.get("po_no"))
    for candidate in candidates:
        values = candidate.get("cell_values") or ()
        for value in (candidate.get("po_no"), *values):
            prefix, separator, reference = str(value or "").partition("/")
            if (
                separator
                and _po_key(reference) in {wanted_po, f"{wanted_po} add"}
                and re.fullmatch(r"PS[WKG]-[^/]+", prefix.strip(), flags=re.IGNORECASE)
            ):
                references.add(_fold(prefix))
    bindings[source_row] = {
        "candidates": [dict(candidate) for candidate in candidates],
        "oc_refs": sorted(references),
    }
    if wfx_po:
        bindings[source_row]["wfx_po_no"] = wfx_po
    if len(candidates) == 1:
        candidate = candidates[0]
        members = candidate.get("_combined_members", ())
        if member := candidate.get("_combined_member"):
            members = (member,)
        for member in members:
            bindings[member] = {"combined_into": source_row}


def _rows_with_wfx_po(rows: Sequence[dict], bindings: dict) -> Sequence[dict]:
    """Dùng mã PO WFX đã chọn cho Order Details và Shipment Details."""
    if not any(binding.get("wfx_po_no") for binding in bindings.values()):
        return rows
    resolved = []
    for row in rows:
        wfx_po = bindings.get(row.get("source_row"), {}).get("wfx_po_no")
        resolved.append({**row, "_file_po_no": row["po_no"], "po_no": wfx_po} if wfx_po else row)
    return resolved


def _combined_line_owners(bindings: dict) -> dict[int, int]:
    return {
        int(source_row): binding["combined_into"]
        for source_row, binding in bindings.items()
        if "combined_into" in binding
    }


def _used_line_selections(
    bindings: dict, source_row: int
) -> list[tuple[str, str, str]]:
    return [
        _selection_identity(candidate)
        for key, binding in bindings.items()
        if int(key) != source_row
        for candidate in binding.get("candidates", ())
    ]
