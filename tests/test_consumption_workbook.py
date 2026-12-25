"""Form danh sách Style của Upload Consumption: hai cột, điền một cột là đủ."""

from __future__ import annotations

import pytest
from openpyxl import Workbook, load_workbook

from wfx_panel.workbooks.consumption import (
    LIST_COLUMNS,
    LIST_SHEET,
    MAX_LIST_ROWS,
    ConsumptionListError,
    read_consumption_list,
    write_consumption_template,
)


def _book(tmp_path, *rows, header=LIST_COLUMNS, title=LIST_SHEET):
    path = tmp_path / "list.xlsx"
    book = Workbook()
    book.active.title = title
    book.active.append(header)
    for row in rows:
        book.active.append(row)
    book.save(path)
    return path


def test_the_template_round_trips_once_filled(tmp_path):
    path = write_consumption_template(tmp_path / "form")
    assert path.suffix == ".xlsx"
    book = load_workbook(path)
    sheet = book[LIST_SHEET]
    assert tuple(cell.value for cell in sheet[1]) == LIST_COLUMNS
    sheet["A2"] = "SWV0006095"
    sheet["B3"] = "CLINTON  PADDED VEST"
    book.save(path)

    rows = read_consumption_list(path)

    assert [(row.source_row, row.code, row.name) for row in rows] == [
        (2, "SWV0006095", ""),
        (3, "", "CLINTON PADDED VEST"),
    ]


def test_a_blank_template_is_reported_as_empty(tmp_path):
    path = write_consumption_template(tmp_path / "form.xlsx")
    with pytest.raises(ConsumptionListError, match="chưa có Style"):
        read_consumption_list(path)


def test_a_users_own_file_only_needs_the_right_headers(tmp_path):
    path = _book(
        tmp_path,
        ("x", "Vest", "SWV1"),
        header=("STT", "style name", "STYLE CODE"),
        title="Sheet1",
    )
    assert [(row.code, row.name) for row in read_consumption_list(path)] == [
        ("SWV1", "Vest")
    ]


@pytest.mark.parametrize(
    ("rows", "header", "message"),
    [
        ([("SWV1", "")], ("Code", "Name"), "Style Code"),
        ([("=A3", "")], LIST_COLUMNS, "1 lỗi"),
        ([(f"SWV{n}", "") for n in range(MAX_LIST_ROWS + 1)], LIST_COLUMNS, "1 lỗi"),
    ],
)
def test_bad_lists_are_rejected_before_touching_wfx(tmp_path, rows, header, message):
    path = _book(tmp_path, *rows, header=header)
    with pytest.raises(ConsumptionListError, match=message):
        read_consumption_list(path)


def test_files_that_are_not_xlsx_are_rejected(tmp_path):
    fake = tmp_path / "list.xlsx"
    fake.write_bytes(b"not a zip")
    for path in (fake, tmp_path / "missing.xlsx", tmp_path / "list.xls"):
        with pytest.raises(ConsumptionListError) as caught:
            read_consumption_list(path)
        assert caught.value.code == "CONSUMPTION_LIST_INVALID"
