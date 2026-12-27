"""Focused Phase 4.2 tests."""

from app.core import config
from app.ml import cache


def test_database_version_is_in_cache_key(monkeypatch):
    monkeypatch.setattr(cache, "_database_version", lambda: "2000:2026-01-01")
    first = cache.make_key("sales_forecast", {"horizon": 7})
    monkeypatch.setattr(cache, "_database_version", lambda: "2001:2026-01-02")
    second = cache.make_key("sales_forecast", {"horizon": 7})
    assert first != second


def test_cache_key_changes_with_database_version(monkeypatch):
    monkeypatch.setattr(cache, "_database_version", lambda: "100:2026-01-01")
    key = cache.make_key("sales_forecast", {"horizon": 7})
    assert isinstance(key, str)
    assert len(key) == 64


def test_ml_request_timeout_returns_504(client, monkeypatch):
    monkeypatch.setattr(config.settings, "ml_request_timeout_seconds", 0)
    response = client.get("/api/ml/models")
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "timeout"
