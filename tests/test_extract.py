import json
from datetime import datetime
import pytest
import requests
from etl import extract


class FakeResponse:
    def __init__(self, status_code=200, data=None, bad_json=False):
        self.status_code = status_code
        self.data = data
        self.bad_json = bad_json

    def json(self):
        if self.bad_json:
            raise ValueError("not json")
        return self.data


def make_page(endpoint, records, total, skip=0, limit=20):
    return {"total": total, "skip": skip, "limit": limit, endpoint: records}


@pytest.fixture(autouse=True)
def fast_settings(monkeypatch):
    monkeypatch.setattr(extract.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(extract, "MAX_RETRIES", 3)
    monkeypatch.setattr(extract, "PAGE_SIZE", 20)


def test_get_page_success(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return FakeResponse(200, make_page("products", [{"id": 1}], 1))

    monkeypatch.setattr(extract.requests, "get", fake_get)
    data = extract.get_page("products", 0, 20)
    assert data["total"] == 1
    assert data["products"] == [{"id": 1}]


def test_timeout_value_is_sent(monkeypatch):
    seen = {}

    def fake_get(url, params=None, timeout=None):
        seen["timeout"] = timeout
        return FakeResponse(200, make_page("products", [], 0))

    monkeypatch.setattr(extract.requests, "get", fake_get)
    extract.get_page("products", 0, 20)
    assert seen["timeout"] == extract.REQUEST_TIMEOUT_SECONDS


def test_retries_then_succeeds(monkeypatch):
    responses = [FakeResponse(500), FakeResponse(500),
                 FakeResponse(200, make_page("products", [], 0))]
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(url)
        return responses[len(calls) - 1]

    monkeypatch.setattr(extract.requests, "get", fake_get)
    data = extract.get_page("products", 0, 20)
    assert data["total"] == 0
    assert len(calls) == 3


def test_server_error_every_time_raises(monkeypatch):
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(url)
        return FakeResponse(500)

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)
    assert len(calls) == 3


def test_connection_error_raises(monkeypatch):
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append(url)
        raise requests.ConnectionError("source is down")

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)
    assert len(calls) == 3


def test_timeout_raises(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        raise requests.Timeout("too slow")

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)


def test_invalid_json_raises(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return FakeResponse(200, bad_json=True)

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)


def test_wrong_response_shape_raises(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        return FakeResponse(200, {"something": "else"})

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)


def test_pagination_collects_all_pages(monkeypatch):
    all_records = [{"id": number} for number in range(1, 6)]
    monkeypatch.setattr(extract, "PAGE_SIZE", 2)
    skips = []

    def fake_get(url, params=None, timeout=None):
        skip = params["skip"]
        limit = params["limit"]
        skips.append(skip)
        page = all_records[skip:skip + limit]
        return FakeResponse(200, make_page("products", page, 5, skip, limit))

    monkeypatch.setattr(extract.requests, "get", fake_get)
    records, total = extract.get_all_records("products")
    assert records == all_records
    assert total == 5
    assert skips == [0, 2, 4]


def test_save_raw_writes_file(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "RAW_DATA_DIR", tmp_path)
    extract.save_raw("products", [{"id": 1}], 1, datetime(2026, 12, 11, 10, 0))
    path = tmp_path / "2026-12-11" / "products.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["endpoint"] == "products"
    assert content["total"] == 1
    assert content["records"] == [{"id": 1}]


def test_extract_all_returns_records_and_counts(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "RAW_DATA_DIR", tmp_path)

    def fake_get(url, params=None, timeout=None):
        endpoint = url.rsplit("/", 1)[1]
        return FakeResponse(200, make_page(endpoint, [{"id": 1}, {"id": 2}], 2))

    monkeypatch.setattr(extract.requests, "get", fake_get)
    extracted, summary = extract.extract_all()
    assert summary["products"]["count"] == 2
    assert summary["customers"]["count"] == 2
    assert summary["carts"]["count"] == 2
    assert "extracted_at" in summary["products"]
    assert len(list(tmp_path.glob("*/products.json"))) == 1