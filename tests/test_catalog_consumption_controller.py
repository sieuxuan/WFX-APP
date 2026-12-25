"""Controller Upload Consumption: danh sách Style, kiểm tra file và tiến độ."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from wfx_panel import run_policy
from wfx_panel.controllers import catalog_consumption
from wfx_panel.controllers.catalog_consumption import ConsumptionUploadController
from wfx_panel.workbooks.consumption import ConsumptionListRow

LIBRARY = [
    ("SWV1", "CLINTON VEST"),
    ("SWV2", "CLINTON VEST LONG"),
    ("SKN3", "ACE PANTS"),
    ("SKN4", "ACE PANTS"),
]


class Login:
    """Mỗi phần tử ``script`` là kết quả của một lượt automation."""

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls: list[tuple] = []

    def list_catalog_styles_by_season(self, category, season, log):
        self.calls.append((category, season))
        return {"ok": True, "code": "CONSUMPTION_STYLES_READY", "styles": []}

    def upload_consumption_file(
        self, category, path, codes, comment, log, *, progress, on_row
    ):
        self.calls.append((category, path.name, path.read_bytes(), list(codes), comment))
        step = self.script.pop(0) if self.script else {}
        for code in step.get("done", codes):
            on_row({"code": code, "status": "uploaded", "message": "", "technical": False})
        return {"ok": step.get("ok", True), "code": step.get("code", "DONE"), "rows": []}


def _controller(tmp_path, login=None, attempts=1):
    runs: list[tuple] = []

    def run(method, action, request):
        runs.append((method, request))
        result = None
        for _ in range(attempts):  # engine đăng nhập lại rồi chạy lại cả action
            result = action()
        return result

    panel = SimpleNamespace(
        _login=login or Login(), _run=run, _log=lambda _line: None,
        _base_dir=tmp_path, _progress_for=lambda _method: None,
    )
    controller = ConsumptionUploadController(SimpleNamespace(_panel=panel))
    return controller, runs


@pytest.fixture
def rq(tmp_path):
    path = tmp_path / "RQ.xlsx"
    path.write_bytes(b"v1")
    return path


@pytest.fixture
def library(monkeypatch):
    index = [(name.casefold(), name, code, name, "", "Apparel") for code, name in LIBRARY]
    monkeypatch.setattr(
        catalog_consumption.article_library, "load_cached", lambda _dir: {"x": 1}
    )
    monkeypatch.setattr(
        catalog_consumption.article_library, "suggestion_index", lambda *_a: index
    )


def _resolve(tmp_path, *pairs):
    controller, _ = _controller(tmp_path)
    return controller._resolve_rows(
        [ConsumptionListRow(n, code, name) for n, (code, name) in enumerate(pairs, 2)]
    )


def test_names_are_resolved_exactly_before_partially(tmp_path, library):
    styles, errors = _resolve(tmp_path, ("", "clinton vest"), ("", "VEST LONG"))
    assert [style["code"] for style in styles] == ["SWV1", "SWV2"]
    assert not errors


def test_ambiguous_or_unknown_names_are_reported_not_guessed(tmp_path, library):
    styles, errors = _resolve(
        tmp_path, ("", "ACE PANTS"), ("", "CLINTON"), ("", "NOPE"), ("", "VE")
    )
    assert styles == []
    assert errors[0].startswith("Dòng 2") and "khớp 2 Style" in errors[0]
    assert "khớp 2 Style" in errors[1]
    assert "không tìm thấy" in errors[2] and "không tìm thấy" in errors[3]


def test_codes_need_no_library_and_repeat_only_once(tmp_path, monkeypatch):
    monkeypatch.setattr(
        catalog_consumption.article_library, "load_cached", lambda _dir: None
    )
    styles, errors = _resolve(
        tmp_path, ("SWV9", "Vest"), ("swv9", ""), ("", "CLINTON VEST")
    )
    assert [(style["code"], style["name"]) for style in styles] == [("SWV9", "Vest")]
    assert "Thư viện Article" in errors[0]


def test_reading_the_form_never_takes_the_automation_worker(tmp_path):
    controller, runs = _controller(tmp_path)
    result = controller.import_styles(str(tmp_path / "missing.xlsx"))
    assert result["code"] == "CONSUMPTION_LIST_INVALID"
    assert runs == []


def test_every_style_gets_the_same_snapshot_and_it_is_removed(tmp_path, rq):
    login = Login()
    controller, runs = _controller(tmp_path, login)
    result = controller.start(str(rq), "  FOR   SMS ", ["SWV1", "swv1", " SKN3 "])
    assert result["ok"]
    assert login.calls == [("01", "RQ.xlsx", b"v1", ["SWV1", "SKN3"], "FOR SMS")]
    assert runs == [("start_consumption_upload", {"row_count": 2})]
    assert [set(row) for row in result["rows"]] == [{"code", "status", "message"}] * 2
    assert not list((tmp_path / catalog_consumption.SNAPSHOT_DIR).iterdir())
    assert rq.read_bytes() == b"v1"


def test_a_relogin_retry_skips_styles_already_finished(tmp_path, rq):
    login = Login([{"ok": False, "code": "NOT_LOGGED_IN", "done": ["SWV1"]}, {}])
    controller, _ = _controller(tmp_path, login, attempts=2)
    result = controller.start(str(rq), "", ["SWV1", "SWV2"])
    assert [call[3] for call in login.calls] == [["SWV1", "SWV2"], ["SWV2"]]
    assert [row["code"] for row in result["rows"]] == ["SWV1", "SWV2"]


def test_a_season_too_short_is_refused_before_chrome(tmp_path):
    controller, runs = _controller(tmp_path)
    assert controller.scan_season(" S ")["code"] == "CONSUMPTION_SEASON_REQUIRED"
    assert runs == []
    assert controller.scan_season("SS28  SMS")["ok"]
    assert controller._panel._login.calls == [("01", "SS28 SMS")]


@pytest.mark.parametrize(
    ("name", "content"),
    [("a.pdf", b"x"), ("a~b.xlsx", b"x"), ("empty.xlsx", b""), ("gone.xlsx", None)],
)
def test_unusable_files_never_reach_wfx(tmp_path, name, content):
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    controller, runs = _controller(tmp_path)
    assert controller.start(str(path), "", ["SWV1"])["code"] == "CONSUMPTION_FILE_INVALID"
    assert runs == []


@pytest.mark.parametrize("comment", ["a|b", "a~b", "x" * 201])
def test_comments_wfx_would_split_are_refused(tmp_path, rq, comment):
    controller, runs = _controller(tmp_path)
    result = controller.start(str(rq), comment, ["SWV1"])
    assert result["code"] == "CONSUMPTION_COMMENT_INVALID"
    assert runs == []


@pytest.mark.parametrize("codes", [None, [], ["  "], [f"S{n}" for n in range(501)]])
def test_the_number_of_styles_is_bounded(tmp_path, rq, codes):
    controller, runs = _controller(tmp_path)
    assert controller.start(str(rq), "", codes)["code"] == "CONSUMPTION_STYLE_REQUIRED"
    assert runs == []


def test_the_upload_is_never_replayed_after_an_expired_login():
    assert "start_consumption_upload" not in run_policy.LOGIN_EXPIRED_RETRY_METHODS
