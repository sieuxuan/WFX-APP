"""Form Excel danh sách Style cho luồng Upload Consumption hàng loạt."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

LIST_SHEET = "Danh sách Style"
GUIDE_SHEET = "Hướng dẫn"
LIST_COLUMNS = ("Style Code", "Style Name")
MAX_LIST_ROWS = 500
MAX_LIST_FILE_BYTES = 15 * 1024 * 1024
_HEADER_FILL = PatternFill("solid", fgColor="214A66")


class ConsumptionListError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        errors: tuple[str, ...] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.errors = errors


@dataclass(frozen=True)
class ConsumptionListRow:
    source_row: int
    code: str
    name: str


def _text(value: object) -> str:
    if value is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", str(value)).split())


def write_consumption_template(output_path: str | Path) -> Path:
    """Form hai cột; người dùng chỉ cần điền một trong hai."""
    target = Path(output_path).expanduser().resolve()
    if target.suffix.casefold() != ".xlsx":
        target = target.with_suffix(".xlsx")
    target.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = LIST_SHEET
    sheet.append(LIST_COLUMNS)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.column_dimensions["A"].width = 22
    sheet.column_dimensions["B"].width = 64
    sheet.freeze_panes = "A2"
    # Code dạng số không bị Excel cắt số 0 ở đầu.
    for row in range(2, MAX_LIST_ROWS + 2):
        sheet.cell(row, 1).number_format = "@"
        sheet.cell(row, 2).number_format = "@"

    guide = workbook.create_sheet(GUIDE_SHEET)
    guide.sheet_view.showGridLines = False
    guide.column_dimensions["A"].width = 18
    guide.column_dimensions["B"].width = 88
    for line in (
        ("WFX Smart", "Danh sách Style cần upload Consumption"),
        ("Style Code", "Article Code trên WFX, ví dụ SWV0006095. Ưu tiên cột này."),
        ("Style Name", "Dùng khi chưa có Code. Tên khớp nhiều Style thì app báo dòng đó."),
        ("Cách điền", f"Mỗi dòng một Style, tối đa {MAX_LIST_ROWS} dòng. Điền một cột là đủ."),
    ):
        guide.append(line)
    for cell in guide[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = _HEADER_FILL
    for cells in guide.iter_rows(min_row=2, max_col=2):
        cells[0].font = Font(bold=True, color="214A66")
        cells[1].alignment = Alignment(wrap_text=True, vertical="top")

    workbook.save(target)
    workbook.close()
    return target


def _assert_safe_xlsx(path: Path) -> None:
    if path.suffix.casefold() != ".xlsx":
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "Danh sách Style chỉ hỗ trợ file .xlsx."
        )
    if not path.is_file():
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "Không tìm thấy file danh sách Style đã chọn."
        )
    if path.stat().st_size > MAX_LIST_FILE_BYTES:
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "File danh sách Style vượt quá 15 MB."
        )
    try:
        with ZipFile(path) as archive:
            names = [name.casefold() for name in archive.namelist()]
    except (BadZipFile, OSError) as error:
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID",
            "File danh sách Style không phải workbook Excel hợp lệ.",
        ) from error
    if any(name.endswith("vbaproject.bin") for name in names):
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "File danh sách Style không được chứa macro."
        )


def read_consumption_list(source_path: str | Path) -> list[ConsumptionListRow]:
    """Đọc danh sách Style; chưa tra tên và chưa chạm WFX."""
    source = Path(source_path).expanduser().resolve()
    _assert_safe_xlsx(source)
    try:
        workbook = load_workbook(source, read_only=True, data_only=False)
    except Exception as error:
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "Không đọc được file danh sách Style."
        ) from error
    try:
        # Người dùng hay chép danh sách sang file riêng: chỉ cần đúng tiêu đề,
        # không bắt buộc tên sheet.
        sheet = (
            workbook[LIST_SHEET]
            if LIST_SHEET in workbook.sheetnames
            else workbook.worksheets[0]
        )
        header = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())
        columns = {_text(value).casefold(): index for index, value in enumerate(header)}
        code_at = columns.get("style code")
        name_at = columns.get("style name")
        if code_at is None and name_at is None:
            raise ConsumptionListError(
                "CONSUMPTION_LIST_INVALID",
                "Dòng đầu phải có cột Style Code hoặc Style Name.",
            )
        rows: list[ConsumptionListRow] = []
        errors: list[str] = []
        for source_row, values in enumerate(
            sheet.iter_rows(min_row=2, values_only=True), start=2
        ):
            code, name = (
                _text(values[index]) if index is not None and index < len(values) else ""
                for index in (code_at, name_at)
            )
            if not code and not name:
                continue
            if code.startswith("=") or name.startswith("="):
                errors.append(f"Dòng {source_row}: không được dùng công thức.")
                continue
            if len(rows) >= MAX_LIST_ROWS:
                errors.append(f"Vượt quá {MAX_LIST_ROWS} Style trong một lượt.")
                break
            rows.append(ConsumptionListRow(source_row, code, name))
    finally:
        workbook.close()
    if errors:
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID",
            f"Danh sách Style có {len(errors)} lỗi.",
            tuple(errors[:50]),
        )
    if not rows:
        raise ConsumptionListError(
            "CONSUMPTION_LIST_INVALID", "File chưa có Style nào."
        )
    return rows
