"""Danh sách Tạo Sample: đúng Division, không lưu hai lần, không giữ quá hạn."""

from __future__ import annotations

import pytest

from wfx_panel.controllers import sample_import
from wfx_panel.controllers.sample_import import SampleImportController

ORDERS = [
    {
        "source_row": 2, "division": "woven", "style_code": "SWV0005789",
        "sample_type": "3D Sample", "buyer_style_ref": "",
        "lines": [
            {"color": "WHITE", "size": "M", "buyer_qty": 1, "my_qty": 2},
            {"color": "WHITE", "size": "L", "buyer_qty": 0, "my_qty": 1},
        ],
    },
    {
        "source_row": 4, "division": "pssg", "style_code": "SWV0005057",
        "sample_type": "Bulk Consumption", "buyer_style_ref": "1500178",
        "lines": [{"color": "BLACK", "size": "S", "buyer_qty": 0, "my_qty": 1}],
    },
]


class Login:
    def __init__(self):
        self.division = "woven"
        self.calls: list[tuple] = []
        self.answers: list[dict] = []
        self.division_error: dict | None = None
        self.scan: dict = {}

    def switch_division(self, key, _log):
        if self.division_error:
            return self.division_error
        same, self.division = self.division == key, key
        return {
            "ok": True, "current_division": key, "division_label": key.upper(),
            "code": "DIVISION_ALREADY_ACTIVE" if same else "DIVISION_CHANGED",
        }

    def prepare_sample_order(self, _xpath, order, auto_save, _log):
        self.calls.append((self.division, order["style_code"], order["references"], auto_save))
        if self.answers:
            return self.answers.pop(0)
        return {
            "ok": True, "message": "xong", "saved": auto_save,
            "code": "SAMPLE_SAVED" if auto_save else "SAMPLE_FORM_READY",
        }

    def scan_sample_orders(self, _xpath, _values, _log):
        return dict(self.scan)


class Panel:
    def __init__(self, base_dir):
        self._login = Login()
        self._base_dir = base_dir
        self._log = lambda _line: None
        self.requests: list[tuple] = []
        self.context_resets = 0
        self._catalog = self

    def reset_context(self):
        self.context_resets += 1

    def _run(self, method, action, request=None):
        self.requests.append((method, request))
        return action()


@pytest.fixture
def panel(tmp_path):
    return Panel(tmp_path)


@pytest.fixture
def controller(panel, monkeypatch):
    monkeypatch.setattr(sample_import, "read_sample_workbook", lambda _path: ORDERS)
    monkeypatch.setattr(sample_import.article_library, "load_cached", lambda _dir: {
        "sections": [{"options": [
            {"article_code": "swv0005789", "buyer_reference": "1500178"},
            {"article_code": "SWV1", "buyer_reference": "KHAC"},
        ]}],
    })
    return SampleImportController(panel)


@pytest.fixture
def token(controller):
    return controller.review("mau.xlsx")["review_token"]


def test_the_review_shows_what_will_be_created(controller):
    result = controller.review("mau.xlsx")

    assert result["code"] == "SAMPLE_IMPORT_REVIEW_READY"
    assert result["orders"][0] == {
        "source_row": 2, "division_label": "WOVEN", "style_code": "SWV0005789",
        "sample_type": "3D Sample", "colors": ["WHITE"], "sizes": ["M", "L"],
        "total_qty": 4,
    }


def test_each_sample_runs_in_its_own_division(controller, panel, token):
    first = controller.prepare(token, 0)
    second = controller.prepare(token, 1)

    assert [call[0] for call in panel._login.calls] == ["woven", "pssg"]
    assert "division_switched" not in first
    assert second["division_switched"] is True
    assert "PSSG" in second["message"]
    assert panel.context_resets == 1


def test_a_division_that_cannot_be_opened_stops_the_sample(controller, panel, token):
    panel._login.division_error = {
        "ok": False, "code": "DIVISION_ACCESS_DENIED", "message": "Không có quyền.",
    }

    result = controller.prepare(token, 1, True)

    assert result["code"] == "DIVISION_ACCESS_DENIED"
    assert "PSSG" in result["message"]
    assert panel._login.calls == []


def test_the_style_is_looked_up_by_file_then_library_then_code(controller, panel, token):
    controller.prepare(token, 0)
    controller.prepare(token, 1)

    assert [call[2] for call in panel._login.calls] == [
        ["1500178", "SWV0005789"], ["1500178", "SWV0005057"],
    ]


def test_a_saved_sample_is_never_created_twice(controller, panel, token):
    assert controller.prepare(token, 0, True)["code"] == "SAMPLE_SAVED"
    again = controller.prepare(token, 0, True)

    assert again["code"] == "SAMPLE_SAVED"
    assert again["saved"] is True
    assert len(panel._login.calls) == 1


def test_an_unclear_save_locks_the_whole_list(controller, panel, token):
    panel._login.answers = [{
        "ok": False, "code": "SAMPLE_SAVE_UNCONFIRMED", "message": "?",
        "save_uncertain": True,
    }]
    controller.prepare(token, 0, True)

    for index in (0, 1):
        assert controller.prepare(token, index, True)["code"] == "SAMPLE_SAVE_UNCONFIRMED"
    assert len(panel._login.calls) == 1


def test_a_failure_before_saving_can_be_tried_again(controller, panel, token):
    panel._login.answers = [{"ok": False, "code": "SAMPLE_OPTION_NOT_FOUND", "message": "?"}]

    assert controller.prepare(token, 0, True)["ok"] is False
    assert controller.prepare(token, 0, True)["ok"] is True


def test_only_the_last_automatic_save_is_announced(controller, token):
    assert controller.prepare(token, 0, True)["more_to_run"] is True
    assert controller.prepare(token, 1, True)["more_to_run"] is False


def test_an_unattended_list_expires_but_a_long_run_does_not(controller, token, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(sample_import.time, "monotonic", lambda: clock[0])
    controller._review["used_at"] = clock[0]
    for _ in range(3):
        clock[0] += 20 * 60
        assert controller.prepare(token, 0)["ok"] is True
    clock[0] += 31 * 60
    assert controller.prepare(token, 0)["code"] == "SAMPLE_IMPORT_EXPIRED"


@pytest.mark.parametrize("index", [-1, 2, None, "x"])
def test_an_unknown_row_or_token_never_reaches_wfx(controller, panel, token, index):
    assert controller.prepare(token, index)["code"] == "SAMPLE_IMPORT_EXPIRED"
    assert controller.prepare("khac", 0)["code"] == "SAMPLE_IMPORT_EXPIRED"
    controller.clear(token)
    assert controller.prepare(token, 0)["code"] == "SAMPLE_IMPORT_EXPIRED"
    assert panel._login.calls == []


def test_old_samples_fill_the_form_but_never_reach_the_screen(controller, panel):
    panel._login.scan = {
        "ok": True, "code": "SAMPLE_LIST_READ", "truncated": True,
        "rows": [{
            "SRMainID": 5, "SWNNo": "PSW-JLD-26-1", "StyleCode": "SWV1",
            "ColorName": "WHITE", "SizeList": "M", "MyQty": 2,
        }],
    }

    result = controller.scan_old_samples("J.LINDEBERG")

    assert "rows" not in result
    assert result["style_count"] == 1
    assert "100 dòng" in result["message"]
    assert panel.requests[-1] == ("scan_sample_orders", {"filter_kinds": ["buyer"]})
    assert [row["style_code"] for row in controller.take_old_rows()] == ["SWV1"]
    assert controller.take_old_rows() == []


def test_styles_with_only_drafts_are_named_not_guessed(controller, panel):
    """WFX chỉ cấp Sample Order No. sau Confirm, nên bản nháp không rõ Division."""
    draft = {"SRMainID": 9, "SWNNo": "", "SWNStatus": "Saved", "SizeList": "M", "MyQty": 1}
    numbered = {**draft, "SRMainID": 5, "SWNNo": "PSW-A-26-1", "StyleCode": "SWV1"}
    panel._login.scan = {
        "ok": True, "code": "SAMPLE_LIST_READ",
        "rows": [{**draft, "StyleCode": "SWV1"}, {**draft, "StyleCode": "SWV2"}, numbered],
    }

    result = controller.scan_old_samples("CHAMPRO")

    assert result["style_count"] == 1
    assert "Bỏ qua 1 Style chỉ có Sample nháp" in result["message"]
    assert [row["style_code"] for row in controller.take_old_rows()] == ["SWV1"]

    panel._login.scan = {"ok": True, "rows": [{**draft, "StyleCode": "SWV2"}]}
    nothing = controller.scan_old_samples("CHAMPRO")
    assert nothing["code"] == "MODULE_SEARCH_NO_RESULTS"
    assert "Sample nháp" in nothing["message"]
