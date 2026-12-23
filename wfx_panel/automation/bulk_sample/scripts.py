"""JavaScript chạy trong frame ``WFXSR.aspx`` (form Sample Order của WFX).

Đo trên WFX thật ngày 23/12/2026. Form giữ dữ liệu trong các object toàn cục
``objsectionSR``/``objsectionSRDetail``; dropdown chỉ nạp option sau
``mousedown``; ô Qty và ngày được chính WFX ghi bằng ``$(grid).UpdateCell``.
"""

from __future__ import annotations

# Ghi lại câu WFX báo (hộp thoại HTML) để câu lỗi trong app nói đúng lý do.
WATCH_MESSAGES_JS = """() => {
  if (window.__wfxSampleMessages) return;
  window.__wfxSampleMessages = [];
  const original = window.showDialogMessage;
  if (typeof original !== 'function') return;
  window.showDialogMessage = function (type, title, text) {
    window.__wfxSampleMessages.push(String(text || title || ''));
    return original.apply(this, arguments);
  };
}"""

TAKE_MESSAGES_JS = """() => (window.__wfxSampleMessages || []).splice(0)
  .map(text => text.replace(/<[^>]*>/g, ' ').replace(/\\s+/g, ' ').trim())
  .filter(Boolean)"""

FORM_STATE_JS = """() => {
  const data = objsectionSR.data.JsonData[0];
  return {
    division: String(data.ExecutionDivisionCode ?? ''),
    article_id: String(data.ArticleID ?? ''),
  };
}"""

SEARCH_STYLE_JS = """() => {
  objsectionStyleList.gridStyleList = undefined;
  document.getElementById('btnCopyArticle').click();
}"""

STYLE_ROWS_JS = """() => {
  const rows = objsectionStyleList.gridStyleList?.data;
  return rows ? rows.map(row => ({
    id: String(row.StyleID ?? ''), code: String(row.StyleCode ?? '').trim(),
    reference: String(row.BuyerStyleRef ?? '').trim(),
  })) : null;
}"""

COPY_STYLE_JS = """styleId => {
  const radio = [...document.querySelectorAll('#sectionStyleList #rdSelect')]
    .find(item => item.value === styleId);
  if (!radio) return 'radio';
  radio.click();
  radio.checked = true;
  const more = document.querySelector(`#sectionStyleList div[onclick*="'More'"]`);
  if (!more) return 'more';
  more.click();
  return '';
}"""

COPY_STYLE_MENU_JS = """() => {
  const item = document.querySelector("[onclick*='mnuCopyStyleForSWN']");
  if (!item) return false;
  item.click();
  return true;
}"""

# Chọn option theo nhãn; ``donotopen`` để select2 của WFX không bung danh sách.
SELECT_JS = """({id, wanted, single}) => {
  const clean = text => String(text || '').normalize('NFC').replace(/\\s+/g, ' ').trim();
  const same = text => wanted.some(item =>
    clean(item).toLowerCase() === clean(text).toLowerCase());
  const field = document.getElementById(id);
  if (!field) return {status: 'missing'};
  field.setAttribute('donotopen', '1');
  field.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
  const options = [...field.options].filter(option =>
    option.value && option.value !== '0' && !/^\\[/.test(clean(option.text)));
  if (!options.length) return {status: 'waiting'};
  const option = options.find(item => same(item.text) || same(item.value))
    || (single && options.length === 1 ? options[0] : null);
  if (!option) return {status: 'absent', options: options.map(item => clean(item.text))};
  if (field.value !== option.value) {
    field.value = option.value;
    field.dispatchEvent(new Event('change', {bubbles: true}));
  }
  return {status: field.value === option.value ? 'ok' : 'waiting', text: clean(option.text)};
}"""

SELECTED_TEXT_JS = """id => {
  const field = document.getElementById(id);
  const chosen = field?.value && field.value !== '0' ? field.selectedOptions[0] : null;
  return String(chosen?.text || '').replace(/\\s+/g, ' ').trim();
}"""

SIZES_JS = """wanted => {
  const field = document.getElementById('ddlSize');
  if (!field) return {status: 'missing'};
  field.dispatchEvent(new MouseEvent('mousedown', {bubbles: true}));
  const items = [...document.querySelectorAll('#ddlSizeListItems .clsMultiSelectContent')]
    .map(item => ({box: item.querySelector('input'), text: item.textContent.trim()}));
  if (!items.length) return {status: 'waiting'};
  const lost = [];
  const codes = wanted.map(size => {
    const item = items.find(entry => [entry.text, entry.box.value]
      .some(text => text.toLowerCase() === size.toLowerCase()));
    if (!item) lost.push(size);
    return item?.box.value;
  });
  if (lost.length) return {status: 'absent', lost, options: items.map(item => item.text)};
  for (const {box} of items) {
    if (box.checked !== codes.includes(box.value)) box.click();
  }
  const read = () => String($('#ddlSize').GetMultiSelectValue() || '')
    .split(',').map(item => item.trim()).filter(Boolean).sort().join(',');
  if (read() !== [...codes].sort().join(',')) {
    $('#ddlSize').SelectMultiSelectValue(codes.join(','));
  }
  const grid = objsectionSRDetail.gridSRDetail;
  const ready = () => codes.every(code =>
    grid.rowTemplate[0]['MyQty' + code] !== undefined);
  if (!ready()) ddlSizeOnChange(field);
  const list = document.getElementById('ddlSizeListItems');
  if (list) list.style.display = 'none';
  return {status: ready() && read() === [...codes].sort().join(',') ? 'ok' : 'waiting', codes};
}"""

OPEN_TYPES_JS = """() => {
  objsectionPartySampleType.gridPartySampleType = undefined;
  document.querySelector(`div[onclick*="'Add','sectionSRDetail'"]`).click();
}"""

PICK_TYPE_JS = """wanted => {
  const clean = text => String(text || '').replace(/\\s+/g, ' ').trim().toLowerCase();
  const rows = objsectionPartySampleType.gridPartySampleType?.data;
  if (!rows) return {status: 'waiting'};
  const boxes = [...document.querySelectorAll('#sectionPartySampleType #chkSelector')];
  if (boxes.length !== rows.length) return {status: 'waiting'};
  const index = rows.findIndex(row => clean(row.SampleTypeName || row.SampleType) === clean(wanted));
  if (index < 0) {
    return {status: 'absent', options: rows.map(row => row.SampleTypeName || row.SampleType)};
  }
  if (!boxes[index].checked) boxes[index].click();
  document.querySelector(`#sectionPartySampleType div[onclick*="'Ok'"]`).click();
  return {status: 'ok', type_id: String(rows[index].SampleTypeID)};
}"""

ROW_COUNT_JS = """() => objsectionSRDetail.gridSRDetail.data.length"""

# Các dòng dữ liệu của bảng chi tiết, cùng thứ tự với ``gridSRDetail.data``.
_ROWS = """
  const grid = objsectionSRDetail.gridSRDetail;
  const rows = [...document.querySelectorAll('#gridSRDetail_tblGridContent tr.trContent')]
    .filter(row => row.querySelector('[id="colColor"]'));
"""

ADD_COLOR_ROW_JS = f"""index => {{{_ROWS}
  const button = rows[index]?.querySelector('#imgAddRow');
  if (!button) return false;
  button.click();
  return true;
}}"""

COLOR_JS = f"""({{index, wanted}}) => {{{_ROWS}
  const clean = text => String(text || '').normalize('NFC').replace(/\\s+/g, ' ').trim().toLowerCase();
  const cell = rows[index]?.querySelector('[id="colColor"]');
  if (!cell) return {{status: 'waiting'}};
  let field = cell.querySelector('select');
  if (!field) {{
    cell.querySelector('#lblColor')?.click();
    field = cell.querySelector('select');
    if (!field) return {{status: 'waiting'}};
  }}
  field.setAttribute('donotopen', '1');
  field.dispatchEvent(new MouseEvent('mousedown', {{bubbles: true}}));
  const options = [...field.options].filter(option => option.value.includes('^'));
  if (!options.length) return {{status: 'waiting'}};
  const matches = options.filter(option => {{
    const [code, ...name] = option.value.split('^');
    return [code, name.join('^'), option.text].some(text => clean(text) === clean(wanted));
  }});
  if (matches.length !== 1) {{
    return {{status: matches.length ? 'ambiguous' : 'absent',
      options: (matches.length ? matches : options).map(option => option.text.trim())}};
  }}
  const [code] = matches[0].value.split('^');
  if (String(grid.data[index].ColorCode ?? '') !== code) {{
    field.value = matches[0].value;
    field.dispatchEvent(new Event('change', {{bubbles: true}}));
    $(grid).SaveGridFocusedCell();
  }}
  return {{status: String(grid.data[index].ColorCode ?? '') === code ? 'ok' : 'refused', code}};
}}"""

LINE_JS = """({index, dates, quantities}) => {
  const grid = objsectionSRDetail.gridSRDetail;
  for (const [column, value] of Object.entries(dates)) {
    $(grid).UpdateCell(index, column, value, value);
  }
  for (const [column, value] of Object.entries(quantities)) {
    $(grid).UpdateCell(index, column, value, value);
  }
  UpdateTotalSizeQty(index);
  UpdateBuyerDeliveryDate();
}"""

# Sample Type có tính phí Buyer thì mọi dòng Color đều cần giá khác 0.
CHARGE_JS = """price => {
  const grid = objsectionSRDetail.gridSRDetail;
  const rows = grid.data.map((row, index) => ({row, index}))
    .filter(item => item.row.ChargeableToBuyer === 'Yes');
  if (price) {
    rows.forEach(item => $(grid).UpdateCell(item.index, 'colBuyerChargeablePrice', price, price));
  }
  return rows.every(item => Number(item.row.BuyerChargeablePrice || 0) > 0
    && (!price || Number(item.row.BuyerChargeablePrice) === Number(price)));
}"""

FILL_TEXT_JS = """({id, value}) => {
  const field = document.getElementById(id);
  if (!field) return false;
  field.value = value;
  field.dispatchEvent(new Event('input', {bubbles: true}));
  field.dispatchEvent(new Event('change', {bubbles: true}));
  return field.value === value;
}"""

READ_BACK_JS = """codes => {
  const text = id => {
    const field = document.getElementById(id);
    if (!field) return '';
    return String(field.options ? field.selectedOptions[0]?.text || '' : field.value)
      .replace(/\\s+/g, ' ').trim();
  };
  const header = objsectionSR.data.JsonData[0];
  return {
    division: String(header.ExecutionDivisionCode ?? ''),
    article_id: String(header.ArticleID ?? ''),
    md_remark: text('ddlGender'),
    embroidery: text('ddlEmbroidaryType'),
    assign_to: text('ddlAssignUserName'),
    sample_category: text('ddlSampleCategory'),
    buyer_remarks: text('txtBuyerRemarks'),
    comments: text('txtRemarks'),
    sizes: String($('#ddlSize').GetMultiSelectValue() || '')
      .split(',').map(item => item.trim()).filter(Boolean).sort(),
    rows: objsectionSRDetail.gridSRDetail.data.map(row => ({
      type_id: String(row.SampleTypeID ?? ''),
      color_code: String(row.ColorCode ?? ''),
      buyer_date: String(row.BuyerRequiredDate ?? ''),
      my_date: String(row.SupplierRequiredDate ?? ''),
      rm_date: String(row.PriorityDate ?? ''),
      total: Number(row.TotalQty || 0),
      quantities: Object.fromEntries(codes.map(code => [code, [
        Number(row['BuyerQty' + code] || 0), Number(row['MyQty' + code] || 0),
      ]])),
    })),
  };
}"""

# Hàm kiểm tra của chính WFX, chỉ đọc form, không gửi lệnh lưu.
VALIDATE_JS = """() => Boolean(ValidateSRData('Save'))"""

# Kết quả lưu nằm ở cửa sổ ngoài vì frame form chuyển sang Sample List ngay sau
# khi lưu xong. ``called`` sai nghĩa là WFX chưa hề gửi lệnh lưu.
SAVE_DRAFT_JS = """() => {
  const state = {called: false, done: false, error: '', id: ''};
  const store = () => { window.top.__wfxSampleSave = JSON.stringify(state); };
  store();
  const button = document.querySelector(`div[onclick*="'SaveDraft'"]`);
  if (!button) return false;
  const original = window.GetAjaxJsonData;
  window.GetAjaxJsonData = function (url) {
    if (!/HdlrWFXSR\\.ashx.*MethodName=SaveData/i.test(String(url))) {
      return original.apply(this, arguments);
    }
    state.called = true;
    store();
    const answer = original.apply(this, arguments);
    if (Array.isArray(answer) && answer[0] && 'errorMsg' in answer[0]) {
      state.done = true;
      state.error = String(answer[0].errorMsg || '');
      state.id = String(answer[0].SRMainID ?? '');
      store();
    }
    return answer;
  };
  setTimeout(() => {
    try { button.click(); } finally { state.clicked = true; store(); }
  }, 0);
  return true;
}"""

SAVE_STATE_JS = """() => JSON.parse(window.top.__wfxSampleSave || 'null')"""
