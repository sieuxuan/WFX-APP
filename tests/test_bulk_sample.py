"""Điền Sample Order trên form WFX mô phỏng trong Chromium thật."""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from playwright.sync_api import Error, sync_playwright

from tests.fakes.wfx_sample import HOME, NEW_XPATH, FakeSampleWfx
from wfx_panel.automation.browser import detect_browser
from wfx_panel.automation.bulk_sample import flows, form
from wfx_panel.automation.modules import creation, menu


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
    fake = FakeSampleWfx()
    context = browser.new_context()
    context.route("**/*", fake.handle)
    context.on("dialog", lambda _dialog: None)
    page = context.new_page()
    page.goto(HOME)
    fake.page = page
    lease = SimpleNamespace(stop=lambda: None)
    for module in (flows, creation):
        monkeypatch.setattr(
            module, "sync_playwright", lambda: SimpleNamespace(start=lambda: lease)
        )
    monkeypatch.setattr(menu, "_connect_to_chrome", lambda *_a, **_k: (browser, page))
    monkeypatch.setattr(menu, "_chrome_is_ready", lambda: True)
    monkeypatch.setattr(form, "STEP_TIMEOUT_S", 2.0)
    monkeypatch.setattr(form, "SAVE_TIMEOUT_S", 6.0)
    yield fake
    context.close()


def _line(color="WHITE", size="M", buyer_qty=0, my_qty=1, **dates):
    return {
        "color": color, "size": size, "buyer_qty": buyer_qty, "my_qty": my_qty,
        "buyer_date": "30 Dec 2026", "my_date": "28 Dec 2026",
        "rm_date": "26 Dec 2026", **dates,
    }


def _order(**changes):
    return {
        "division": "woven", "style_code": "SWV0005789", "references": ["1500178"],
        "sub_category": "", "charge_price": "",
        "sample_type": "3D Sample", "md_remark": "PATTERN + FABRIC + TRIM",
        "embroidery": "NO", "assign_to": "", "sample_category": "",
        "buyer_remarks": "", "comments": "", "lines": [_line()], **changes,
    }


def _run(order=None, auto_save=False):
    logs: list[str] = []
    result = flows.prepare_sample_order(
        NEW_XPATH, order or _order(), auto_save, logs.append
    )
    result["logs"] = logs
    return result


def _form(fake):
    return next(frame for frame in fake.page.frames if "WFXSR.aspx" in frame.url)


def test_the_form_is_filled_and_left_for_the_user_to_save(wfx):
    result = _run(_order(
        assign_to="PatternDesign", sample_category="Marketing", comments="Gửi gấp",
        lines=[
            _line(size="M", my_qty=2), _line(size="33/32", buyer_qty=1, my_qty=0),
            _line(color="0002", size="M", buyer_date="05 Jan 2027"),
        ],
    ))

    assert result["code"] == "SAMPLE_FORM_READY", result
    assert result["saved"] is False
    assert wfx.saves == []
    data = _form(wfx).evaluate(
        "() => ({article: objsectionSR.data.JsonData[0].ArticleID, rows: grid.data,"
        " address: ddlMyCompanyAddress.selectedOptions[0].text})"
    )
    # Style Code đúng trong hai Style dùng chung một Buyer Style Ref.
    assert data["article"] == 7740015764
    assert data["address"] == "PSHK-KOWLOON-BILL-ADD"
    assert [
        (row["SampleTypeID"], row["ColorCode"], row["TotalQty"], row["BuyerRequiredDate"])
        for row in data["rows"]
    ] == [("27", "0000", "3", "30 Dec 2026"), ("27", "0002", "1", "05 Jan 2027")]
    assert data["rows"][0]["BuyerQty33/32"] == 1


def test_the_page_reopened_after_a_division_switch_is_not_the_new_form(wfx):
    body = next(frame for frame in wfx.page.frames if frame.name == "body")
    body.goto("https://wfx.test/wfx/wfx_BaseSetting.aspx?ChangeBaseSetting=1")

    assert _run()["code"] == "SAMPLE_FORM_READY"
    assert _form(wfx).url.endswith("GUID=new")


def test_an_open_catalog_does_not_delay_the_new_form(wfx):
    """Catalog giữ nguyên URL BaseSetting nên không được chờ URL đổi."""
    body = next(frame for frame in wfx.page.frames if frame.name == "body")
    body.goto("https://wfx.test/wfx/wfx_BaseSetting.aspx?catalog")
    started = time.monotonic()

    creation._wait_division_page_left(wfx.page)

    assert time.monotonic() - started < 2
    assert _run()["code"] == "SAMPLE_FORM_READY"


def test_a_missing_sub_category_comes_from_the_file(wfx):
    wfx.config["no_sub_category"] = True

    missing = _run()
    assert missing["code"] == "SAMPLE_OPTION_NOT_FOUND"
    assert "Product Group/Sub Category" in missing["message"]
    assert "TOP - TEE" in missing["message"]

    assert _run(_order(sub_category="TOP-TEE"))["code"] == "SAMPLE_FORM_READY"
    chosen = "() => ddlProductSubCategory.selectedOptions[0].text"
    assert _form(wfx).evaluate(chosen) == "TOP - TEE"


def test_the_sub_category_of_the_style_is_kept(wfx):
    assert _run(_order(sub_category="TOP-TEE"))["ok"] is True
    assert _form(wfx).evaluate("() => ddlProductSubCategory.value") == "1"


def test_a_price_is_only_needed_and_used_when_wfx_charges_the_buyer(wfx):
    lines = [_line(), _line(color="0002")]
    prices = "() => grid.data.map(row => row.BuyerChargeablePrice)"
    assert _run(_order(lines=lines, charge_price="1.5"))["ok"] is True
    assert _form(wfx).evaluate(prices) == ["", ""]

    wfx.config["chargeable"] = True
    missing = _run(_order(lines=lines), auto_save=True)
    assert missing["code"] == "SAMPLE_VALIDATION_FAILED"
    assert "Chargeable Price" in missing["message"]
    assert wfx.saves == []

    assert _run(_order(lines=lines, charge_price="1.5"))["ok"] is True
    assert _form(wfx).evaluate(prices) == ["1.5", "1.5"]


def test_auto_save_presses_save_draft_once(wfx):
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_SAVED", result
    assert result["sample_id"] == "10400"
    assert len(wfx.saves) == 1
    assert wfx.saves[0]["article"] == 7740015764
    assert wfx.saves[0]["rows"][0]["MyQtyM"] == 1


def test_a_form_in_another_division_is_never_filled(wfx):
    wfx.config["division"] = "7740002"
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_DIVISION_MISMATCH"
    assert "KNIT" in result["message"] and "WOVEN" in result["message"]
    assert _form(wfx).evaluate("() => txtArticleCode.value") == ""
    assert wfx.saves == []


@pytest.mark.parametrize(
    ("order", "code", "expected"),
    [
        ({"style_code": "SWV9999999"}, "SAMPLE_CREATE_STYLE_NOT_FOUND", "SWV9999999"),
        ({"md_remark": "MAKING 3D SAMPLE"}, "SAMPLE_OPTION_NOT_FOUND", "MD Remark"),
        ({"sample_type": "4TH Proto Sample"}, "SAMPLE_OPTION_NOT_FOUND", "Sample Type"),
        ({"lines": [_line(color="PINK")]}, "SAMPLE_OPTION_NOT_FOUND", "Color PINK"),
        ({"lines": [_line(color="BLACK")]}, "SAMPLE_OPTION_NOT_FOUND", "nhiều dòng"),
        ({"lines": [_line(size="XL")]}, "SAMPLE_OPTION_NOT_FOUND", "Size XL"),
    ],
)
def test_a_value_wfx_does_not_have_stops_before_saving(wfx, order, code, expected):
    result = _run(_order(**order), auto_save=True)

    assert result["code"] == code
    assert expected in result["message"]
    assert result["can_skip"] is True
    assert wfx.saves == []


def test_the_next_reference_is_tried_when_the_first_has_no_match(wfx):
    result = _run(_order(references=["SAI-MA", "1500178"]))
    assert result["code"] == "SAMPLE_FORM_READY"


def test_a_copy_that_would_create_a_new_style_is_stopped(wfx):
    wfx.config["wrong_article"] = -1
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_FIELD_NOT_CONFIRMED"
    assert wfx.saves == []


def test_an_unapproved_color_is_not_accepted_for_the_user(wfx):
    wfx.config["unapproved"] = "0000"
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_FIELD_NOT_CONFIRMED"
    assert "not approved" in result["message"]
    assert wfx.saves == []


def test_the_reason_wfx_refuses_the_form_is_shown(wfx):
    wfx.config["invalid"] = "Buyer Chargeable Price can not be zero"
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_VALIDATION_FAILED"
    assert "Buyer Chargeable Price" in result["message"]
    assert wfx.saves == []


def test_a_refused_save_is_a_known_answer(wfx):
    wfx.save_answer = [{"errorMsg": "Season is closed", "SRMainID": 0}]
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_SAVE_REFUSED"
    assert "Season is closed" in result["message"]
    assert result["save_uncertain"] is False


def test_a_question_before_saving_is_answered_no(wfx):
    wfx.config["confirm_save"] = "Article Code will be reset on Save"
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_SAVE_REFUSED"
    assert "Article Code will be reset" in result["message"]
    assert wfx.saves == []


def test_an_unreadable_save_answer_is_never_retried(wfx):
    wfx.save_answer = "<html>502</html>"
    result = _run(auto_save=True)

    assert result["code"] == "SAMPLE_SAVE_UNCONFIRMED"
    assert result["save_uncertain"] is True
    assert result["can_skip"] is False
    assert len(wfx.saves) == 1


def test_an_expired_session_asks_the_engine_to_log_in_again(wfx, monkeypatch):
    wfx.login_expired = True
    opener = creation._open_sample_form
    monkeypatch.setattr(
        flows, "_open_sample_form",
        lambda page, xpath, log: opener(page, xpath, log, timeout_s=2),
    )
    assert _run()["code"] == "NOT_LOGGED_IN"


def test_the_new_button_accepts_the_real_wfx_url(wfx):
    for _ in range(2):
        result = creation.open_sample_new(NEW_XPATH, lambda _line: None)
        assert result["code"] == "SAMPLE_NEW_READY"
    assert wfx.forms_opened == 2


class _Response:
    def __init__(self, rows, *, frame_url="https://wfx.test/WFXERPAg/wfxsales/wfxsrlist"):
        self.url = "https://wfx.test/WFXERPAPI/api/WFXCommon/GetData?x=1"
        self.frame = SimpleNamespace(url=frame_url)
        self._rows = rows

    def json(self):
        return {"Status": "Success", "ResponseData": self._rows}


def test_old_samples_come_from_the_answer_wfx_gave_the_list(wfx, monkeypatch):
    listeners = {}
    page = SimpleNamespace(
        on=lambda event, handler: listeners.__setitem__(event, handler),
        remove_listener=lambda *_a: None,
        frames=[],
    )
    reopened = []

    def apply(_page, _frame, _values, _active, _log):
        if reopened:
            listeners["response"](_Response([{"SWNNo": "PSW-A-26-1"}]))
            listeners["response"](_Response([{"SWNNo": "X"}], frame_url="https://wfx.test/other"))
        return ["Buyer"], True

    monkeypatch.setattr(flows, "_active_wfx_page", lambda *_a: (None, page))
    monkeypatch.setattr(flows, "_open_list_search_context", lambda *_a: object())
    monkeypatch.setattr(flows, "_apply_sample_filters", apply)
    monkeypatch.setattr(
        flows, "_open_list_from_menu", lambda *_a: reopened.append(True)
    )

    result = flows.scan_sample_orders("x", {"buyer": "J.LINDEBERG"}, lambda _line: None)

    assert result["rows"] == [{"SWNNo": "PSW-A-26-1"}]
    assert result["truncated"] is False
    assert len(reopened) == 1
    assert flows.scan_sample_orders("x", {}, print)["code"] == "QUERY_REQUIRED"
