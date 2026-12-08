"""Destination viết tắt trong file Sale ASN phải chọn được country của WFX.

Log thật: file ghi `USA`, danh sách Country Of Destination của WFX chỉ có
`United States`, nên cả hai ô Destination bị bỏ qua có warning.
"""

from __future__ import annotations

from tests.fakes.module_reflection import patch_automation
from wfx_panel.automation import sale_asn_create
from wfx_panel.automation.sale_asn_create.shipping import _destination_candidates


class _FakeTab:
    @property
    def first(self):
        return self

    def wait_for(self, **_kwargs):
        return None

    def click(self, **_kwargs):
        return None


class _FakeFrame:
    page = type("FakePage", (), {"frames": []})()

    def locator(self, selector):
        assert selector == "#tabShippingInfo"
        return _FakeTab()


_DESTINATION_SELECTORS = {"#Cell_DestinationCountry", "#Cell_FinalDestination"}


def _fill(monkeypatch, destination, accepted):
    calls: list[tuple[str, str]] = []

    def fake_set_control(_frame, selector, value, mode, timeout_s):
        calls.append((selector, value))
        if selector in _DESTINATION_SELECTORS:
            if value == accepted:
                return {"ok": True}
            return {"ok": False, "reason": "option-not-found"}
        return {"ok": True}

    patch_automation(monkeypatch, sale_asn_create, "_set_control", fake_set_control)
    patch_automation(monkeypatch, sale_asn_create, "_wait", lambda *_args: None)
    warnings = sale_asn_create._fill_shipping(
        _FakeFrame(),
        {
            "invoice_no": "INV-1",
            "invoice_date": "2026-08-01",
            "shipping_bill_no": "SB-1",
            "shipping_bill_date": "2026-08-02",
            "destination": destination,
            "factory": "FACTORY",
            "consignee_address": "CONSIGNEE",
            "ship_to": "SHIP TO",
            "shipping_mode": "AIR",
        },
        lambda _line: None,
    )
    return calls, warnings


def test_usa_falls_back_to_the_full_country_name(monkeypatch):
    calls, warnings = _fill(monkeypatch, "USA", "United States")

    country = [value for selector, value in calls if selector == "#Cell_DestinationCountry"]
    final = [value for selector, value in calls if selector == "#Cell_FinalDestination"]
    assert country == ["USA", "United States"]
    # Final Destination dùng thẳng tên đã được WFX nhận ở Country.
    assert final == ["United States"]
    assert not any("Destination" in warning for warning in warnings)


def test_value_wfx_already_accepts_is_not_rewritten(monkeypatch):
    calls, _warnings = _fill(monkeypatch, "USA", "USA")

    country = [value for selector, value in calls if selector == "#Cell_DestinationCountry"]
    assert country == ["USA"]


def test_unknown_destination_still_keeps_wfx_defaults(monkeypatch):
    calls, warnings = _fill(monkeypatch, "Atlantis", "United States")

    assert [value for selector, value in calls if selector == "#Cell_DestinationCountry"] == [
        "Atlantis"
    ]
    assert all(selector != "#Cell_FinalDestination" for selector, _ in calls)
    assert any("Destination Country" in warning for warning in warnings)


def test_destination_candidates_cover_common_abbreviations():
    assert _destination_candidates("usa")[1:] == ["United States"]
    assert _destination_candidates(" U.S.A. ")[1:] == ["United States"]
    assert _destination_candidates("US")[1:] == ["United States"]
    assert _destination_candidates("UK")[1:] == ["United Kingdom"]
    assert _destination_candidates("United States") == ["United States"]
    assert _destination_candidates("Germany") == ["Germany"]
