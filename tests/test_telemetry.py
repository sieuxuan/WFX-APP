import ast
import json
from pathlib import Path

from wfx_panel import telemetry
from wfx_panel.panel_api import NON_REPORTABLE_FAILURES


def test_default_feedback_webhook_is_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("WFX_ERROR_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(
        telemetry,
        "DEFAULT_WEBHOOK_URL",
        "https://n8n.itx.io.vn/webhook/wfx-app",
    )

    assert telemetry.webhook_url(tmp_path) == (
        "https://n8n.itx.io.vn/webhook/wfx-app"
    )
    assert telemetry.is_configured(tmp_path) is True


def test_submit_delivers_when_hidden_webhook_is_configured(
    tmp_path, monkeypatch
):
    monkeypatch.setenv(
        "WFX_ERROR_WEBHOOK_URL",
        "https://hooks.example.test/private",
    )
    delivered = []
    monkeypatch.setattr(
        telemetry,
        "_post",
        lambda url, event, timeout=5.0: delivered.append((url, event)),
    )
    result = telemetry.submit(
        tmp_path,
        {"event_type": "user_feedback", "message": "Xin thêm module QA"},
    )
    assert result["delivery"] == "sent"
    assert delivered[0][0].endswith("/private")
    assert not (tmp_path / "telemetry-outbox.json").exists()


def test_async_flush_honors_captured_disabled_endpoint(
    tmp_path,
    monkeypatch,
):
    telemetry.enqueue(
        tmp_path,
        {
            "event_type": "automation_error",
            "message": "payload test không được gửi",
        },
    )
    monkeypatch.delenv("WFX_ERROR_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(telemetry, "DEFAULT_WEBHOOK_URL", "")
    captured_endpoint = telemetry.webhook_url(tmp_path)
    assert captured_endpoint == ""

    delivered = []
    monkeypatch.setattr(
        telemetry,
        "DEFAULT_WEBHOOK_URL",
        "https://n8n.example.test/production",
    )
    monkeypatch.setattr(
        telemetry,
        "_post",
        lambda url, event, timeout=5.0: delivered.append((url, event)),
    )
    result = telemetry.flush(tmp_path, captured_endpoint)

    assert result["code"] == "WEBHOOK_NOT_CONFIGURED"
    assert result["sent"] == 0
    assert result["queued"] == 1
    assert delivered == []


def test_automatic_error_payload_can_omit_sensitive_business_data(tmp_path):
    telemetry.enqueue(
        tmp_path,
        {
            "event_type": "automation_error",
            "method": "find_code",
            "code": "FILTER_RESULTS_NOT_READY",
            "run_id": "run-1",
            "elapsed_ms": 1000,
        },
    )
    payload = json.loads(
        (tmp_path / "telemetry-outbox.json").read_text(encoding="utf-8")
    )[0]
    serialized = json.dumps(payload)
    assert "password" not in serialized.casefold()
    assert "cookie" not in serialized.casefold()
    assert "query" not in serialized.casefold()


def test_automation_error_context_explains_generic_codes():
    context = telemetry.automation_error_context(
        "search_sample",
        {
            "code": "MODULE_SEARCH_NOT_READY",
            "message": "Không tìm thấy ô Created By.",
            "module": "Sample List",
            "filter_kind": "Created By",
        },
    )
    assert context["method_label"] == "Tìm trong Sample List"
    assert context["error_title"] == "Ô tìm kiếm của module chưa sẵn sàng"
    assert "Không tìm thấy ô Created By" in context["message"]
    assert "hiện lại cột" in context["suggestion"]
    assert context["module"] == "Sample List"


def test_module_failed_context_names_the_affected_module():
    context = telemetry.automation_error_context(
        "open_module",
        {
            "code": "MODULE_FAILED",
            "message": "PlaywrightError: frame đã đổi.",
            "module": "QA List",
        },
    )
    assert context["error_title"] == "Không thể thao tác module QA List"
    assert context["error_detail"] == "PlaywrightError: frame đã đổi."


def test_blank_search_error_is_enriched_from_safe_request_context():
    context = telemetry.automation_error_context(
        "search_oc",
        {
            "code": "MODULE_SEARCH_NOT_READY",
            "message": "",
        },
        {
            "filter_kind": "oc_no",
            "query": "must-not-appear",
        },
    )
    assert context["module"] == "OC List"
    assert context["filter_kind"] == "OC No."
    assert (
        "Không tìm thấy ô OC No. trong OC List sau khi app tự mở List"
        in context["error_detail"]
    )
    assert "must-not-appear" not in json.dumps(context)
    assert "không trả về mô tả" not in context["error_detail"]


def test_blank_open_module_and_division_errors_name_the_operation():
    module_context = telemetry.automation_error_context(
        "open_module",
        {"code": "MODULE_NOT_FOUND", "message": ""},
        {"module_id": "0063_0030_0020"},
    )
    assert module_context["module"] == "QA List"
    assert "Không thể mở QA List" in module_context["error_detail"]

    division_context = telemetry.automation_error_context(
        "switch_division",
        {"code": "DIVISION_CHANGE_FAILED", "message": ""},
        {"division_key": "knit"},
    )
    assert "Division KNIT" in division_context["error_detail"]
    assert "DIVISION_CHANGE_FAILED" in division_context["error_detail"]


def test_every_reportable_failure_code_has_a_human_description():
    codes = set()
    source_root = Path(__file__).resolve().parent.parent / "wfx_panel"
    for path in source_root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or len(node.args) < 2:
                continue
            function_name = (
                getattr(node.func, "id", "")
                or getattr(node.func, "attr", "")
            )
            if function_name != "_result":
                continue
            ok_node, code_node = node.args[:2]
            if (
                isinstance(ok_node, ast.Constant)
                and ok_node.value is False
                and isinstance(code_node, ast.Constant)
                and isinstance(code_node.value, str)
            ):
                codes.add(code_node.value)
    reportable = codes - set(NON_REPORTABLE_FAILURES)
    assert reportable - set(telemetry.ERROR_CODE_INFO) == set()


def test_automation_error_detail_redacts_url_query_and_secrets():
    raw = (
        "Timeout at https://wfx.test/list?query=ABC "
        "password=secret query='STYLE-99' article_code=ABC123"
    )
    redacted = telemetry.redact_telemetry_text(raw)
    assert "https://" not in redacted
    assert "secret" not in redacted
    assert "STYLE-99" not in redacted
    assert "ABC123" not in redacted
    assert "[đã ẩn]" in redacted


def test_n8n_workflow_uses_current_normalizer_without_raw_payload():
    root = Path(__file__).resolve().parent.parent
    workflow = json.loads(
        (root / "n8n" / "wfx-app-webhook.json").read_text(encoding="utf-8")
    )
    code = next(
        node["parameters"]["jsCode"]
        for node in workflow["nodes"]
        if node["type"] == "n8n-nodes-base.code"
    )
    telegram = next(
        node
        for node in workflow["nodes"]
        if node["type"] == "n8n-nodes-base.telegram"
    )
    for hook in (
        "notification_text",
        "source.account",
        "error_title",
        "suggestion",
        "const redact",
        "safeMessage",
        "message: safeMessage",
    ):
        assert hook in code
    assert "raw_payload" not in code
    # Telegram 1.2 mặc định parse_mode HTML: chỉ dùng bản đã escape sẵn.
    assert telegram["parameters"]["text"] == (
        "={{ $('Chuẩn hóa thông tin WFX').first().json.telegram_html }}"
    )
    assert telegram["parameters"]["additionalFields"]["parse_mode"] == "HTML"
    sheets = {
        node["parameters"]["sheetName"]["value"]
        for node in workflow["nodes"]
        if node["type"] == "n8n-nodes-base.googleSheets"
    }
    assert sheets == {"Runs", "Logs"}

    standalone = (root / "n8n" / "wfx-app-normalize-code.js").read_text(
        encoding="utf-8"
    )
    assert code == standalone
    assert "raw_payload" not in standalone
    assert "redactAutomationText" in standalone
    assert "const methodContexts" in standalone
    assert "const fallbackErrorDetail" in standalone
    assert "Automation không trả về mô tả chi tiết." not in standalone
    assert "const safeMessage" in standalone
    assert "message: safeMessage" in standalone


def test_flush_never_loses_or_duplicates_events(tmp_path, monkeypatch):
    """flush gửi HTTP ngoài _LOCK để không chặn UI thread. Nhưng nới khoá không
    được đổi lấy việc mất event: outbox chỉ được cắt đúng số đã gửi, sau khi gửi.
    """
    endpoint = "https://example.invalid/hook"
    for index in range(3):
        telemetry.enqueue(tmp_path, {"event_type": "automation_error", "n": index})

    posted: list[int] = []

    def post_and_enqueue(url, event, timeout=5.0):
        posted.append(event["n"])
        if event["n"] == 0:
            # Một lỗi automation khác xảy ra ngay giữa lúc đang gửi.
            telemetry.enqueue(
                tmp_path, {"event_type": "automation_error", "n": 99}
            )

    monkeypatch.setattr(telemetry, "_post", post_and_enqueue)
    outcome = telemetry.flush(tmp_path, endpoint)

    assert posted == [0, 1, 2]
    # Event đến giữa lúc flush phải còn nguyên, không bị snapshot cũ ghi đè.
    assert [row["n"] for row in telemetry._load_outbox(tmp_path)] == [99]
    # queued > 0 vì có event mới, nhưng việc gửi không hề lỗi.
    assert outcome["ok"] is True
    assert outcome["code"] == "REPORTS_FLUSHED"
    assert outcome["sent"] == 3


def test_flush_keeps_unsent_events_when_webhook_fails(tmp_path, monkeypatch):
    for index in range(4):
        telemetry.enqueue(tmp_path, {"event_type": "automation_error", "n": index})

    def fail_from_third(url, event, timeout=5.0):
        if event["n"] >= 2:
            raise OSError("network down")

    monkeypatch.setattr(telemetry, "_post", fail_from_third)
    outcome = telemetry.flush(tmp_path, "https://example.invalid/hook")

    assert outcome["ok"] is False
    assert outcome["code"] == "WEBHOOK_UNAVAILABLE"
    assert outcome["sent"] == 2
    assert [row["n"] for row in telemetry._load_outbox(tmp_path)] == [2, 3]


def test_concurrent_flushes_do_not_post_duplicates(tmp_path, monkeypatch):
    """Mỗi lỗi automation spawn một thread flush riêng, nên hai flush chồng nhau
    là bình thường. Chúng không được cùng gửi một event ra webhook."""
    import threading
    import time

    for index in range(5):
        telemetry.enqueue(tmp_path, {"event_type": "automation_error", "n": index})

    seen: list[int] = []
    guard = threading.Lock()

    def slow_post(url, event, timeout=5.0):
        with guard:
            seen.append(event["n"])
        time.sleep(0.02)

    monkeypatch.setattr(telemetry, "_post", slow_post)
    threads = [
        threading.Thread(
            target=telemetry.flush, args=(tmp_path, "https://example.invalid/hook")
        )
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert sorted(seen) == [0, 1, 2, 3, 4]
    assert telemetry._load_outbox(tmp_path) == []


def test_a_background_flush_failure_is_recorded_instead_of_killing_the_thread(
    tmp_path, monkeypatch
):
    """Thread flush là daemon và không ai join nó.

    Nếu `telemetry.flush` ném (ổ đĩa đầy, quyền bị chặn, antivirus khoá file
    tạm) thì thread chết không dấu vết — và trong test còn nổi lên thành
    `PytestUnhandledThreadExceptionWarning` ngẫu nhiên khi pytest đã dọn
    tmp_path trước lúc thread chạy.
    """
    from wfx_panel import crash_log, run_engine

    recorded: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        crash_log,
        "record",
        lambda event, **details: recorded.append((event, details)),
    )
    monkeypatch.setattr(
        run_engine.telemetry,
        "flush",
        lambda *_a, **_kw: (_ for _ in ()).throw(OSError("ổ đĩa đầy")),
    )

    run_engine._flush_telemetry_quietly(tmp_path, "https://hooks.test/x")

    assert recorded == [
        ("TELEMETRY_FLUSH_FAILED", {"exception": "OSError: ổ đĩa đầy"})
    ]


def test_a_background_flush_that_works_records_nothing(tmp_path, monkeypatch):
    from wfx_panel import crash_log, run_engine

    recorded: list[str] = []
    monkeypatch.setattr(
        crash_log, "record", lambda event, **_details: recorded.append(event)
    )
    sent: list[tuple] = []
    monkeypatch.setattr(
        run_engine.telemetry,
        "flush",
        lambda base_dir, endpoint: sent.append((base_dir, endpoint)),
    )

    run_engine._flush_telemetry_quietly(tmp_path, "https://hooks.test/x")

    assert sent == [(tmp_path, "https://hooks.test/x")]
    assert recorded == []


def test_the_background_flush_thread_is_named_so_a_dump_can_identify_it():
    import threading

    from wfx_panel import run_engine

    source = run_engine.__file__
    with open(source, encoding="utf-8") as stream:
        text = stream.read()
    assert 'name="wfx-telemetry-flush"' in text
    assert "target=_flush_telemetry_quietly" in text
    assert isinstance(threading.current_thread().name, str)
