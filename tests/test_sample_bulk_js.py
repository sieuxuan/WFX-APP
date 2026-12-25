"""Chạy thật ``ui/panel/sample_bulk.js`` trong ``index.html`` bằng Chromium."""

from __future__ import annotations

from pathlib import Path

import pytest
from playwright.sync_api import Error, sync_playwright

from wfx_panel.automation.browser import detect_browser

INDEX = Path(__file__).resolve().parent.parent / "wfx_panel/ui/index.html"

BRIDGE = """
window.calls = [];
window.replies = [];
window.pywebview = {api: new Proxy({}, {get: (_target, name) => async (...args) => {
  if (name === 'get_initial_state') return {
    ok: true, user_id: 'u', has_credentials: true, session_active: true, chrome_alive: true};
  if (name === 'choose_sample_import_file') return {ok: true, file_path: 'C:/s.xlsx'};
  if (name === 'review_sample_import') return {
    ok: true, code: 'SAMPLE_IMPORT_REVIEW_READY', review_token: 't', file_name: 's.xlsx',
    orders: ['WOVEN', 'PSSG', 'PSSG'].map((division_label, i) => ({
      source_row: i + 2, division_label, style_code: 'SWV' + i, sample_type: '3D Sample',
      colors: ['WHITE'], sizes: ['M'], total_qty: 1})),
  };
  if (['prepare_sample_order', 'clear_sample_import', 'download_sample_template'].includes(name)) {
    window.calls.push([name, ...args]);
    if (name === 'prepare_sample_order') return window.replies.shift()
      ?? {ok: true, code: 'X', message: '', saved: args[2]};
  }
  return {ok: true};
}})};
"""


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
def panel(browser):
    page = browser.new_page(viewport={"width": 440, "height": 720})
    page.add_init_script(BRIDGE)
    page.set_default_timeout(5000)
    page.goto(INDEX.as_uri())
    page.evaluate("openModulePage('0004_0056_4070')")
    page.click('[data-sample-view="bulk"]')
    yield page
    page.close()


def _action(page, name):
    return page.locator(f'[data-module-action="sample-bulk-{name}"]')


def _import(page):
    _action(page, "import").click()
    page.wait_for_function("sampleBulk !== null && !busy")


def _press(page, name):
    _action(page, name).click()
    page.wait_for_function("!busy")


def _prepared(page):
    return page.evaluate("calls.filter(c => c[0] === 'prepare_sample_order').map(c => c.slice(2))")


def test_old_samples_need_a_buyer_or_a_style(panel):
    assert _action(panel, "prefill").is_disabled()
    panel.fill(".sample-bulk-buyer", " J.LINDEBERG ")
    _press(panel, "prefill")
    _press(panel, "template")

    assert panel.evaluate("calls") == [
        ["download_sample_template", "J.LINDEBERG", ""],
        ["download_sample_template"],
    ]


def test_by_default_each_form_waits_for_the_user(panel):
    _import(panel)
    assert "WOVEN" in panel.inner_text(".sample-bulk-summary")
    _press(panel, "run")

    assert _prepared(panel) == [[0, False]]
    assert "Save Draft" in panel.inner_text(".sample-bulk-instruction")
    assert _action(panel, "run").inner_text() == "Đã lưu, điền Sample kế"
    _press(panel, "run")
    _press(panel, "skip")
    _press(panel, "run")
    _press(panel, "run")

    assert _prepared(panel) == [[0, False], [1, False], [2, False]]
    assert panel.inner_text(".sample-bulk-progress") == "Đã xử lý 3/3 Sample"
    assert panel.inner_text(".sample-bulk-summary") == "Bạn đã xác nhận lưu 2 Sample"
    assert "Bỏ qua 1 Sample" in panel.inner_text(".sample-bulk-skipped")
    assert _action(panel, "run").is_hidden()


def test_automatic_saving_runs_the_list_and_stops_at_a_problem(panel):
    _import(panel)
    panel.locator(".sample-bulk-autosave").click()
    panel.evaluate(
        "replies = [{ok: true, saved: true}, {ok: false, message: 'Không có Color PINK.'}]"
    )
    _press(panel, "run")
    panel.wait_for_function("sampleBulk.failure !== null && !busy")

    assert _prepared(panel) == [[0, True], [1, True]]
    assert "PINK" in panel.inner_text(".sample-bulk-instruction")
    assert _action(panel, "run").inner_text() == "Thử lại"
    _press(panel, "run")
    panel.wait_for_function("sampleBulk.index === 3 && !busy")
    assert _prepared(panel)[2:] == [[1, True], [2, True]]
    assert panel.inner_text(".sample-bulk-summary") == "App đã lưu nháp 3 Sample"
    assert panel.locator(".sample-bulk-autosave").is_hidden()
    _press(panel, "close")
    assert panel.locator(".sample-bulk-autosave").is_visible()


def test_an_unclear_save_offers_no_way_to_run_again(panel):
    _import(panel)
    panel.evaluate("replies = [{ok: false, save_uncertain: true, message: 'Chưa rõ.'}]")
    _press(panel, "run")
    panel.wait_for_function("sampleBulk.failure !== null && !busy")

    assert _action(panel, "run").is_hidden()
    assert _action(panel, "skip").is_hidden()
    _press(panel, "close")
    assert _action(panel, "import").is_visible()


def test_the_screen_fits_the_panel_width(panel, tmp_path):
    for step in ("setup", "review"):
        if step == "review":
            _import(panel)
        assert panel.evaluate(
            "() => { const p = document.querySelector('[data-sample-pane=\"bulk\"]');"
            " return p.scrollWidth <= p.clientWidth; }"
        )
        panel.screenshot(path=str(tmp_path / f"{step}.png"))
