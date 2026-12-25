"""Form New Sample Order mô phỏng, chạy trong Chromium thật.

Dựng lại những gì đo được trên WFX ngày 23/12/2026: dropdown chỉ có option sau
``mousedown``, danh sách Style lặp theo từng Sample cũ, Copy Style gắn
``ArticleID``, cột Qty sinh theo Size, và Save gửi một lệnh đồng bộ rồi chuyển
frame sang Sample List.
"""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

HOME = "https://wfx.test/wfx/default.aspx"
NEW_XPATH = '//*[@id="0004_0056_0010"]/a'

HOME_PAGE = """<html><body>
<li id="0004_0056_0010"><a target="body"
 href="/WFXBase4.0/WFXSR.aspx?SampleStage=Sampling&Action=New">New</a></li>
<iframe name="body" src="/blank" style="width:1200px;height:700px"></iframe>
</body></html>"""

FORM_PAGE = """<html><body>
<div onclick="Save('SaveDraft')" data-x="1">Save Draft</div>
<input id="txtArticleCode"><input type="button" id="btnCopyArticle" onclick="Search()">
<select id="ddlProductSubCategory" onmousedown="Bind(this, ['PANTS - MEN PANTS', 'TOP - TEE'])"></select>
<select id="ddlGender" onmousedown="if (ddlProductSubCategory.value) Bind(this, config.remarks)"><option value="">[Select]</option></select>
<select id="ddlEmbroidaryType"><option value="">[Select]</option>
 <option value="17">YES</option><option value="18">NO</option></select>
<select id="ddlMyCompanyAddress" onmousedown="Bind(this, config.addresses)"></select>
<select id="ddlInvoicingCompany" onmousedown="if (grid.data.length) Bind(this, ['My Company'])"></select>
<select id="ddlAssignUserName" onmousedown="Bind(this, ['PatternDesign', 'TechQC'])"></select>
<select id="ddlSampleCategory" onmousedown="Bind(this, ['Marketing'])"></select>
<textarea id="txtBuyerRemarks"></textarea><textarea id="txtRemarks"></textarea>
<input id="ddlSize" readonly onmousedown="BindSizes()">
<div id="sectionStyleList"></div><div id="menu"></div>
<div onclick="DoToolBarAction('Add','sectionSRDetail')">Add</div>
<div id="sectionPartySampleType"></div>
<table id="gridSRDetail_tblGridContent"></table>
<script>
const config = __CONFIG__;
const DoToolBarAction = (action, section) => {
  if (action === 'Add') OpenTypes();
  if (action === 'More') document.getElementById('menu').innerHTML =
    `<a onclick="CopyStyle('mnuCopyStyleForSWN')">Copy Style</a>`;
  if (action === 'Ok') AddTypes();
  if (action === 'SaveDraft') Save();
};
document.querySelector('[data-x]').setAttribute('onclick', "DoToolBarAction('SaveDraft','titlebarSR')");
var objsectionSR = {data: {JsonData: [{ExecutionDivisionCode: config.division, ArticleID: 0}]}};
var objsectionStyleList = {}, objsectionPartySampleType = {};
var grid = {data: [], rowTemplate: [{}]};
var objsectionSRDetail = {gridSRDetail: grid};
const COLUMNS = {colBuyerRequiredDate: 'BuyerRequiredDate', colMyRequiredDate: 'SupplierRequiredDate',
  colPriorityDate: 'PriorityDate'};
let selected = [];
function $(target) {
  return {
    GetMultiSelectValue: () => selected.join(','),
    SelectMultiSelectValue: value => { selected = value.split(','); },
    SaveGridFocusedCell: () => {},
    UpdateCell: (index, column, value) => {
      grid.data[index][COLUMNS[column] || column.slice(3)] = value; Draw();
    },
  };
}
function Bind(field, items) {
  if (field.dataset.bound) return;
  field.dataset.bound = '1';
  field.innerHTML = '<option value="">[Select]</option>'
    + items.map((text, i) => `<option value="${i + 1}">${text}</option>`).join('');
}
function showDialogMessage(type, title, text) { window.lastMessage = text; }
function Search() {
  const wanted = document.getElementById('txtArticleCode').value.toLowerCase();
  objsectionSR.data.JsonData[0].ArticleID = -1;
  setTimeout(() => {
    const rows = config.styles.filter(row => row.BuyerStyleRef.toLowerCase() === wanted);
    objsectionStyleList.gridStyleList = {data: rows};
    document.getElementById('sectionStyleList').innerHTML =
      `<div onclick="DoToolBarAction('More','sectionStyleList')">More</div>`
      + rows.map(row => `<input type="radio" name="s" id="rdSelect" value="${row.StyleID}">`).join('');
  }, 50);
}
function CopyStyle() {
  const id = document.querySelector('#rdSelect:checked').value;
  objsectionSR.data.JsonData[0].ArticleID = config.wrong_article || Number(id);
  if (!config.no_sub_category) {
    Bind(ddlProductSubCategory, ['PANTS - MEN PANTS', 'TOP - TEE']);
    ddlProductSubCategory.value = '1';
  }
}
function OpenTypes() {
  const rows = config.types.map(([SampleTypeID, SampleTypeName]) => ({SampleTypeID, SampleTypeName}));
  objsectionPartySampleType.gridPartySampleType = {data: rows};
  document.getElementById('sectionPartySampleType').innerHTML =
    rows.map(() => '<input type="checkbox" id="chkSelector">').join('')
    + `<div onclick="DoToolBarAction('Ok','sectionPartySampleType')">OK</div>`;
}
function Blank(kind, type) {
  return {RowType: kind, SampleTypeID: type, ColorCode: '', ColorName: '', TotalQty: 0,
    BuyerRequiredDate: '', SupplierRequiredDate: '', PriorityDate: '',
    ChargeableToBuyer: config.chargeable ? 'Yes' : 'No', BuyerChargeablePrice: ''};
}
function AddTypes() {
  document.querySelectorAll('#sectionPartySampleType #chkSelector').forEach((box, i) => {
    if (box.checked) grid.data.push(Blank('OrderRow', config.types[i][0]));
  });
  Draw();
}
function AddRow(index) {
  grid.data.splice(index + 1, 0, Blank('ColorRow', grid.data[index].SampleTypeID)); Draw();
}
function Draw() {
  document.getElementById('gridSRDetail_tblGridContent').innerHTML = grid.data.map((row, i) =>
    `<tr class="trContent"><td><img id="imgAddRow" onclick="AddRow(${i})"></td>
     <td id="colColor"><span id="lblColor" onclick="EditColor(this, ${i})">${row.ColorName}</span></td></tr>`).join('');
}
function EditColor(label, index) {
  label.outerHTML = `<select id="ddlColor" onmousedown="BindColors(this)" onchange="PickColor(this, ${index})"></select>`;
}
function BindColors(field) {
  if (field.options.length) return;
  field.innerHTML = '<option value="">[Select]</option>' + config.colors.map(([code, name]) =>
    `<option value="${code}^${name}">${name}(${code})</option>`).join('');
}
function PickColor(field, index) {
  const [code, name] = field.value.split('^');
  if (config.unapproved === code
      && !confirm('Selected color is not approved. Are you sure you want to select this color?')) return;
  Object.assign(grid.data[index], {ColorCode: code, ColorName: name}); Draw();
}
function BindSizes() {
  if (document.getElementById('ddlSizeListItems')) return;
  document.body.insertAdjacentHTML('beforeend', '<div id="ddlSizeListItems">' + config.sizes.map(size =>
    `<li class="clsMultiSelectContent"><input type="checkbox" value="${size}" onclick="PickSize(this)"><a>${size}</a></li>`)
    .join('') + '</div>');
}
function PickSize(box) {
  selected = selected.filter(size => size !== box.value);
  if (box.checked) selected.push(box.value);
}
function ddlSizeOnChange() {
  selected.forEach(size => { grid.rowTemplate[0]['MyQty' + size] = 0; });
}
function UpdateTotalSizeQty(index) {
  const row = grid.data[index];
  row.TotalQty = selected.reduce((sum, size) =>
    sum + Number(row['MyQty' + size] || 0) + Number(row['BuyerQty' + size] || 0), 0).toFixed(0);
}
function UpdateBuyerDeliveryDate() {}
function ValidateSRData() {
  if (config.invalid) { showDialogMessage(1, 'Error', config.invalid); return false; }
  return true;
}
function GetAjaxJsonData(url) {
  const request = new XMLHttpRequest();
  request.open('POST', '/save?' + url.split('?')[1], false);
  request.send(JSON.stringify({article: objsectionSR.data.JsonData[0].ArticleID, rows: grid.data}));
  try { return JSON.parse(request.responseText); } catch (error) { return request.responseText; }
}
function Save() {
  if (config.confirm_save && !confirm(config.confirm_save)) return;
  const answer = GetAjaxJsonData('HdlrWFXSR.ashx?GUID=g&MethodName=SaveData&Action=Save');
  if (answer[0].errorMsg) return showDialogMessage(1, 'Error', answer[0].errorMsg);
  location.href = '/WFXERPAg/wfxsales/wfxsrlist';
}
</script></body></html>"""


class FakeSampleWfx:
    def __init__(self) -> None:
        self.config = {
            "division": "7740001",
            "remarks": ["PATTERN", "PATTERN + FABRIC + TRIM"],
            "addresses": ["PSHK-KOWLOON-BILL-ADD", "888-Thanh Hoa-888"],
            "styles": [
                {"StyleID": 7740013834, "StyleCode": "SWV0005057", "BuyerStyleRef": "1500178"},
                {"StyleID": 7740015764, "StyleCode": "SWV0005789", "BuyerStyleRef": "1500178"},
                {"StyleID": 7740015764, "StyleCode": "SWV0005789", "BuyerStyleRef": "1500178"},
            ],
            "types": [["1", "1ST Proto Sample"], ["26", "Bulk Consumption"], ["27", "3D Sample"]],
            "colors": [["0000", "WHITE"], ["0001", "BLACK"], ["0002", "BLACK"]],
            "sizes": ["S", "M", "33/32"],
        }
        self.saves: list[dict] = []
        self.forms_opened = 0
        self.save_answer: object = [{"errorMsg": "", "SRMainID": "10400"}]
        self.login_expired = False

    def handle(self, route) -> None:
        request = route.request
        path = urlsplit(request.url).path.casefold()
        if path == "/save":
            assert parse_qs(urlsplit(request.url).query)["Action"] == ["Save"]
            self.saves.append(json.loads(request.post_data))
            answer = self.save_answer
            return route.fulfill(
                content_type="application/json",
                body=answer if isinstance(answer, str) else json.dumps(answer),
            )
        body = "<html><body></body></html>"
        if path.endswith("default.aspx"):
            body = HOME_PAGE
        elif path.endswith("wfx_basesetting.aspx"):
            # Đổi Division xong, một script riêng của WFX mở lại trang vừa dùng;
            # Catalog thì nằm luôn trong document này, không chuyển đi đâu.
            body = "<table id='catalog'></table>" if "catalog" in request.url else (
                "<script>setTimeout(() => location.replace("
                "'/WFXBase4.0/WFXSR.aspx?SampleStage=Sampling&GUID=old'), 700)</script>"
                "<script>window.location.href='#reopening'</script>"
            )
        elif path.endswith("wfxsr.aspx") and "Action=New" in request.url:
            # Trang tạm trông y hệt form thật, rồi WFX chuyển sang URL có GUID.
            body = FORM_PAGE.replace("__CONFIG__", json.dumps(self.config)) + (
                "<script>setTimeout(() => location.replace("
                "'/WFXBase4.0/WFXSR.aspx?SampleStage=Sampling&GUID=new'), 500)</script>"
            )
        elif path.endswith("wfxsr.aspx"):
            self.forms_opened += 1
            body = (
                "<script>alert('Login expired please login again')</script>"
                if self.login_expired
                else FORM_PAGE.replace("__CONFIG__", json.dumps(self.config))
            )
        return route.fulfill(content_type="text/html; charset=utf-8", body=body)
