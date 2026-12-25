import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from wfx_panel.workbooks.asn import merge_sale_asn_reports


def _report(path, title, value):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet["A1"] = value
    sheet["A1"].font = Font(bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    sheet["B2"] = "=1+1"
    sheet.merge_cells("A3:C3")
    sheet["A3"] = "Merged heading"
    frame = Side(style="thin", color="000000")
    sheet["A3"].border = Border(left=frame, top=frame, bottom=frame)
    sheet["C3"].border = Border(right=frame, top=frame, bottom=frame)
    sheet.column_dimensions["A"].width = 24
    sheet.row_dimensions[1].height = 30
    sheet.freeze_panes = "A2"
    sheet.sheet_view.zoomScale = 85
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.print_area = "A1:C3"
    sheet.oddHeader.center.text = f"{value} header"
    workbook.save(path)
    workbook.close()


def _reports(path, titles, prefix):
    workbook = Workbook()
    workbook.remove(workbook.active)
    for index, title in enumerate(titles, start=1):
        sheet = workbook.create_sheet(title)
        sheet["A1"] = f"{prefix} {index}"
    workbook.save(path)
    workbook.close()


def _wrapped_report(path, title):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet.column_dimensions["A"].width = 8
    sheet["A2"] = "Goods description with enough words to require several lines"
    sheet["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[2].height = 15
    workbook.save(path)
    workbook.close()


def _jl_packing_report(path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "JL Packing"
    sheet.append(
        [
            "JL PO#", "Style No", "Color Code", "Net Wt", "Gross Wt",
            "No of Carton", "CBM",
        ]
    )
    sheet.append(["PO129761", "SWOW18336", "9999 BLACK", 581.5, 683.5, 68, 6.97])
    sheet.append(["PO129761", "SWOW18336", "Q142 GRAPE", 581.5, 683.5, 68, 6.97])
    sheet.append(["PO129761", "SWPA18338", "9999 BLACK", 358.7, 408.2, 33, 3.38])
    sheet.append(["PO129761", "SWPA18338", "Q142 GRAPE", 358.7, 408.2, 33, 3.38])
    workbook.save(path)
    workbook.close()


def _narrow_packing_measurement_report(path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Narrow Packing"
    sheet.append(["No of Pcs", "Net Wt", "Gross Wt", "No of Carton", "CBM"])
    sheet.append([12345, 1485.2, 1620.8, 113, 9.46])
    for column in "ABCDE":
        sheet.column_dimensions[column].width = 4
    workbook.save(path)
    workbook.close()


def _truewerk_packing_report(path):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "TRUEWERK Packing"
    for reference, value in {
        "C1": "⑫ Description of Goods",
        "H1": "⑬ Qty/Unit",
        "J1": "⑭ Net-Weight",
        "L1": "⑭ Gross-Weight",
        "N1": "⑮Qty Cartons",
        "O1": "CBM",
        "C2": "Style",
        "F2": "PO No.",
        "C3": "MEN PANTS",
    }.items():
        sheet[reference] = value
    for reference in (
        "C1:G1", "H1:I1", "J1:K1", "L1:M1", "C2:E2", "F2:G2", "C3:G3"
    ):
        sheet.merge_cells(reference)

    def add_line(row, style, po, quantity, net_weight, gross_weight, cartons, cbm):
        for column, value in {
            "C": style,
            "F": po,
            "H": quantity,
            "J": net_weight,
            "L": gross_weight,
            "N": cartons,
            "O": cbm,
        }.items():
            sheet[f"{column}{row}"] = value
        for reference in (f"C{row}:E{row}", f"F{row}:G{row}", f"H{row}:I{row}", f"J{row}:K{row}", f"L{row}:M{row}"):
            sheet.merge_cells(reference)

    add_line(4, "S22-0001", "P00003738", 3240, 0, 0, 0, 0)
    add_line(5, "S22-0001", "P00003738 ADD", 150, 1485.2, 1620.8, 113, 9.46)
    add_line(6, "S22-0001", "P00003740", 2850, 1284.4, 1402, 98, 8.21)
    add_line(7, "S22-0001", "P00003740 - ADD", 90, 3, 0, 0, 0)
    add_line(8, "S22-0001", "P00009999 ADD", 90, 0, 0, 0, 0)
    add_line(9, "S22-0001", "P00009999", 2850, 500, 550, 40, 4.2)
    add_line(10, "S22-0001", "P00008888", 2850, 500, 550, 40, 4.2)
    add_line(11, "S22-0001", "P00008888 ADD", 90, 3, 0, 0, 0)
    workbook.save(path)
    workbook.close()


def test_merge_sale_asn_reports_renames_only_colliding_sheet_titles(tmp_path):
    packing = tmp_path / "packing.xlsx"
    buyer = tmp_path / "buyer.xlsx"
    target = tmp_path / "INV-001.xlsx"
    _report(packing, "Report", "Packing data")
    _report(buyer, "Report", "Buyer data")

    output = merge_sale_asn_reports(
        packing,
        buyer,
        target,
        invoice_no="INV-001",
    )

    assert output == target.resolve()
    workbook = load_workbook(output, data_only=False)
    assert workbook.sheetnames == ["INVOICE INV-001", "PKL INV-001"]
    assert workbook["PKL INV-001"]["A1"].value == "Packing data"
    assert workbook["INVOICE INV-001"]["A1"].value == "Buyer data"
    for sheet in workbook.worksheets:
        assert sheet["A1"].font.bold is True
        assert sheet["A1"].fill.fgColor.rgb == "001F4E78"
        assert sheet["B2"].value == "=1+1"
        assert "A3:C3" in {str(item) for item in sheet.merged_cells.ranges}
        assert sheet["A3"].border.left.style == "thin"
        assert sheet["C3"].border.right.style == "thin"
        assert sheet.column_dimensions["A"].width == 24
        assert sheet.row_dimensions[1].height == 30
        assert sheet.freeze_panes == "A2"
        assert sheet.sheet_view.zoomScale == 85
        assert sheet.sheet_view.showGridLines is False
        assert sheet.page_setup.orientation == "landscape"
        assert sheet.page_setup.fitToWidth == 1
        assert sheet.page_setup.paperSize == 9
        assert sheet.page_setup.fitToHeight == 0
        assert sheet.sheet_properties.pageSetUpPr.fitToPage is True
        assert str(sheet.print_area).endswith("!$A$1:$C$3")
    assert workbook["PKL INV-001"].oddHeader.center.text == "Packing data header"
    assert workbook["INVOICE INV-001"].oddHeader.center.text == "Buyer data header"
    workbook.close()


def test_merge_sale_asn_reports_preserves_distinct_original_sheet_titles(tmp_path):
    packing = tmp_path / "packing-original.xlsx"
    buyer = tmp_path / "buyer-original.xlsx"
    target = tmp_path / "INV-002.xlsx"
    _report(packing, "WFX Packing Export", "Packing data")
    _report(buyer, "Commercial Invoice", "Buyer data")

    merge_sale_asn_reports(
        packing,
        buyer,
        target,
        invoice_no="INV-002",
    )

    workbook = load_workbook(target, data_only=False)
    assert workbook.sheetnames == ["Commercial Invoice", "WFX Packing Export"]
    assert workbook["WFX Packing Export"]["A1"].value == "Packing data"
    assert workbook["Commercial Invoice"]["A1"].value == "Buyer data"
    workbook.close()


def test_merge_sale_asn_reports_interleaves_multiple_sheets_invoice_first(tmp_path):
    packing = tmp_path / "packing-multi.xlsx"
    buyer = tmp_path / "buyer-multi.xlsx"
    target = tmp_path / "INV-003.xlsx"
    _reports(packing, ["Report 1", "Report 2", "Report 3"], "Packing")
    _reports(buyer, ["Report 1", "Report 2", "Report 3"], "Invoice")

    merge_sale_asn_reports(packing, buyer, target, invoice_no="INV-003")

    workbook = load_workbook(target, data_only=False)
    assert workbook.sheetnames == [
        "INVOICE INV-003",
        "PKL INV-003",
        "INVOICE INV-003 (2)",
        "PKL INV-003 (2)",
        "INVOICE INV-003 (3)",
        "PKL INV-003 (3)",
    ]
    assert [sheet["A1"].value for sheet in workbook.worksheets] == [
        "Invoice 1",
        "Packing 1",
        "Invoice 2",
        "Packing 2",
        "Invoice 3",
        "Packing 3",
    ]
    workbook.close()


def test_merge_sale_asn_reports_keeps_interleaving_when_counts_differ(tmp_path):
    packing = tmp_path / "packing-extra.xlsx"
    buyer = tmp_path / "buyer-short.xlsx"
    target = tmp_path / "INV-004.xlsx"
    _reports(packing, ["Packing 1", "Packing 2", "Packing 3"], "Packing")
    _reports(buyer, ["Invoice 1", "Invoice 2"], "Invoice")

    merge_sale_asn_reports(packing, buyer, target, invoice_no="INV-004")

    workbook = load_workbook(target, data_only=False)
    assert workbook.sheetnames == [
        "Invoice 1",
        "Packing 1",
        "Invoice 2",
        "Packing 2",
        "Packing 3",
    ]
    assert [sheet["A1"].value for sheet in workbook.worksheets] == [
        "Invoice 1",
        "Packing 1",
        "Invoice 2",
        "Packing 2",
        "Packing 3",
    ]
    workbook.close()


def test_merge_sale_asn_reports_expands_wrapped_rows_that_would_be_cut_off(tmp_path):
    packing = tmp_path / "packing-wrapped.xlsx"
    buyer = tmp_path / "buyer-wrapped.xlsx"
    target = tmp_path / "INV-005.xlsx"
    _wrapped_report(packing, "Packing")
    _wrapped_report(buyer, "Invoice")

    merge_sale_asn_reports(packing, buyer, target, invoice_no="INV-005")

    workbook = load_workbook(target, data_only=False)
    assert workbook["Invoice"].row_dimensions[2].height > 15
    assert workbook["Packing"].row_dimensions[2].height > 15
    workbook.close()


def _uneven_detail_report(path, title, *, long_color=False):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet["B1"] = title
    sheet.row_dimensions[1].height = 40
    sheet["C2"] = "Style"
    sheet["G2"] = "PO No.n"
    sheet.row_dimensions[2].height = 19
    sheet.merge_cells("C2:F2")
    sheet.merge_cells("G2:I2")
    for column in "CDEFGHIJKL":
        sheet.column_dimensions[column].width = 7
    for row, height in ((4, 22.75), (5, 32), (7, 70), (8, 18)):
        sheet[f"C{row}"] = "F21-0001"
        sheet[f"F{row}"] = f"PO000{3760 + row}"
        sheet[f"K{row}"] = "DEEP\nGREY\nMELANGE" if long_color and row == 5 else "SAND"
        sheet[f"M{row}"] = 425
        sheet.row_dimensions[row].height = height
        for first, last in (("C", "E"), ("F", "I"), ("K", "L")):
            sheet.merge_cells(f"{first}{row}:{last}{row}")
            sheet[f"{first}{row}"].alignment = Alignment(wrap_text=True, vertical="center")
    # Mô phỏng tiêu đề nhóm hàng xen giữa các PO và footer cùng cột dữ liệu.
    for row in (3, 6):
        sheet.merge_cells(f"C{row}:L{row}")
        sheet[f"C{row}"] = "MEN PANTS"
        sheet.row_dimensions[row].height = 22.75
    sheet["F9"] = "Total"
    sheet["M9"] = "=SUM(M4:M8)"
    sheet.row_dimensions[9].height = 32
    sheet["C10"] = "* TOTAL NET WEIGHT"
    sheet["G10"] = 753.7
    sheet.row_dimensions[10].height = 18
    sheet.print_area = "B1:M10"
    workbook.save(path)
    workbook.close()


@pytest.mark.parametrize("long_color", [False, True])
def test_exported_detail_rows_have_one_height_across_goods_groups(tmp_path, long_color):
    packing, invoice, target = (tmp_path / name for name in ("pkl.xlsx", "invoice.xlsx", "out.xlsx"))
    _uneven_detail_report(packing, "Packing List", long_color=long_color)
    _uneven_detail_report(invoice, "Commercial Invoice", long_color=long_color)

    merge_sale_asn_reports(packing, invoice, target)

    workbook = load_workbook(target)
    for sheet in workbook:
        heights = {sheet.row_dimensions[row].height for row in (4, 5, 7, 8)}
        assert heights == ({47} if long_color else {24})
        assert [sheet.row_dimensions[row].height for row in (1, 2, 3, 6, 9, 10)] == [40, 19, 22.75, 22.75, 32, 18]
        assert sheet["M9"].value == "=SUM(M4:M8)"
        assert sheet["G10"].value == 753.7
        assert "F4:I4" in {str(item) for item in sheet.merged_cells.ranges}
        assert str(sheet.print_area).endswith("!$B$1:$M$10")
    workbook.close()


def test_merge_sale_asn_reports_keeps_portrait_reports_portrait_on_a4(tmp_path):
    packing = tmp_path / "packing-portrait.xlsx"
    buyer = tmp_path / "buyer-portrait.xlsx"
    target = tmp_path / "INV-006.xlsx"
    _report(packing, "Packing", "Packing data")
    _report(buyer, "Invoice", "Invoice data")
    for source in (packing, buyer):
        workbook = load_workbook(source)
        workbook.active.page_setup.orientation = "portrait"
        workbook.save(source)
        workbook.close()

    merge_sale_asn_reports(packing, buyer, target, invoice_no="INV-006")

    workbook = load_workbook(target, data_only=False)
    for sheet in workbook.worksheets:
        assert sheet.page_setup.paperSize == 9
        assert sheet.page_setup.orientation == "portrait"
        assert sheet.page_setup.fitToWidth == 1
    workbook.close()


def test_merge_sale_asn_reports_merges_jl_packing_measurements_by_po_and_style(tmp_path):
    packing = tmp_path / "jl-packing.xlsx"
    buyer = tmp_path / "buyer.xlsx"
    target = tmp_path / "1105.JLSKI.26.xlsx"
    _jl_packing_report(packing)
    _report(buyer, "Buyer Invoice", "Invoice data")

    merge_sale_asn_reports(
        packing,
        buyer,
        target,
        invoice_no="1105.JLSKI.26",
        buyer_name="J.LINDEBERG",
    )

    workbook = load_workbook(target, data_only=False)
    sheet = workbook["JL Packing"]
    merged = {str(item) for item in sheet.merged_cells.ranges}
    assert {"D2:D3", "E2:E3", "F2:F3", "G2:G3"} <= merged
    assert {"D4:D5", "E4:E5", "F4:F5", "G4:G5"} <= merged
    assert sheet["D3"].value is None
    assert sheet["E5"].value is None
    assert {str(item) for item in workbook["Buyer Invoice"].merged_cells.ranges} == {
        "A3:C3"
    }
    workbook.close()


@pytest.mark.parametrize("buyer_name", ["J.LINDEBERG", "JLD", "PUMA", "PUM", "OTHER", "JLD OTHER", "PUM OTHER"])
def test_jl_split_oc_keeps_color_and_qty_with_style(tmp_path, buyer_name):
    packing, buyer, target = [tmp_path / name for name in ("p.xlsx", "b.xlsx", "out.xlsx")]
    _report(buyer, "Buyer Invoice", "Invoice data")
    book = Workbook()
    sheet = book.active
    sheet.title = "JL Packing"
    sheet.append(["JL PO#", "Style No", "Color Code", None, "No of Pcs",
                  "Net Wt", "Gross Wt", "No of Carton", "CBM"])
    if buyer_name in {"PUMA", "PUM"}:
        sheet["A1"] = "PO No."
        sheet["B1"] = "Style"
    zero = [0, 0, 0, 0]
    pants = [82.2, 95.4, 14, 0.504]
    shorts = [49.2, 58.2, 10, 0.3]
    details = [
        ("GMPA14599", "BLACK", 63, zero),
        ("GMPA14598", "BLACK", 1, zero),
        ("GMPA14598", "MOONBEAM", 6, zero),
        ("GMPA14598", "NAVY", 67, pants),
        ("GMPA14598", "BLACK", 95, pants),
        ("GMPA14598", "MOONBEAM", 78, pants),
        ("GMPA14599", "NAVY", 86, shorts),
        ("GMPA14599", "BLACK", 47, shorts),
    ]
    for i, (style, color, qty, metrics) in enumerate(details, 2):
        sheet.append(["PO132977", style, color, None, qty, *metrics])
        sheet.merge_cells(f"C{i}:D{i}")
    sheet.append(["PO133058", "GMPA14599", "BLACK", None, 5, *zero])
    book.save(packing)
    merge_sale_asn_reports(packing, buyer, target, buyer_name=buyer_name)
    result = load_workbook(target)
    output = result["JL Packing"]
    rows = list(output.values)[1:]
    assert rows[-1][4:] == (5, 0, 0, 0, 0)
    assert all(f"C{i}:D{i}" in output.merged_cells for i in range(2, 10))
    if buyer_name in {"J.LINDEBERG", "JLD", "PUMA", "PUM"}:
        for col in "FGHI":
            assert f"{col}2:{col}6" in output.merged_cells
            assert f"{col}7:{col}9" in output.merged_cells
        assert list(rows[0][5:]) == pants
        assert list(rows[5][5:]) == shorts
        assert [(r[1], r[2], r[4]) for r in rows[:-1]] == [
            details[i][:3] for i in (3, 4, 5, 1, 2, 6, 7, 0)
        ]
    else:
        assert rows == list(sheet.values)[1:]
    result.close()


def test_jl_split_oc_leaves_ambiguous_and_separated_rows_alone(tmp_path):
    packing, buyer, target = [tmp_path / name for name in ("p.xlsx", "b.xlsx", "out.xlsx")]
    _report(buyer, "Buyer Invoice", "Invoice data")
    book = Workbook()
    sheet = book.active
    sheet.title = "JL Packing"
    sheet.append(["JL PO#", "Style No", "Net Wt", "Gross Wt", "No of Carton", "CBM"])
    sheet.append(["P", "A", 0, 0, 0, 0])
    sheet.append(["P", "B", 0, 0, 0, 0])
    sheet.append(["P", "A", 10, 12, 1, 0.1])
    sheet.append(["P", "A", 20, 24, 2, 0.2])
    sheet.append([None, None, None, None, None, None])
    sheet.append(["P", "B", 30, 36, 3, 0.3])
    book.save(packing)
    merge_sale_asn_reports(packing, buyer, target, buyer_name="J.LINDEBERG")
    result = load_workbook(target)
    assert list(result["JL Packing"].values) == list(sheet.values)
    result.close()


def test_merge_sale_asn_reports_widens_packing_measurement_columns(tmp_path):
    packing = tmp_path / "narrow-packing.xlsx"
    buyer = tmp_path / "buyer.xlsx"
    target = tmp_path / "NARROW-001.xlsx"
    _narrow_packing_measurement_report(packing)
    _report(buyer, "Buyer Invoice", "Invoice data")

    merge_sale_asn_reports(packing, buyer, target, invoice_no="NARROW-001")

    workbook = load_workbook(target, data_only=False)
    sheet = workbook["Narrow Packing"]
    assert sheet.column_dimensions["A"].width >= 11
    assert sheet.column_dimensions["B"].width >= 11
    assert sheet.column_dimensions["C"].width >= 12
    assert sheet.column_dimensions["D"].width >= 13
    assert sheet.column_dimensions["E"].width >= 8
    workbook.close()


@pytest.mark.parametrize("buyer_name", ["CORPORATE OFFICE - TRUEWERK", "TW"])
def test_merge_sale_asn_reports_merges_truewerk_measurements_from_po_to_add_row(tmp_path, buyer_name):
    packing = tmp_path / "truewerk-packing.xlsx"
    buyer = tmp_path / "buyer.xlsx"
    target = tmp_path / "TRUEWERK-001.xlsx"
    _truewerk_packing_report(packing)
    _report(buyer, "Buyer Invoice", "Invoice data")

    merge_sale_asn_reports(
        packing,
        buyer,
        target,
        invoice_no="TRUEWERK-001",
        buyer_name=buyer_name,
    )

    workbook = load_workbook(target, data_only=False)
    sheet = workbook["TRUEWERK Packing"]
    merged = {str(item) for item in sheet.merged_cells.ranges}
    assert {"J4:K5", "L4:M5", "N4:N5", "O4:O5"} <= merged
    assert {"L6:M7", "N6:N7", "O6:O7"} <= merged
    assert {"J8:K9", "L8:M9", "N8:N9", "O8:O9"} <= merged
    assert "J10:K11" not in merged
    assert sheet["J4"].value == 1485.2
    assert sheet["L4"].value == 1620.8
    assert sheet["N4"].value == 113
    assert sheet["O4"].value == 9.46
    assert sheet["J5"].value is None
    assert sheet["L5"].value is None
    assert sheet["N5"].value is None
    assert sheet["O5"].value is None
    assert sheet["J6"].value == 1284.4
    assert sheet["J7"].value == 3
    assert sheet["J8"].value == 500
    assert sheet["J11"].value == 3
    workbook.close()


@pytest.mark.parametrize("buyer_name", ["CORPORATE OFFICE - TRUEWERK", "TW"])
def test_truewerk_add_different_style_stays_separate(tmp_path, buyer_name):
    packing, buyer, target = [tmp_path / name for name in ("p.xlsx", "b.xlsx", "out.xlsx")]
    _truewerk_packing_report(packing)
    book = load_workbook(packing)
    book.active["C5"] = "S22-0002"
    book.save(packing)
    _report(buyer, "Buyer Invoice", "Invoice data")
    merge_sale_asn_reports(packing, buyer, target, buyer_name=buyer_name)
    result = load_workbook(target)
    output = result["TRUEWERK Packing"]
    assert output["J4"].value == 0
    assert output["J5"].value == 1485.2
    assert output["N5"].value == 113
    result.close()


def test_merge_sale_asn_reports_does_not_apply_truewerk_merge_to_birddogs(tmp_path):
    packing = tmp_path / "birddogs-packing.xlsx"
    buyer = tmp_path / "buyer.xlsx"
    target = tmp_path / "BIRDDOGS-001.xlsx"
    _truewerk_packing_report(packing)
    _report(buyer, "Buyer Invoice", "Invoice data")

    merge_sale_asn_reports(
        packing,
        buyer,
        target,
        invoice_no="BIRDDOGS-001",
        buyer_name="BIRDDOGS",
    )

    workbook = load_workbook(target, data_only=False)
    sheet = workbook["TRUEWERK Packing"]
    merged = {str(item) for item in sheet.merged_cells.ranges}
    assert "J4:K5" not in merged
    assert "L4:M5" not in merged
    assert sheet["J4"].value == 0
    assert sheet["J5"].value == 1485.2
    workbook.close()
@pytest.mark.parametrize("width", [1, 2])
def test_commercial_invoice_merges_duplicate_packing_totals_by_adjacent_po_and_style(tmp_path, width):
    packing = tmp_path / "packing.xlsx"
    invoice = tmp_path / "invoice.xlsx"
    target = tmp_path / "combined.xlsx"
    columns = list(range(9, 9 + 4 * width, width))
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Commercial Invoice"
    sheet.append(["Commercial Invoice"])
    sheet.append(["PO No.", "Style No.", "Description", "Color", None, None, None, "No. of Pcs"])
    for column, header in zip(columns, ("Net Wt (KGS)", "Gross Wt (KGS)", "No. of Cartons", "CBM"), strict=True):
        sheet.cell(2, column, header)
    detail = [
        ("PO-10", "STYLE-1", "White", 141, (94.8, 109.8, 10, 0.48)),
        ("PO-10", "STYLE-1", "Pink", 60, ("94.80", "109.80", 10, 0.48)),
        ("PO-10", "STYLE-1", "Blue", 86, (94.8, 109.8, 10, 0.48)),
        ("PO-11", "STYLE-1", "White", 14, (94.8, 109.8, 10, 0.48)),
        ("PO-10", "STYLE-1", "Gray", 2, (94.8, 109.8, 10, 0.48)),
        ("PO-10", "STYLE-1", "Red", 2, (94.8, 109.8, 10, 0.50)),
        ("PO-10", "STYLE-2", "Black", 4, (94.8, 109.8, 10, 0.50)),
    ]
    for row, (po, style, color, qty, numbers) in enumerate(detail, start=3):
        for column, value in ((1, po), (2, style), (4, color), (8, qty)):
            sheet.cell(row, column, value)
        for column, number in zip(columns, numbers, strict=True):
            cell = sheet.cell(row, column, number)
            cell.number_format = "0.00"
            cell.border = Border(bottom=Side(style="thin"))
            if width > 1:
                sheet.merge_cells(start_row=row, start_column=column, end_row=row, end_column=column + width - 1)
    sheet["A10"] = "Total"
    sheet["H10"] = 309
    for column, number in zip(columns, (474, 549, 50, 2.44), strict=True):
        sheet.cell(10, column, number)
    formula_sheet = workbook.copy_worksheet(sheet)
    formula_sheet.title = "Invoice Formula"
    formula_sheet["I10"] = "=SUM(I3:I9)"
    workbook.save(invoice)
    del workbook[formula_sheet.title]
    sheet.title = "Packing List"
    workbook.save(packing)
    workbook.close()

    merge_sale_asn_reports(packing, invoice, target, buyer_name="J.LINDEBERG")

    output = load_workbook(target)
    try:
        assert output.sheetnames == ["Commercial Invoice", "Packing List", "Invoice Formula"]
        exported = output["Commercial Invoice"]
        merged = {
            (span.min_col, span.max_col, span.min_row, span.max_row)
            for span in exported.merged_cells.ranges
            if span.min_row != span.max_row
        }
        assert merged == {(column, column + width - 1, 3, 5) for column in columns}
        assert [exported.cell(row, 8).value for row in range(3, 6)] == [141, 60, 86]
        assert [exported.cell(row, 4).value for row in range(3, 6)] == ["White", "Pink", "Blue"]
        assert [exported.cell(3, column).value for column in columns] == [94.8, 109.8, 10, 0.48]
        assert [exported.cell(10, column).value for column in columns] == [474, 549, 50, 2.44]
        assert exported["I3"].number_format == "0.00"
        assert exported["I5"].border.bottom.style == "thin"
        assert output["Packing List"]["I4"].value == "94.80"
        assert output["Invoice Formula"]["I4"].value == "94.80"
        assert output["Invoice Formula"]["I10"].value == "=SUM(I3:I9)"
    finally:
        output.close()
