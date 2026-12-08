"""Biên phạm vi hủy, cặp GDN/GDI, Stop và kết quả ghi chưa rõ."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from wfx_panel.automation import gdn_cancel as flow
from wfx_panel.automation.runtime import AutomationCancelled
from wfx_panel.controllers.modules import ModulesController


@pytest.mark.parametrize("site,first,last", [
    ("", "D-PSW-26-25836", "D-PSW-26-25851"),
    ("PSGTW", "", "D-PSW-26-25851"),
    ("PSGTW", "D-PSW-26-25836", ""),
    ("PSGTW", "D-PSW-26-25851", "D-PSW-26-25836"),
    ("PSGTW", "D-PSW-26-25836", "D-PSK-26-25851"),
    ("PSGTW", "D-PSW-26-25836", "D-PSW-27-25851"),
])
def test_invalid_input_never_opens_browser(monkeypatch, site, first, last):
    monkeypatch.setattr(flow, "sync_playwright", lambda: pytest.fail("Không được mở browser"))
    assert flow.run_gdn_cancel(site, first, last)["code"] == "GDN_CANCEL_INPUT_INVALID"


def test_controller_validates_before_run_lock():
    panel = SimpleNamespace(_run=lambda *_a: pytest.fail("Không được chạy automation"))
    result = ModulesController(panel).run_gdn_cancel("PSGTW", "D-PSW-26-25836", "")
    assert result["code"] == "GDN_CANCEL_INPUT_INVALID"


@pytest.fixture
def batch(monkeypatch):
    rows = [
        {"gdn_id": "1", "gdn_no": "D-PSW-26-25836", "gdi_id": "10", "gdi_no": "DI-10", "page": 1},
        {"gdn_id": "2", "gdn_no": "D-PSW-26-25837", "gdi_id": "20", "gdi_no": "DI-20", "page": 1},
        {"gdn_id": "3", "gdn_no": "D-PSW-26-25838", "gdi_id": "30", "gdi_no": "DI-30", "page": 2},
    ]
    state = SimpleNamespace(rows=rows, calls=[], pages=[], cancelled=set(), gdis=set(), stopped=False, depth=0)
    lease = SimpleNamespace(stop=lambda: None)
    monkeypatch.setattr(flow, "sync_playwright", lambda: SimpleNamespace(start=lambda: lease))
    monkeypatch.setattr(flow, "_active_wfx_page", lambda *_a: (None, "page"))
    monkeypatch.setattr(flow, "_search_frame", lambda *_a: "search")
    monkeypatch.setattr(flow, "_submit_search", lambda *_a: "list")
    monkeypatch.setattr(flow, "_collect", lambda *_a: state.rows)
    monkeypatch.setattr(flow, "_read_list", lambda *_a: {"site": "PSGTW"})

    def go_page(_page, _frame, number):
        state.pages.append(number)
        return "list"

    def read_row(_frame, record):
        return {"cancelled": record["gdn_id"] in state.cancelled,
                "status": "Cancelled" if record["gdi_id"] in state.gdis else "Open"}

    def cancel(_page, _frame, record, kind, _log):
        state.calls.append((kind, record[f"{kind}_id"]))
        (state.cancelled if kind == "gdn" else state.gdis).add(record[f"{kind}_id"])

    @contextmanager
    def deferred():
        state.depth += 1
        try:
            yield
        finally:
            state.depth -= 1

    def checkpoint():
        if state.stopped and not state.depth:
            raise AutomationCancelled("ACTION_CANCELLED")

    monkeypatch.setattr(flow, "_go_page", go_page)
    monkeypatch.setattr(flow, "_row", read_row)
    monkeypatch.setattr(flow, "_cancel_one", cancel)
    monkeypatch.setattr(flow, "checkpoint", checkpoint)
    monkeypatch.setattr(flow, "cancellation_deferred", deferred)
    return state


def run():
    return flow.run_gdn_cancel("PSGTW", "D-PSW-26-25836", "D-PSW-26-25851", lambda _line: None)


def test_pairs_are_cancelled_in_order_across_pages(batch):
    result = run()
    assert result["ok"]
    assert (result["gdn_cancelled"], result["gdi_cancelled"]) == (3, 3)
    assert batch.calls == [("gdn", "1"), ("gdi", "10"), ("gdn", "2"), ("gdi", "20"), ("gdn", "3"), ("gdi", "30")]
    assert batch.pages[-3:] == [2, 2, 2]


def test_shared_gdi_is_cancelled_only_after_its_last_gdn_on_later_page(batch):
    batch.rows[2].update(gdi_id="10", gdi_no="DI-10")
    result = run()
    assert result["gdi_cancelled"] == 2
    assert batch.calls == [("gdn", "1"), ("gdn", "2"), ("gdi", "20"), ("gdn", "3"), ("gdi", "10")]


def test_stop_during_write_waits_for_confirmation_and_does_not_start_gdi(batch, monkeypatch):
    original = flow._cancel_one

    def cancel(*args):
        original(*args)
        batch.stopped = True

    monkeypatch.setattr(flow, "_cancel_one", cancel)
    result = run()
    assert result["code"] == "ACTION_CANCELLED"
    assert (result["gdn_cancelled"], result["gdi_cancelled"]) == (1, 0)
    assert batch.calls == [("gdn", "1")]


def test_unconfirmed_write_does_not_retry_or_start_next_document(batch, monkeypatch):
    def cancel(_page, _frame, record, kind, _log):
        batch.calls.append((kind, record[f"{kind}_id"]))
        raise flow.GdnCancelError("Kết quả chưa rõ.", unconfirmed=True)

    monkeypatch.setattr(flow, "_cancel_one", cancel)
    result = run()
    assert result["code"] == "GDN_CANCEL_UNCONFIRMED"
    assert batch.calls == [("gdn", "1")]
    assert result["current_document"] == "D-PSW-26-25836"


def test_missing_red_gdn_stops_before_gdi(batch, monkeypatch):
    monkeypatch.setattr(flow, "_row", lambda *_a: {"cancelled": False, "status": "Open"})
    assert run()["code"] == "GDN_CANCEL_UNCONFIRMED"
    assert batch.calls == [("gdn", "1")]


def test_missing_cancelled_status_stops_before_next_gdn(batch, monkeypatch):
    monkeypatch.setattr(flow, "_row", lambda *_a: {"cancelled": True, "status": "Open"})
    assert run()["code"] == "GDN_CANCEL_UNCONFIRMED"
    assert batch.calls == [("gdn", "1"), ("gdi", "10")]
