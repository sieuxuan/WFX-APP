"""Chạy production flow trên WFX mô phỏng; mọi request bị chặn trong test.

Không kết nối phiên WFX thật. Có thể skip khi máy chạy test chưa cài Chromium.
"""

from __future__ import annotations

import html
import json
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import Error, sync_playwright

from wfx_panel.automation import gdn_cancel as flow
from wfx_panel.automation.browser import detect_browser

SEARCH = "https://wfx.test/wfx/wfx_BaseSetting.aspx?MenuName=mnuGDNSearch"
BARE_SEARCH = "https://wfx.test/wfx/wfx_StockGDISearch.aspx?Type=GDNList"

SEARCH_HTML = """<form method="post" action="wfx_StockGDIList.aspx?Type=GDNList&Page=1">
<a href="javascript:PostParameters()">Search</a>
<a href="javascript:document.forms[0].reset();StartUp();">Undo</a>
<select id="cboDefaultSiteCode" name="site"><option value="OTHER">Other Site</option>
<option value="PSGTW">GIAO THUY WAREHOUSE</option></select>
<input id="chk_0" type="checkbox" checked>
<input id="chk_6" type="checkbox" checked><input id="chk_8" type="checkbox" checked>
<input id="chk_7" type="checkbox" onclick="document.getElementById('txtToGDNNum').value='';
    if(!document.getElementById('txtFromGDNNum').value) this.checked=false;">
<input id="txtFromGDNNum" name="first"><input id="txtToGDNNum" name="last">
<input id="chk_27" type="checkbox" checked>
<select id="chkStatus" multiple><option>Open</option><option>Closed</option><option>Cancelled</option></select>
<a href="#" onclick="SelectAll('chkStatus','chk_27');return false;">All</a>
</form><script>
function StartUp() {}
function SelectAll(id) { for(const o of document.getElementById(id).options) o.selected=true; }
function PostParameters() { document.forms[0].submit(); }
</script>"""


def test_real_browser_flow_cancels_two_pages_and_skips_cancelled_on_rerun(monkeypatch):
    state = {"gdn": set(), "gdi": set(), "writes": [], "searches": [], "pages": []}

    def route_request(route):
        request = route.request
        parsed = urlsplit(request.url)
        query = parse_qs(parsed.query)
        path = parsed.path.lower()
        body = parse_qs(request.post_data or "")
        if path.endswith(("wfx_basesetting.aspx", "wfx_stockgdisearch.aspx")):
            content = SEARCH_HTML
        elif path.endswith("wfx_stockgdilist.aspx"):
            page_no = int(query.get("Page", ["1"])[0])
            state["pages"].append(page_no)
            if "first" in body:
                state["searches"].append(body)
            indexes = [1, 2] if page_no == 1 else [3]
            rows = []
            for index in indexes:
                status = "Cancelled" if index in state["gdi"] else "Open"
                deleted = "clsDeleted" if index in state["gdn"] else "clsDataLabel"
                rows.append(f"""<tr><td>{status}</td><td>
                <a onclick="GDIView({index}, 'POO[E-]', 999);" href="#">DI-{index}</a></td><td>
                <a onclick="GDNView({index});" class="{deleted}" href="#">D-PSW-26-{25835 + index}</a>
                </td></tr>""")
            pager = f"Showing ({1 if page_no == 1 else 3} - {2 if page_no == 1 else 3}) of 3"
            next_link = '<a href="#" onclick="Next();return false;">NEXT</a>' if page_no == 1 else ""
            content = f"""<form method="post" action="wfx_StockGDIList.aspx?Type=GDNList&Page={page_no}">
            <select id="cboDefaultSiteCode"><option value="PSGTW">GIAO THUY WAREHOUSE</option></select>
            <a href="{BARE_SEARCH}">Search</a><p>{pager}</p>{next_link}
            <table>{''.join(rows)}</table></form><script>
            function GDNView(id) {{ window.open('wfx_StockGDNView.aspx?StockGDNID='+id, 'gdn'); }}
            function GDIView(id) {{ window.open('wfx_StockGDIView.aspx?StockGDIID='+id, 'gdi'); }}
            function Next() {{ const u=new URL(document.forms[0].action); u.searchParams.set('Page','2');
                document.forms[0].action=u.href; document.forms[0].submit(); }}
            </script>"""
        elif path.endswith("wfx_txncancelremarks.aspx"):
            content = """<textarea id="txtRemarks"></textarea>
            <a href="#" onclick="submitRemarks();return false;">OK</a><script>
            function submitRemarks() {
                const form=parent.document.forms[0];
                form.querySelector('[name=reason]').value=document.getElementById('txtRemarks').value;
                const url=new URL(form.action); url.searchParams.set('Event','Cancel');
                form.action=url.href; form.submit();
            }</script>"""
        elif path.endswith(("wfx_stockgdnview.aspx", "wfx_stockgdiview.aspx")):
            kind = "gdn" if path.endswith("wfx_stockgdnview.aspx") else "gdi"
            kind_upper = kind.upper()
            index = int(query[f"Stock{kind_upper}ID"][0])
            if query.get("Event") == ["Cancel"]:
                assert body.get("reason") == ["x"]
                if kind == "gdi":
                    assert index in state["gdn"], "GDI không được hủy trước GDN"
                state[kind].add(index)
                state["writes"].append((kind, index))
            number = f"D-PSW-26-{25835 + index}" if kind == "gdn" else f"DI-{index}"
            button = f'<a href="#" onclick="cancelDoc();return false;">Cancel {kind_upper}</a>' if index not in state[kind] else ""
            content = f"""<p>{html.escape(number)}</p>{button}
            <form method="post" action="wfx_Stock{kind_upper}View.aspx?Stock{kind_upper}ID={index}">
            <input name="reason" type="hidden"></form><script>
            function cancelDoc() {{ if(confirm('Cancel?')) {{
                const iframe=document.createElement('iframe'); iframe.id='frameStock{kind_upper}View';
                iframe.src='wfx_TXNCancelRemarks.aspx?FromPage={kind_upper}&Event=Cancel';
                document.body.append(iframe); }} }}
            </script>"""
            if kind == "gdi" and index in state[kind]:
                content += "<script>window.opener.document.forms[0].submit();window.close();</script>"
        else:
            content = "<p>Tab người dùng</p>"
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=content)

    with sync_playwright() as playwright:
        installed = detect_browser()
        try:
            browser = playwright.chromium.launch(
                headless=True, **({"executable_path": installed.path} if installed else {})
            )
        except Error as error:
            pytest.skip(f"Chưa có Chromium để chạy WFX mô phỏng: {str(error).splitlines()[0]}")
        try:
            context = browser.new_context()
            context.route("**/*", route_request)
            page = context.new_page()
            page.goto(BARE_SEARCH)
            unrelated = context.new_page()
            unrelated.goto("https://wfx.test/unrelated")
            lease = SimpleNamespace(stop=lambda: None)
            monkeypatch.setattr(flow, "sync_playwright", lambda: SimpleNamespace(start=lambda: lease))
            monkeypatch.setattr(flow, "_active_wfx_page", lambda *_a: (browser, page))
            logs = []
            result = flow.run_gdn_cancel("PSGTW", "D-PSW-26-25836", "D-PSW-26-25838", logs.append)
            assert result["ok"], json.dumps({"result": result, "logs": logs}, ensure_ascii=True)
            assert result["rows_completed"] == 3
            assert state["writes"] == [("gdn", 1), ("gdi", 1), ("gdn", 2), ("gdi", 2), ("gdn", 3), ("gdi", 3)]
            assert state["searches"][0] == {"site": ["PSGTW"], "first": ["D-PSW-26-25836"], "last": ["D-PSW-26-25838"]}
            assert not unrelated.is_closed()
            assert len(context.pages) == 2
            assert 2 in state["pages"]
            again = flow.run_gdn_cancel("PSGTW", "D-PSW-26-25836", "D-PSW-26-25838", lambda _line: None)
            assert again["ok"], again
            assert len(state["writes"]) == 6, "Chứng từ đã hủy không được gửi Cancel lại"
            # Cùng JavaScript đọc bảng với dữ liệu rowspan thật trong Chromium.
            page.set_content("""<select id="cboDefaultSiteCode"><option value="PSGTW">Site</option></select>
                <p>Showing (1 - 1) of 1</p><table>
                <tr><td rowspan="2">Open</td><td rowspan="2"><a onclick="GDIView(10, 'POO', 20);">DI-10</a></td>
                <td><a onclick="GDNView(1);">D-PSW-26-25836</a></td></tr>
                <tr><td><a onclick="GDNView(2);" class="clsDeleted">D-PSW-26-25837</a></td></tr></table>""")
            scanned = page.evaluate(flow._LIST_JS)
            assert [row["gdi_id"] for row in scanned["rows"]] == ["10", "10"]
            assert [row["cancelled"] for row in scanned["rows"]] == [False, True]
            assert json.dumps(scanned)  # kết quả chỉ gồm dữ liệu, không còn node DOM
        finally:
            browser.close()
