"""Theo dõi request GetData giả cho luồng Sale ASN Documents."""

from __future__ import annotations

from types import SimpleNamespace

from tests.fakes.wfx_dom import patch_automation


def wire_search_requests(monkeypatch, docs, *, answered=True) -> list[bool]:
    closed: list[bool] = []
    tracker = SimpleNamespace(close=lambda: closed.append(True))
    patch_automation(monkeypatch, docs, "_grid_signature", lambda _frame: "before")
    patch_automation(monkeypatch, docs, "_GridRequests", lambda *_a: tracker)
    patch_automation(
        monkeypatch, docs, "_wait_grid_reflects_search", lambda *_a, **_k: answered
    )
    return closed
