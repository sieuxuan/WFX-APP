"""Form Excel Tạo Sample: gộp dòng, kế thừa ô trống và lỗi theo dòng."""

from __future__ import annotations

from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from wfx_panel.workbooks.sample import (
    SAMPLE_COLUMNS,
    SAMPLE_SHEET,
    SampleWorkbookError,
    read_sample_workbook,
    rows_from_sample_list,
    write_sample_template,
)

KEYS = [column[0] for column in SAMPLE_COLUMNS]
FIRST = {
    "division": "WOVEN",
    "style_code": "SWV0005817",
    "sample_type": "3D Sample",
    "md_remark": "PATTERN + FABRIC + TRIM",
    "color": "WHITE",
    "size": "36",
    "my_qty": 1,
    "buyer_date": date(2026, 12, 30),
    "rm_date": date(2026, 12, 26),
}


def _file(tmp_path, *rows):
    return write_sample_template(tmp_path / "sample.xlsx", rows)


def _errors(tmp_path, *rows):
    with pytest.raises(SampleWorkbookError) as caught:
        read_sample_workbook(_file(tmp_path, *rows))
    assert caught.value.code == "SAMPLE_FILE_VALIDATION_FAILED"
    return caught.value.errors


def test_rows_of_one_style_and_type_become_one_sample_order(tmp_path):
    orders = read_sample_workbook(_file(
        tmp_path,
        FIRST,
        {"style_code": "swv0005817", "color": "WHITE", "size": "38", "my_qty": 2},
        {"style_code": "SWV0005817", "color": "BLACK", "size": "36", "buyer_qty": 1},
        {"style_code": "SWV0005057", "color": "RED", "size": "S", "my_qty": 1},
    ))

    assert [order["style_code"] for order in orders] == ["SWV0005817", "SWV0005057"]
    first = orders[0]
    assert first["division"] == "woven"
    assert first["embroidery"] == "NO"
    assert [
        (line["color"], line["size"], line["buyer_qty"], line["my_qty"])
        for line in first["lines"]
    ] == [("WHITE", "36", 0, 1), ("WHITE", "38", 0, 2), ("BLACK", "36", 1, 0)]
    assert first["lines"][0]["my_date"] == "30 Dec 2026"
    assert orders[1]["sample_type"] == "3D Sample"
    assert orders[1]["md_remark"] == "PATTERN + FABRIC + TRIM"


def test_orders_are_grouped_by_division_in_file_order(tmp_path):
    knit = {**FIRST, "division": "knit", "style_code": "SKN0002354"}
    orders = read_sample_workbook(_file(
        tmp_path, FIRST, knit, {**FIRST, "style_code": "SWV0005057"},
    ))

    assert [(order["division"], order["style_code"]) for order in orders] == [
        ("woven", "SWV0005817"), ("woven", "SWV0005057"), ("knit", "SKN0002354"),
    ]


def test_a_new_buyer_date_does_not_keep_the_old_my_date(tmp_path):
    orders = read_sample_workbook(_file(
        tmp_path,
        {**FIRST, "my_date": date(2026, 12, 28)},
        {"style_code": "SWV2", "color": "A", "size": "S", "my_qty": 1},
        {"style_code": "SWV3", "color": "A", "size": "S", "my_qty": 1,
         "buyer_date": date(2027, 1, 5)},
    ))

    assert [order["lines"][0]["my_date"] for order in orders] == [
        "28 Dec 2026", "28 Dec 2026", "05 Jan 2027",
    ]


def test_first_row_has_nothing_to_inherit(tmp_path):
    row = {key: value for key, value in FIRST.items() if key != "sample_type"}
    assert _errors(tmp_path, row) == ("Dòng 2: thiếu Sample Type.",)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"division": "HANOI"}, "Division phải là"),
        ({"my_qty": 0}, "lớn hơn 0"),
        ({"my_qty": 1.5}, "số nguyên"),
        ({"my_qty": -1}, "số nguyên"),
        ({"buyer_date": "32/13/2026"}, "chưa đúng ngày"),
        ({"my_date": date(2026, 12, 31)}, "muộn hơn"),
        ({"embroidery": "MAYBE"}, "YES hoặc NO"),
        ({"comments": "A|B"}, "Comments không được có"),
        ({"color": ""}, "thiếu Color"),
    ],
)
def test_bad_values_name_the_row_and_column(tmp_path, change, expected):
    errors = _errors(tmp_path, {**FIRST, **change})
    assert len(errors) == 1
    assert errors[0].startswith("Dòng 2: ")
    assert expected in errors[0]


def test_a_size_turned_into_a_date_by_excel_is_reported(tmp_path):
    path = _file(tmp_path, FIRST)
    workbook = load_workbook(path)
    cell = workbook[SAMPLE_SHEET].cell(2, KEYS.index("size") + 1)
    cell.value = datetime(2026, 12, 10)
    cell.number_format = "d-mmm"
    workbook.save(path)

    with pytest.raises(SampleWorkbookError) as caught:
        read_sample_workbook(path)
    assert "đổi ô sang Text" in caught.value.errors[0]


def test_conflicts_inside_one_sample_order_are_reported(tmp_path):
    errors = _errors(
        tmp_path,
        FIRST,
        FIRST,
        {**FIRST, "size": "38", "md_remark": "PATTERN"},
        {**FIRST, "size": "40", "buyer_date": date(2027, 1, 5)},
    )

    assert "trùng Color và Size với dòng 2" in errors[0]
    assert "MD Remark khác dòng 2" in errors[1]
    assert "ngày khác dòng 2" in errors[2]


def test_text_dates_and_unknown_choices_are_kept_for_wfx(tmp_path):
    order = read_sample_workbook(_file(
        tmp_path,
        {**FIRST, "buyer_date": "30/12/2026", "md_remark": "making 3d sample",
         "sample_type": "New WFX Type"},
    ))[0]

    assert order["lines"][0]["buyer_date"] == "30 Dec 2026"
    assert order["md_remark"] == "MAKING 3D SAMPLE"
    assert order["sample_type"] == "New WFX Type"


def test_blank_template_and_wrong_files_are_rejected(tmp_path):
    with pytest.raises(SampleWorkbookError) as caught:
        read_sample_workbook(_file(tmp_path))
    assert caught.value.code == "SAMPLE_FILE_EMPTY"

    (tmp_path / "broken.xlsx").write_bytes(b"not a zip")
    for name in ("missing.xlsx", "old.xls", "broken.xlsx"):
        with pytest.raises(SampleWorkbookError) as caught:
            read_sample_workbook(tmp_path / name)
        assert caught.value.code == "SAMPLE_FILE_INVALID"


def test_template_keeps_codes_as_text_and_has_dropdowns(tmp_path):
    workbook = load_workbook(_file(tmp_path, {**FIRST, "color": "0000"}))
    sheet = workbook[SAMPLE_SHEET]

    assert sheet.cell(2, KEYS.index("color") + 1).value == "0000"
    assert sheet.cell(9, KEYS.index("size") + 1).number_format == "@"
    assert sheet.cell(9, KEYS.index("buyer_date") + 1).number_format == "dd mmm yyyy"
    assert len(sheet.data_validations.dataValidation) == 5
    assert workbook["_Danh sách"].sheet_state == "veryHidden"
    assert workbook.active.title == SAMPLE_SHEET


def _record(main_id, number, style, **extra):
    return {
        "SRMainID": main_id, "SWNNo": number, "StyleCode": style,
        "SWNStatus": "Confirmed", "ArticleCode": "REF-" + style,
        "Gender": "PATTERN", "ColorName": "WHITE", "ColorCode": "0000",
        "SizeList": "36", "BuyerQty": 0.0, "MyQty": 2.0, **extra,
    }


def test_prefilled_rows_use_the_newest_sample_of_each_style():
    rows = rows_from_sample_list([
        _record(1, "PSW-A-26-1", "SWV1", ColorName="OLD"),
        _record(5, "PSW-A-26-5", "SWV1"),
        _record(5, "PSW-A-26-5", "SWV1", ColorName="BLACK", SizeList="S,M"),
        _record(6, "PSK-A-26-6", "SKN1", SizeList="S,M", MyQty=5.0),
        _record(9, "PSW-A-26-9", "SWV1", SWNStatus="Cancelled"),
        _record(7, "KHAC-1", "SWV9"),
    ])

    assert [
        (row["division"], row["style_code"], row["color"], row["size"], row["my_qty"])
        for row in rows
    ] == [
        ("KNIT", "SKN1", "WHITE", "S", None),
        ("KNIT", "SKN1", "WHITE", "M", None),
        ("WOVEN", "SWV1", "WHITE", "36", 2),
        ("WOVEN", "SWV1", "BLACK", "S", 1),
        ("WOVEN", "SWV1", "BLACK", "M", 1),
    ]
    assert rows[0]["buyer_style_ref"] == "REF-SKN1"
    assert "sample_type" not in rows[0]


def test_a_prefilled_form_only_needs_type_and_dates_once(tmp_path):
    rows = rows_from_sample_list([
        _record(5, "PSW-A-26-5", "SWV1"), _record(6, "PSW-A-26-6", "SWV2"),
    ])
    rows[0].update(sample_type="Bulk Consumption", buyer_date=date(2026, 12, 30),
                   rm_date=date(2026, 12, 26))

    orders = read_sample_workbook(_file(tmp_path, *rows))

    assert [order["sample_type"] for order in orders] == ["Bulk Consumption"] * 2
    assert [order["buyer_style_ref"] for order in orders] == ["REF-SWV2", "REF-SWV1"]


def test_sub_category_is_taken_from_the_old_sample():
    rows = rows_from_sample_list([
        _record(6, "PSK-A-26-6", "SKN1", ProductSubCategory="TOP-TEE"),
    ])

    assert rows[0]["sub_category"] == "TOP-TEE"


@pytest.mark.parametrize(("typed", "read"), [(1, "1"), (1.5, "1.5"), ("2.0000", "2")])
def test_a_chargeable_price_is_read_as_a_plain_number(tmp_path, typed, read):
    [order] = read_sample_workbook(_file(tmp_path, {**FIRST, "charge_price": typed}))

    assert order["charge_price"] == read


@pytest.mark.parametrize("typed", [0, -1, "abc", "NaN", "1.23456"])
def test_a_wrong_chargeable_price_is_reported(tmp_path, typed):
    [error] = _errors(tmp_path, {**FIRST, "charge_price": typed})

    assert "Chargeable Price" in error
