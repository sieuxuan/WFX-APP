"""Form Excel tạo Sample Order hàng loạt: xuất form và kiểm tra trước khi chạy.

Mỗi dòng là một Color + Size. Các dòng cùng Division + Style Code + Sample Type
gộp thành một Sample Order.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from wfx_panel import constants

SAMPLE_SHEET = "Tạo Sample"
GUIDE_SHEET = "Hướng dẫn"
LIST_SHEET = "_Danh sách"
MAX_SAMPLE_ROWS = 500
MAX_SAMPLE_FILE_BYTES = 15 * 1024 * 1024

# (khóa, tiêu đề, độ rộng, bắt buộc)
SAMPLE_COLUMNS = (
    ("division", "Division", 12, True),
    ("style_code", "Style Code", 15, True),
    ("buyer_style_ref", "Buyer Style Ref", 24, False),
    ("sub_category", "Product Group/Sub Category", 26, False),
    ("sample_type", "Sample Type", 22, True),
    ("md_remark", "MD Remark", 34, True),
    ("embroidery", "Embroidery/printing/washing", 16, False),
    ("color", "Color", 26, True),
    ("size", "Size", 10, True),
    ("buyer_qty", "Buyer Qty", 11, False),
    ("my_qty", "My Qty", 11, False),
    ("charge_price", "Chargeable Price", 13, False),
    ("buyer_date", "Buyer Required Date", 20, True),
    ("my_date", "My Required Date", 20, False),
    ("rm_date", "RM Inhouse", 16, True),
    ("assign_to", "Assign To", 20, False),
    ("sample_category", "Sample Category", 18, False),
    ("buyer_remarks", "Buyer Remarks", 28, False),
    ("comments", "Comments", 28, False),
)
_KEYS = tuple(column[0] for column in SAMPLE_COLUMNS)
_TITLES = {key: title for key, title, _width, _required in SAMPLE_COLUMNS}
_INHERITED = (
    "division", "sample_type", "md_remark", "embroidery",
    "buyer_date", "my_date", "rm_date",
)
# Một Sample Order chỉ có một giá trị cho các trường này.
_HEADER_KEYS = (
    "md_remark", "embroidery", "buyer_style_ref", "sub_category",
    "charge_price", "assign_to",
    "sample_category", "buyer_remarks", "comments",
)
_DATE_KEYS = ("buyer_date", "my_date", "rm_date")
_MONTHS = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)
# WFX nối dữ liệu Save bằng | và ~ rồi tách lại theo &.
_UNSAFE_TEXT = re.compile(r"[|~&]")

SAMPLE_TYPES = (
    "1ST Proto Sample", "2ND Proto Sample", "3RD Proto Sample",
    "4TH Proto Sample", "Fit Sample", "PP Sample", "Salesman Sample",
    "E-commercial Sample", "Shipment Sample", "Keeping Sample",
    "Counter Sample", "Top Sample", "Testing Sample", "Size Set Sample",
    "Grading Sample", "Photoshoot Sample", "Development Sample",
    "Showroom Sample", "Gold Seal/Sealed Sample", "Red Tag Sample",
    "Original Sample", "Mock-up Sample", "Web Sample", "Gift Sample",
    "Planning Sample", "Sampling Planning", "Bulk Consumption", "3D Sample",
    "Ambassador Sample", "Wearing Test",
)
MD_REMARKS = (
    "PATTERN", "FABRIC", "TRIM", "SEWING", "PATTERN + FABRIC",
    "PATTERN + TRIM", "PATTERN + SEWING", "FABRIC + TRIM", "FABRIC + SEWING",
    "TRIM + SEWING", "PATTERN + FABRIC + TRIM", "PATTERN + FABRIC + SEWING",
    "PATTERN + TRIM + SEWING", "FABRIC + TRIM + SEWING",
    "PATTERN + FABRIC + TRIM + SEWING", "INSPECTION", "MAKING 3D SAMPLE",
)
SAMPLE_CATEGORIES = ("Collection", "Marketing", "Planning", "Production")
DIVISION_LABELS = {
    item["label"].casefold(): key for key, item in constants.DIVISIONS.items()
}

_GUIDE = (
    ("Mỗi dòng", "Một Color + một Size của một Style."),
    (
        "Một Sample Order",
        "Các dòng cùng Division, Style Code và Sample Type gộp thành một Sample Order.",
    ),
    (
        "Ô trống",
        "Division, Sample Type, MD Remark, Embroidery và các ngày lấy theo dòng trên. "
        "Style Code, Color, Size và Qty phải điền ở từng dòng; Chargeable Price ở từng "
        "Sample Order.",
    ),
    (
        "Division",
        "App chuyển đúng Division này trước khi tạo và dừng nếu form WFX mở ở "
        "Division khác.",
    ),
    (
        "Style Code",
        "Mã SWV… hoặc SKN… đã có trên WFX. App không tạo Style mới.",
    ),
    (
        "Buyer Style Ref",
        "Không bắt buộc. Nên điền khi Style mới tạo, vì WFX tìm Style theo mã này.",
    ),
    (
        "Product Group/Sub Category",
        "Không bắt buộc. App chỉ dùng khi WFX không tự điền từ Style, hay gặp ở KNIT.",
    ),
    ("Sample Type", "3D Sample cho 3D; Bulk Consumption cho định mức."),
    (
        "MD Remark",
        "MAKING 3D SAMPLE chỉ có ở KNIT. Danh sách trên WFX là danh sách quyết định.",
    ),
    ("Color", "Ghi đúng tên hoặc mã Color của Style trên WFX."),
    ("Qty", "Buyer Qty hoặc My Qty phải lớn hơn 0."),
    (
        "Chargeable Price",
        "Chỉ cần khi WFX tính phí Sample cho Buyer, ví dụ ONEILL và J.LINDEBERG. "
        "Điền cho từng Sample Order; app không tự đặt giá.",
    ),
    (
        "My Required Date",
        "Để trống thì bằng Buyer Required Date. Không được muộn hơn ngày đó.",
    ),
    ("Lưu", "App chỉ Save Draft khi bạn bật trong app, không bao giờ Confirm."),
)


class SampleWorkbookError(ValueError):
    def __init__(self, code: str, message: str, errors: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.errors = errors


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(unicodedata.normalize("NFC", str(value)).split())


def write_sample_template(
    output_path: str | Path,
    rows: Iterable[Mapping[str, Any]] = (),
) -> Path:
    """Xuất form; ``rows`` là các dòng điền sẵn từ Sample cũ."""
    target = Path(output_path).expanduser().resolve()
    if target.suffix.casefold() != ".xlsx":
        target = target.with_suffix(".xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)
    head_font = Font(bold=True, color="FFFFFF")
    required_fill = PatternFill("solid", fgColor="214A66")
    optional_fill = PatternFill("solid", fgColor="6B8494")

    workbook = Workbook()
    guide = workbook.active
    guide.title = GUIDE_SHEET
    guide.sheet_view.showGridLines = False
    guide.column_dimensions["A"].width = 24
    guide.column_dimensions["B"].width = 92
    guide.append(["WFX Smart", "Tạo Sample Order hàng loạt"])
    for item in _GUIDE:
        guide.append(item)
    for cell in guide[1]:
        cell.font = head_font
        cell.fill = required_fill
    for label, body in guide.iter_rows(min_row=2, max_col=2):
        label.font = Font(bold=True, color="214A66")
        label.alignment = Alignment(vertical="top")
        body.alignment = Alignment(wrap_text=True, vertical="top")

    sheet = workbook.create_sheet(SAMPLE_SHEET)
    last_row = MAX_SAMPLE_ROWS + 1
    for index, (_key, title, width, required) in enumerate(SAMPLE_COLUMNS, start=1):
        cell = sheet.cell(1, index, title)
        cell.font = head_font
        cell.fill = required_fill if required else optional_fill
        cell.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 32
    sheet.freeze_panes = "C2"
    for row_index, row in enumerate(rows, start=2):
        for column, key in enumerate(_KEYS, start=1):
            value = row.get(key)
            if value not in (None, ""):
                sheet.cell(row_index, column, value)
    for row_index in range(2, last_row + 1):
        for column, key in enumerate(_KEYS, start=1):
            if key in _DATE_KEYS:
                number_format = "dd mmm yyyy"
            elif key in {"buyer_qty", "my_qty"}:
                number_format = "0"
            elif key == "charge_price":
                number_format = "0.00##"
            else:
                # Text để Excel không đổi Size "10-12" thành ngày hay mã "0000".
                number_format = "@"
            sheet.cell(row_index, column).number_format = number_format

    lists = workbook.create_sheet(LIST_SHEET)
    lists.sheet_state = "veryHidden"
    choices = {
        "division": [item["label"] for item in constants.DIVISIONS.values()],
        "sample_type": SAMPLE_TYPES,
        "md_remark": MD_REMARKS,
        "embroidery": ("NO", "YES"),
        "sample_category": SAMPLE_CATEGORIES,
    }
    for column, (key, values) in enumerate(choices.items(), start=1):
        for row_index, value in enumerate(values, start=1):
            lists.cell(row_index, column, value)
        name = "Sample_" + key
        letter = get_column_letter(column)
        workbook.defined_names.add(DefinedName(
            name, attr_text=f"'{LIST_SHEET}'!${letter}$1:${letter}${len(values)}"
        ))
        # Cảnh báo thay vì chặn: WFX mới là nơi quyết định danh sách.
        validation = DataValidation(
            type="list", formula1=f"={name}", allow_blank=True, errorStyle="warning",
            errorTitle="Giá trị chưa có trong danh sách",
            error="App sẽ đối chiếu lại với danh sách trên WFX.",
        )
        sheet.add_data_validation(validation)
        target_letter = get_column_letter(_KEYS.index(key) + 1)
        validation.add(f"{target_letter}2:{target_letter}{last_row}")
    workbook.active = 1
    guide.sheet_view.tabSelected = False
    try:
        workbook.save(target)
    finally:
        workbook.close()
    return target


def _open_workbook(source: Path) -> Any:
    if source.suffix.casefold() != ".xlsx":
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "Tạo Sample hàng loạt chỉ nhận file .xlsx."
        )
    if not source.is_file():
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "Không tìm thấy file Tạo Sample đã chọn."
        )
    if source.stat().st_size > MAX_SAMPLE_FILE_BYTES:
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "File Tạo Sample vượt quá 15 MB."
        )
    try:
        with ZipFile(source) as archive:
            has_macro = any(
                name.casefold().endswith("vbaproject.bin")
                for name in archive.namelist()
            )
    except (BadZipFile, OSError) as error:
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "File đã chọn không phải workbook Excel hợp lệ."
        ) from error
    if has_macro:
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "File Tạo Sample không được chứa macro."
        )
    try:
        return load_workbook(source, read_only=True, data_only=True)
    except Exception as error:
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID", "Không đọc được workbook Tạo Sample."
        ) from error


def _parse_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)
    for pattern in ("%d %b %Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _parse_qty(value: object) -> int | None:
    if value is None or _text(value) == "":
        return 0
    if isinstance(value, bool):
        return None
    try:
        number = float(_text(value))
    except ValueError:
        return None
    if number < 0 or not number.is_integer() or number > 1_000_000:
        return None
    return int(number)


def _parse_price(value: object) -> str | None:
    """Giá viết gọn dạng ``1.5``; ``None`` khi sai."""
    try:
        price = Decimal(_text(value))
    except InvalidOperation:
        return None
    if not price.is_finite() or not 0 < price <= 1_000_000 or price != round(price, 4):
        return None
    return f"{price.normalize():f}"


def _canonical(value: str, choices: Iterable[str]) -> str:
    """Viết đúng như WFX khi nhận ra; giá trị lạ giữ nguyên để WFX quyết định."""
    return next(
        (item for item in choices if item.casefold() == value.casefold()), value
    )


def _read_row(cells: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Đổi một dòng đã kế thừa thành giá trị sạch, ghi lỗi vào ``errors``."""
    row = {key: _text(cells[key]) for key in _KEYS}
    missing = [
        title for key, title, _width, required in SAMPLE_COLUMNS
        if required and not row[key]
    ]
    if missing:
        errors.append(f"thiếu {', '.join(missing)}")
    if isinstance(cells["size"], (date, datetime)):
        errors.append("Size bị Excel đổi thành ngày; đổi ô sang Text rồi gõ lại")
    if row["division"]:
        key = DIVISION_LABELS.get(row["division"].casefold())
        if key is None:
            errors.append("Division phải là WOVEN, KNIT hoặc PSSG")
        row["division"] = key or ""
    row["style_code"] = row["style_code"].upper()
    row["sample_type"] = _canonical(row["sample_type"], SAMPLE_TYPES)
    row["md_remark"] = _canonical(row["md_remark"], MD_REMARKS)
    row["embroidery"] = (row["embroidery"] or "NO").upper()
    if row["embroidery"] not in {"YES", "NO"}:
        errors.append("Embroidery/printing/washing phải là YES hoặc NO")
    for key in ("buyer_qty", "my_qty"):
        row[key] = _parse_qty(cells[key])
        if row[key] is None:
            errors.append(f"{_TITLES[key]} phải là số nguyên từ 0 trở lên")
    if row["buyer_qty"] == 0 and row["my_qty"] == 0:
        errors.append("cần Buyer Qty hoặc My Qty lớn hơn 0")
    if row["charge_price"]:
        row["charge_price"] = _parse_price(cells["charge_price"]) or ""
        if not row["charge_price"]:
            errors.append("Chargeable Price phải là số lớn hơn 0, tối đa 4 số lẻ")
    for key in _DATE_KEYS:
        if not row[key]:
            continue
        parsed = _parse_date(cells[key])
        if parsed is None:
            errors.append(f"{_TITLES[key]} chưa đúng ngày, ví dụ 24 Dec 2026")
        row[key] = parsed
    if row["buyer_date"] and row["my_date"] and row["my_date"] > row["buyer_date"]:
        errors.append("My Required Date muộn hơn Buyer Required Date")
    for key in ("buyer_remarks", "comments"):
        if _UNSAFE_TEXT.search(row[key]):
            errors.append(f"{_TITLES[key]} không được có ký tự | ~ &")
    return row


def _wfx_date(value: date) -> str:
    return f"{value.day:02d} {_MONTHS[value.month - 1]} {value.year}"


def read_sample_workbook(source_path: str | Path) -> list[dict[str, Any]]:
    """Đọc file thành danh sách Sample Order, báo mọi lỗi theo dòng Excel."""
    workbook = _open_workbook(Path(source_path).expanduser().resolve())
    try:
        if SAMPLE_SHEET not in workbook.sheetnames:
            raise SampleWorkbookError(
                "SAMPLE_FILE_INVALID", f"File phải có sheet {SAMPLE_SHEET}."
            )
        table = list(workbook[SAMPLE_SHEET].iter_rows(values_only=True))
    finally:
        workbook.close()
    header = [_text(value).casefold() for value in (table[0] if table else ())]
    positions = {
        key: header.index(title.casefold())
        for key, title in _TITLES.items() if title.casefold() in header
    }
    lost = [title for key, title in _TITLES.items() if key not in positions]
    if lost:
        raise SampleWorkbookError(
            "SAMPLE_FILE_INVALID",
            f"Sheet {SAMPLE_SHEET} thiếu cột: {', '.join(lost)}. Hãy tải form mới.",
        )

    errors: list[str] = []
    orders: dict[tuple[str, str, str], dict[str, Any]] = {}
    above: dict[str, Any] = {}
    total = 0
    for source_row, values in enumerate(table[1:], start=2):
        cells = {
            key: values[position] if position < len(values) else None
            for key, position in positions.items()
        }
        if not any(_text(value) for value in cells.values()):
            continue
        total += 1
        if total > MAX_SAMPLE_ROWS:
            errors.append(f"File vượt quá {MAX_SAMPLE_ROWS} dòng dữ liệu.")
            break
        # Ngày của khách ghi mới thì My Required Date cũ không còn đúng.
        if _text(cells["buyer_date"]) and not _text(cells["my_date"]):
            cells["my_date"] = cells["buyer_date"]
        for key in _INHERITED:
            if not _text(cells[key]):
                cells[key] = above.get(key)
            above[key] = cells[key]
        row_errors: list[str] = []
        row = _read_row(cells, row_errors)
        if not row_errors:
            _add_line(orders, source_row, row, row_errors)
        if row_errors:
            errors.append(f"Dòng {source_row}: {'; '.join(row_errors)}.")
    if errors:
        raise SampleWorkbookError(
            "SAMPLE_FILE_VALIDATION_FAILED",
            f"File Tạo Sample có {len(errors)} dòng cần sửa.",
            tuple(errors[:50]),
        )
    if not orders:
        raise SampleWorkbookError(
            "SAMPLE_FILE_EMPTY", "File Tạo Sample chưa có dòng dữ liệu."
        )
    # Mỗi Division chỉ chuyển một lần, giữ thứ tự xuất hiện trong file.
    divisions = list(dict.fromkeys(order["division"] for order in orders.values()))
    return sorted(
        orders.values(), key=lambda order: divisions.index(order["division"])
    )


def _add_line(
    orders: dict[tuple[str, str, str], dict[str, Any]],
    source_row: int,
    row: dict[str, Any],
    errors: list[str],
) -> None:
    key = (row["division"], row["style_code"], row["sample_type"].casefold())
    order = orders.get(key)
    if order is None:
        order = {
            "source_row": source_row,
            "division": row["division"],
            "style_code": row["style_code"],
            "sample_type": row["sample_type"],
            **{name: row[name] for name in _HEADER_KEYS},
            "lines": [],
        }
    for name in _HEADER_KEYS:
        if row[name] and order[name] and row[name].casefold() != order[name].casefold():
            errors.append(
                f"{_TITLES[name]} khác dòng {order['source_row']} của cùng Sample Order"
            )
    line = {
        "source_row": source_row,
        "color": row["color"],
        "size": row["size"],
        "buyer_qty": row["buyer_qty"],
        "my_qty": row["my_qty"],
        **{name: _wfx_date(row[name]) for name in _DATE_KEYS},
    }
    for other in order["lines"]:
        if other["color"].casefold() != line["color"].casefold():
            continue
        if other["size"].casefold() == line["size"].casefold():
            errors.append(f"trùng Color và Size với dòng {other['source_row']}")
        if any(other[name] != line[name] for name in _DATE_KEYS):
            errors.append(f"ngày khác dòng {other['source_row']} của cùng Color")
    if errors:
        return
    for name in _HEADER_KEYS:
        order[name] = order[name] or row[name]
    order["lines"].append(line)
    orders[key] = order


def rows_from_sample_list(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Dòng điền sẵn từ Sample List: Sample mới nhất của mỗi Style.

    Sample Type và ngày để trống vì đó là phần người dùng đổi cho yêu cầu mới.
    """
    prefixes = {"PSG": "PSSG", "PSW": "WOVEN", "PSK": "KNIT"}
    latest: dict[tuple[str, str], str] = {}
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, ...]] = set()

    def order_id(record: Mapping[str, Any]) -> int:
        try:
            return int(record.get("SRMainID") or 0)
        except (TypeError, ValueError):
            return 0

    for record in sorted(records, key=order_id, reverse=True):
        style = _text(record.get("StyleCode")).upper()
        number = _text(record.get("SWNNo")).upper()
        division = prefixes.get(number[:3], "")
        if not style or not division:
            continue
        if _text(record.get("SWNStatus")).casefold() in {"cancel", "cancelled"}:
            continue
        if latest.setdefault((division, style), number) != number:
            continue
        sizes = [size for size in map(_text, str(record.get("SizeList") or "").split(",")) if size]
        color = _text(record.get("ColorName")) or _text(record.get("ColorCode"))
        quantities = {}
        for key, source in (("buyer_qty", "BuyerQty"), ("my_qty", "MyQty")):
            total = _parse_qty(record.get(source)) or 0
            # WFX chỉ cho tổng: chia được khi có một Size hoặc mỗi Size đúng 1.
            if len(sizes) == 1:
                quantities[key] = total or None
            else:
                quantities[key] = 1 if total == len(sizes) else None
        for size in sizes or [""]:
            identity = (division, style, color.casefold(), size.casefold())
            if identity in seen:
                continue
            seen.add(identity)
            rows.append({
                "division": division,
                "style_code": style,
                "buyer_style_ref": _text(record.get("ArticleCode")),
                "sub_category": _text(record.get("ProductSubCategory")),
                "md_remark": _text(record.get("Gender")),
                "color": color,
                "size": size,
                **quantities,
            })
    return rows
