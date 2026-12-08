"""Log mỗi lượt chạy đi thẳng lên webhook (n8n → Google Sheet).

Người dùng không còn thẻ Log kỹ thuật trong app, nên log phải tự đủ để debug:
mili giây + thời gian từ đầu lượt, request đã che, bước tiến độ, lý do lỗi gốc
kèm Playwright call log — và mỗi lượt chạy gửi đúng một event.
"""

from __future__ import annotations

import pytest

from wfx_panel import log_bridge, log_file, prefs, telemetry
from wfx_panel.panel_api import PanelAPI


class FakeLogin:
    COMPANY_ID = "psh"
    CATALOG_XPATH = '//*[@id="0003_6200"]/a'


@pytest.fixture
def api(tmp_path):
    return PanelAPI(login_module=FakeLogin(), prefs_module=prefs, base_dir=tmp_path)


def _events(tmp_path) -> list[dict]:
    return telemetry._load_outbox(tmp_path)


def test_a_successful_run_sends_one_run_log_with_its_log(api, tmp_path):
    def action():
        api._engine._progress("open_module", "po", "Thêm PO PO123 · 1/3", 2, 5)
        api._engine._progress("open_module", "po", "Thêm PO PO124 · 2/3", 2, 5)
        api._log("[MODULE] đang mở List")
        return {"ok": True, "code": "MODULE_OPENED", "message": "Đã mở."}

    api._run(
        "open_module",
        action,
        {"module_id": "sample", "invoice_no": "INV-SECRET-1"},
    )

    events = _events(tmp_path)
    assert [event["event_type"] for event in events] == ["run_log"]
    event = events[0]
    assert event["ok"] is True
    assert event["code"] == "MODULE_OPENED"
    assert event["run_id"]
    assert event["request_keys"] == ["invoice_no", "module_id"]
    joined = "\n".join(event["log_tail"])
    assert "Bắt đầu open_module · module_id=sample · có: invoice_no" in joined
    # Giá trị người dùng nhập và câu progress (số PO) không đi ra webhook.
    assert "INV-SECRET-1" not in joined
    assert "PO123" not in joined
    assert "[STEP 2/5 po] active 1/3" in joined
    assert "[STEP 2/5 po] active 2/3" in joined
    assert "Kết thúc open_module: MODULE_OPENED" in joined
    # Mỗi dòng có mili giây và thời gian tính từ đầu lượt.
    assert all(
        line.startswith("[") and "] +" in line and "s " in line
        for line in event["log_tail"]
    )


def test_a_reportable_failure_sends_only_the_automation_error(api, tmp_path):
    api._run(
        "open_module",
        lambda: {"ok": False, "code": "MODULE_NOT_FOUND", "message": "Không thấy menu"},
        {"module_id": "sample"},
    )

    assert [event["event_type"] for event in _events(tmp_path)] == [
        "automation_error"
    ]


def test_a_successful_heartbeat_stays_silent(api, tmp_path):
    api._run(
        "maintain_session",
        lambda: {"ok": True, "code": "SESSION_ACTIVE", "message": "ok"},
        record_job=False,
        announce=False,
    )

    assert _events(tmp_path) == []


def test_a_failed_heartbeat_logs_the_playwright_reason(api, tmp_path):
    message = (
        "TimeoutError: BrowserType.connect_over_cdp: Timeout 10000ms exceeded.\n"
        "Call log:\n"
        "  - <ws preparing> retrieving websocket url from http://127.0.0.1:9222\n"
        "  - <ws connected> ws://127.0.0.1:9222/devtools/browser/abc\n"
    )
    api._run(
        "maintain_session",
        lambda: {"ok": False, "code": "SESSION_CHECK_FAILED", "message": message},
        record_job=False,
        record_job_on_failure=True,
        announce=False,
    )

    events = _events(tmp_path)
    assert len(events) == 1
    joined = "\n".join(events[0]["log_tail"])
    assert "Lý do: TimeoutError: BrowserType.connect_over_cdp" in joined
    assert "<ws preparing> retrieving websocket url" in joined
    assert "Kiểm tra nền cần chú ý: SESSION_CHECK_FAILED" in joined
    assert "127.0.0.1:9222/devtools" not in joined


def test_failure_lines_name_the_failed_stage():
    lines = telemetry.failure_log_lines(
        {"message": "Dòng 2 lệch Qty"},
        {"stage": "po", "step": 2, "total": 5},
    )

    assert lines == ["Lý do: Dòng 2 lệch Qty", "Bước hỏng: po (bước 2/5)"]


def test_request_summary_shows_only_safe_values():
    summary = telemetry.request_log_summary(
        {"stage": "po", "start_index": 3, "query": "ABC123", "file_path": "C:/x.xlsx"}
    )

    assert summary == " · stage=po, start_index=3 · có: file_path, query"


def test_outbox_drops_old_run_logs_before_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(telemetry, "MAX_OUTBOX", 3)
    telemetry.enqueue(tmp_path, {"event_type": "automation_error", "run_id": "e1"})
    for index in range(4):
        telemetry.enqueue(tmp_path, {"event_type": "run_log", "run_id": f"r{index}"})

    rows = _events(tmp_path)
    assert [row["run_id"] for row in rows] == ["e1", "r2", "r3"]


def test_every_log_line_is_kept_in_a_rotating_file(api, tmp_path, monkeypatch):
    monkeypatch.setattr(log_file, "MAX_BYTES", 200)
    for index in range(20):
        api._log(f"[MODULE] dòng {index} password=bimat")

    current = log_file.log_path(tmp_path)
    text = current.read_text(encoding="utf-8")
    assert "dòng 19" in text
    assert "bimat" not in text
    assert current.with_name(current.name + ".1").exists()
    assert not current.with_name(current.name + f".{log_file.BACKUP_COUNT + 1}").exists()


def test_run_log_line_has_milliseconds_and_elapsed():
    import time

    line = log_bridge.format_run_log_line("[RUN] x", time.monotonic() - 1.5)

    assert line[0] == "[" and line[9] == "." and line[13] == "]"
    assert " +1.5" in line and line.endswith("s [RUN] x")
