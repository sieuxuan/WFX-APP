"""Upload Consumption chạy trên WFX mô phỏng trong Chromium thật.

Trang mô phỏng dựng lại đúng những gì đo được trên WFX ngày 23/12/2026: folder
đổi vị trí và id theo Style, dòng vừa gắn mang id âm và chỉ được ghi khi Save,
WFX bỏ ký tự đặc biệt khỏi tên file, và phiên hết hạn vẫn còn nguyên menu.
Mọi request đều bị chặn trong test, không chạm WFX thật.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import Error, sync_playwright

from wfx_panel.automation.browser import detect_browser
from wfx_panel.automation.catalog import consumption as flow
from wfx_panel.automation.runtime import AutomationCancelled

HOME = "https://wfx.test/wfx/default.aspx"

UPLOAD_PAGE = """<html><body>
<table id="titlebarFileUploadDownloadTechpack"><tr>
<td class="clsPageTitleBarTitle">Attachments - CONSUMPTION REQ-ALL</td>
<td><div class="clsPageTitleBarToolSave" onclick="Save()">Save</div></td></tr></table>
<div id="divFileUpload"><input type="file" name="txtFileUpload" multiple onchange="Add(this)"></div>
<script>
const config = __CONFIG__;
const grid = {rowTemplate: [{ObjectAttachmentID: '-1', ObjectID: config.folder, Comments: '', Edited: '1'}],
  data: config.rows};
function GetObjGrid(name) { return name === 'FileUploadDownloadTechpack' ? [grid] : null; }
function dialog(kind, text) {
  document.body.insertAdjacentHTML('beforeend', '<div class="dialogMessage"><div class="' + kind +
    '">&nbsp;</div><div class="dialogContentright">' + text + '</div></div>');
}
function Add(input) {
  const name = input.files[0].name;
  setTimeout(() => {
    if (config.reject_upload) return dialog('dialogContentleftError', 'File type is not allowed');
    grid.data.splice(0, 0, {...grid.rowTemplate[0], ObjectAttachmentID: -1,
      UserFileName: name.replace(/[|\\\\{}()[\\]@^$+*?&,]/g, '')});
  }, 60);
}
async function Save() {
  const names = grid.data.map(row => row.UserFileName.toLowerCase());
  if (new Set(names).size !== names.length) {
    alert('Value in column User File Name should not be duplicate.'); return;
  }
  const edited = grid.data.filter(row => row.Edited === '1');
  if (config.silent_save) return;
  const response = await fetch('/save?ID=' + config.article, {method: 'POST', body: JSON.stringify(edited)});
  const answer = await response.json();
  if (answer.error) return dialog('dialogContentleftError', answer.error);
  dialog('dialogContentleftInfo', 'Data saved successfully.');
  grid.data = answer.rows;
}
</script></body></html>"""


class FakeWfx:
    def __init__(self) -> None:
        self.styles: list[dict] = []
        self.files: dict[str, list[dict]] = {}
        self.folders: dict[str, list[str]] = {}
        self.options: dict[str, dict] = {}
        self.saves: list[str] = []
        self.opened: list[str] = []
        self.queries: list[dict] = []
        self.expired_from = 10**9

    def add(self, code, *, season="SS28 SMS", files=(), folders=None, **options):
        article = str(9000 + len(self.styles))
        self.styles.append({
            "ArticleCode": code, "ArticleName": f"NAME {code}", "ArticleID": article,
            "CGID": "77", "Season": season, "DisableCatalogLink": 0,
        })
        self.files[article] = [
            {"ObjectAttachmentID": str(500 + index), "UserFileName": name, "Comments": ""}
            for index, name in enumerate(files)
        ]
        # Vị trí folder khác nhau giữa các Style.
        self.folders[article] = folders or [
            *["MINIMAKER", "PATTERN", "TRIM"][: 1 + len(self.styles) % 3],
            "CONSUMPTION REQ-ALL",
        ]
        self.options[article] = options
        return article

    def names(self, article):
        return [row["UserFileName"] for row in self.files[article]]

    def _api(self, request):
        search = json.loads(request.headers["searchparams"])
        filters = next(
            item["ParamValue"] for item in search
            if item["ParamName"] == "FilterCriteriaModel"
        )
        wanted = {item["colKey"]: item["c1Value"].casefold() for item in filters}
        self.queries.append(wanted)
        rows = [
            style for style in self.styles
            if wanted.get("lnkArticleCode", "") in style["ArticleCode"].casefold()
            and wanted.get("lblSeason", "") in style["Season"].casefold()
        ]
        return {"Status": "Success", "ResponseData": rows[:100]}

    def handle(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path.lower()
        query = parse_qs(parsed.query)
        article = (query.get("ID") or [""])[0]
        if path.endswith("getdata"):
            return route.fulfill(json=self._api(request))
        if path == "/save":
            self.saves.append(article)
            refusal = self.options[article].get("refuse_save")
            if refusal:
                return route.fulfill(json={"error": refusal})
            for row in json.loads(request.post_data):
                saved = {**row, "ObjectAttachmentID": str(900 + len(self.saves)), "Edited": "0"}
                self.files[article].insert(0, saved)
            return route.fulfill(json={"rows": self.files[article]})
        if path.endswith("wfx_articledetail.aspx"):
            self.opened.append(article)
            if len(self.opened) >= self.expired_from:
                body = """<script>alert('Login expired please login again');location.href='/';</script>"""
            else:
                code = next(s["ArticleCode"] for s in self.styles if s["ArticleID"] == article)
                body = f"""<iframe name="ArticleTop" srcdoc="<span id='lblArticleNameValue' title='{code} (x / y)'></span>"></iframe>
                <iframe name="ArticleLeft" src="WFXArticleTechpack.aspx?ID={article}"></iframe>
                <iframe name="ArticleRightBottom" src="about:blank"></iframe>"""
        elif path.endswith("wfxarticletechpack.aspx"):
            items = "".join(
                f"""<li nodeid="{article}{index}"><span onclick="parent.frames['ArticleRightBottom'].location.href=
                'WFXFileUploadDownloadTechpack.aspx?ObjectTypeID={article}{index}&ID={article}'">{name}</span></li>"""
                for index, name in enumerate(self.folders[article])
            )
            body = f'<ul id="0">{items}</ul>'
        elif path.endswith("wfxfileuploaddownloadtechpack.aspx"):
            body = UPLOAD_PAGE.replace("__CONFIG__", json.dumps({
                "folder": query["ObjectTypeID"][0], "article": article,
                "rows": self.files[article], **self.options[article],
            }))
        elif path.endswith("default.aspx"):
            body = """<div id="0003_6200"><a>Catalog</a></div><script>
            sessionStorage.setItem('GUID','g');sessionStorage.setItem('CompanyCode','77400');</script>"""
        else:
            body = "<p>Đăng nhập</p>"
        return route.fulfill(content_type="text/html; charset=utf-8", body=body)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        installed = detect_browser()
        try:
            browser = playwright.chromium.launch(
                headless=True,
                **({"executable_path": installed.path} if installed else {}),
            )
        except Error as error:
            pytest.skip(f"Chưa có Chromium: {str(error).splitlines()[0]}")
        yield browser
        browser.close()


@pytest.fixture
def wfx(browser, monkeypatch):
    fake = FakeWfx()
    context = browser.new_context()
    context.route("**/*", fake.handle)
    # Giống runtime thật: có listener chung nên Playwright không tự đóng alert.
    context.on("dialog", lambda _dialog: None)
    page = context.new_page()
    page.goto(HOME)
    fake.context, fake.page = context, page
    lease = SimpleNamespace(stop=lambda: None)
    monkeypatch.setattr(flow, "sync_playwright", lambda: SimpleNamespace(start=lambda: lease))
    monkeypatch.setattr(flow, "_connect_to_chrome", lambda *_a, **_k: (browser, page))
    monkeypatch.setattr(flow, "_chrome_is_ready", lambda: True)
    yield fake
    context.close()


@pytest.fixture
def rq_file(tmp_path):
    path = tmp_path / "JL SS28 - RQ (v2).xlsx"
    path.write_bytes(b"excel")
    return path


STORED = "JL SS28 - RQ v2.xlsx"


def _run(path, codes, comment="", **kwargs):
    logs: list[str] = []
    result = flow.upload_consumption_file("01", path, codes, comment, logs.append, **kwargs)
    return result, logs


def _statuses(result):
    return {row["code"]: row["status"] for row in result["rows"]}


def test_the_file_and_comment_reach_every_style(wfx, rq_file):
    first, second = wfx.add("SWV0000001"), wfx.add("SKN0000002", files=["old.pdf"])
    wfx.add("SWV00000011")  # Code gần giống không được mở nhầm
    seen, steps = [], []

    result, logs = _run(
        rq_file, ["SWV0000001", "skn0000002"], "FOR SMS",
        on_row=seen.append, progress=lambda *args, **_k: steps.append(args),
    )

    assert result["code"] == "CONSUMPTION_UPLOAD_COMPLETED", (result, logs)
    assert wfx.names(first) == [STORED]
    assert wfx.names(second) == [STORED, "old.pdf"]
    assert wfx.files[first][0]["Comments"] == "FOR SMS"
    assert wfx.opened == [first, second]
    assert [row["code"] for row in seen] == ["SWV0000001", "skn0000002"]
    assert steps[-1][1].endswith("2/2")
    assert wfx.context.pages == [wfx.page], "cửa sổ Style phải được đóng lại"
    assert not any("JL SS28" in line for line in logs), "tên file không được vào log"


def test_running_again_never_adds_a_second_copy(wfx, rq_file):
    article = wfx.add("SWV0000001", files=[STORED.upper()])

    result, _ = _run(rq_file, ["SWV0000001"])

    assert _statuses(result) == {"SWV0000001": "exists"}
    assert result["ok"] and not wfx.saves
    assert len(wfx.files[article]) == 1


def test_one_bad_style_does_not_stop_the_rest(wfx, rq_file):
    wfx.add("SWV0000001", folders=["MINIMAKER"])
    wfx.add("SWV0000002", refuse_save="No permission to save")
    wfx.add("SWV0000003", reject_upload=True)
    good = wfx.add("SWV0000004")

    result, _ = _run(
        rq_file, ["SWV0000001", "SWV0000002", "SWV0000003", "SWV9999999", "SWV0000004"]
    )

    assert result["code"] == "CONSUMPTION_UPLOAD_PARTIAL"
    assert list(_statuses(result).values()) == ["failed"] * 4 + ["uploaded"]
    reasons = [row["message"] for row in result["rows"]]
    assert "không có folder CONSUMPTION" in reasons[0]
    assert "No permission to save" in reasons[1]
    assert "File type is not allowed" in reasons[2]
    assert "Không tìm thấy" in reasons[3]
    assert wfx.names(good) == [STORED]


def test_a_save_without_an_answer_is_checked_on_the_server(wfx, rq_file, monkeypatch):
    monkeypatch.setattr(flow, "SAVE_TIMEOUT_S", 0.5)
    article = wfx.add("SWV0000001", silent_save=True)

    result, _ = _run(rq_file, ["SWV0000001"])

    assert _statuses(result) == {"SWV0000001": "failed"}
    assert "không lưu file" in result["rows"][0]["message"]
    assert result["code"] == "CONSUMPTION_UPLOAD_FAILED"
    assert not wfx.files[article]


def test_an_expired_session_is_seen_even_when_the_menu_is_still_there(wfx, rq_file):
    wfx.add("SWV0000001")
    wfx.expired_from = 1

    result, logs = _run(rq_file, ["SWV0000001"])

    # Chưa Save gì: trả mã để app tự đăng nhập lại rồi chạy lại cả lượt.
    assert result["code"] == "NOT_LOGGED_IN"
    assert any("tải lại tab WFX" in line for line in logs)
    assert not wfx.saves


def test_losing_the_session_midway_keeps_the_progress(wfx, rq_file):
    wfx.add("SWV0000001")
    wfx.add("SWV0000002")
    wfx.expired_from = 2

    result, _ = _run(rq_file, ["SWV0000001", "SWV0000002"])

    assert result["code"] == "CONSUMPTION_SESSION_LOST"
    assert _statuses(result) == {"SWV0000001": "uploaded"}


def test_stop_between_styles_reports_what_was_done(wfx, rq_file, monkeypatch):
    wfx.add("SWV0000001")
    wfx.add("SWV0000002")

    def stop_after_first():
        if wfx.saves:
            raise AutomationCancelled("ACTION_CANCELLED")

    monkeypatch.setattr(flow, "checkpoint", stop_after_first)
    result, _ = _run(rq_file, ["SWV0000001", "SWV0000002"])

    assert result["code"] == "ACTION_CANCELLED"
    assert _statuses(result) == {"SWV0000001": "uploaded"}
    assert wfx.context.pages == [wfx.page]


def test_a_season_larger_than_one_answer_is_split_by_code(wfx):
    for index in range(230):
        wfx.add(f"SWV{index:07d}", season="SS28")
    wfx.add("SKN0000001", season="SS28 SMS")
    wfx.add("SKN0000002", season="FW28")

    result = flow.list_catalog_styles_by_season("01", "SS28", lambda _line: None)

    assert result["ok"] and not result["truncated"]
    assert len(result["styles"]) == 231
    assert result["styles"][0] == {
        "code": "SKN0000001", "name": "NAME SKN0000001", "season": "SS28 SMS",
    }
    assert not wfx.opened, "lấy danh sách không được mở Style nào"


def test_an_incomplete_season_says_so(wfx, monkeypatch):
    monkeypatch.setattr(flow, "MAX_SEASON_QUERIES", 1)
    for index in range(120):
        wfx.add(f"SWV{index:07d}")

    result = flow.list_catalog_styles_by_season("01", "SS28", lambda _line: None)

    assert result["truncated"] and "chưa lấy hết" in result["message"]


def test_a_failed_list_query_keeps_the_technical_reason_in_the_log(wfx, monkeypatch):
    monkeypatch.setattr(flow, "QUERY_TIMEOUT_MS", 1)
    monkeypatch.setattr(wfx, "_api", lambda _request: {"Status": "Fail"})
    logs: list[str] = []

    result = flow.list_catalog_styles_by_season("01", "SS28", logs.append)

    assert result["code"] == "CONSUMPTION_SEASON_FAILED"
    assert "GetData" not in result["message"]
    assert any("GetData" in line for line in logs)


def test_an_unknown_season_is_a_normal_answer(wfx):
    wfx.add("SWV0000001")
    result = flow.list_catalog_styles_by_season("01", "SS99", lambda _line: None)
    assert result["code"] == "CONSUMPTION_SEASON_EMPTY"


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["MINIMAKER", "Consumption Req-All"], "Consumption Req-All"),
        (["CONSUMPTION REQ-KNIT", "CONSUMPTION REQ-ALL"], "CONSUMPTION REQ-ALL"),
        (["CONSUMPTION REQ-KNIT", "CONSUMPTION REQ-WOVEN"], None),
        (["CONSUMPTION REPORT"], None),
    ],
)
def test_the_folder_is_chosen_by_name_and_never_guessed(names, expected):
    folders = [{"id": str(index), "name": name} for index, name in enumerate(names)]
    if expected is None:
        with pytest.raises(flow._StyleFailure, match="CONSUMPTION"):
            flow.pick_consumption_folder(folders)
    else:
        assert flow.pick_consumption_folder(folders)["name"] == expected


def test_the_flow_never_touches_delete():
    source = Path(flow.__file__).read_text(encoding="utf-8")
    assert "Delete" not in source
