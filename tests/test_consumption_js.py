"""Chạy thật ``ui/panel/consumption.js`` bằng Node: chọn Style, chạy lại, tiến độ."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parent.parent / "wfx_panel/ui/panel/consumption.js"
node = shutil.which("node")
pytestmark = pytest.mark.skipif(node is None, reason="Cần Node để chạy consumption.js")

HARNESS = r"""
const vm = require("vm");
const elements = {};
const element = () => ({ value: "", textContent: "", innerHTML: "", hidden: false,
  disabled: false, checked: false, indeterminate: false, querySelector: () => element() });
const context = {
  busy: false, calls: [], statuses: [], replies: {},
  $: (selector) => (elements[selector] ||= element()),
  escapeHtml: (value) => String(value).replace(/&/g, "&amp;").replace(/</g, "&lt;"),
  normalizeCatalogSearch: (value) => String(value || "").toLowerCase().trim(),
  setStatus: (tone, text) => context.statuses.push([tone, text]),
  call: async (method, ...args) => {
    context.calls.push([method, ...args]);
    const reply = context.replies[method];
    return typeof reply === "function" ? reply(...args) : reply;
  },
  elements,
};
context.callQuiet = context.call;
vm.createContext(context);
vm.runInContext(__SOURCE__, context);
vm.runInContext(`(async () => { __BODY__ })()`, context).then(
  (value) => console.log(JSON.stringify(value)),
  (error) => { console.error(error); process.exit(1); });
"""

SETUP = """
consumptionFile = { path: 'C:/rq.xlsx', name: 'rq.xlsx' };
setConsumptionStyles([{code:'A1',name:'Vest'},{code:'B2',name:'Pants'},{code:'C3',name:'Vest <b>'}]);
"""


def _run(body: str):
    script = HARNESS.replace("__SOURCE__", json.dumps(SOURCE.read_text(encoding="utf-8")))
    script = script.replace("__BODY__", body.replace("`", "\\`"))
    done = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=30
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_only_chosen_styles_are_sent():
    calls = _run(SETUP + """
    consumptionStyles[1].selected = false;
    $('.consumption-comment').value = ' FOR SMS ';
    await startConsumptionUpload(false);
    return calls;""")
    assert calls == [["start_consumption_upload", "C:/rq.xlsx", "FOR SMS", ["A1", "C3"]]]


def test_retry_and_continue_send_only_what_is_left():
    result = _run(SETUP + """
    applyConsumptionResult({rows:[{code:'a1',status:'uploaded'},{code:'B2',status:'unconfirmed',message:'x'}]});
    const labels = [$('.consumption-start').textContent, $('.consumption-retry').textContent];
    await startConsumptionUpload(true); await startConsumptionUpload(false);
    return {labels, codes: calls.map((item) => item[3]), text: $('.consumption-summary').textContent};""")
    assert result["labels"] == ["Chạy tiếp 1 Style", "Chạy lại 1 dòng lỗi"]
    assert result["codes"] == [["B2"], ["C3"]]
    assert result["text"] == "1 đã upload · 1 chưa rõ kết quả"


def test_choosing_another_file_clears_the_old_results():
    queue = _run(SETUP + """
    applyConsumptionResult({rows:[{code:'A1',status:'uploaded'}]});
    replies.choose_consumption_file = {ok:true, file_path:'C:/new.xlsx', file_name:'new.xlsx'};
    await chooseConsumptionFile();
    return consumptionQueue(false).map((style) => style.code);""")
    assert queue == ["A1", "B2", "C3"]


def test_select_all_only_touches_the_filtered_rows():
    chosen = _run(SETUP + """
    $('.consumption-filter').value = 'vest';
    toggleAllConsumptionStyles({target:{checked:false}});
    return consumptionStyles.filter((style) => style.selected).map((style) => style.code);""")
    assert chosen == ["B2"]


def test_late_progress_does_not_overwrite_the_result():
    text = _run(SETUP + """
    replies.start_consumption_upload = () => {
      updateConsumptionProgress({message:'1/3'});
      const during = $('.consumption-progress').textContent;
      applyConsumptionResult({rows:[]});
      updateConsumptionProgress({message:'2/3'});
      return during;
    };
    const during = await startConsumptionUpload(false);
    return [during, $('.consumption-progress').textContent];""")
    assert text == ["1/3", ""]


def test_a_rejected_form_keeps_the_current_list():
    result = _run(SETUP + """
    replies.choose_consumption_list_file = {ok:true, file_path:'l.xlsx'};
    replies.import_consumption_styles = {ok:false, message:'Sai', errors:['Dòng 2']};
    await importConsumptionStyles();
    return [consumptionStyles.length, consumptionErrors, statuses.at(-1)];""")
    assert result == [3, ["Dòng 2"], ["error", "Sai"]]


def test_names_from_files_are_escaped():
    html = _run(SETUP + "return $('.consumption-list').innerHTML;")
    assert "Vest &lt;b>" in html
