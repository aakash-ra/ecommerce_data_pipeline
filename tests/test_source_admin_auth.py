from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from source_api import main as source_main

KEY = "source-test-key"
PRODUCT = {"id": 1, "name": "Test", "category": "toys", "brand": "Acme", "price": 10.0,
           "discount_percentage": 0, "rating": 4.0, "stock": 5}

ADMIN_REQUESTS = [
    ("POST", "/admin/add-product?name=New&category=toys&brand=Acme&price=20"),
    ("PUT", "/admin/products/1/price?price=5"),
    ("POST", "/admin/simulate?mode=normal"),
]


@pytest.fixture
def source(monkeypatch):
    saved = []
    monkeypatch.setenv("API_KEY", KEY)
    monkeypatch.setattr(source_main, "load_data", lambda file_name: [dict(PRODUCT)])
    monkeypatch.setattr(source_main, "save_data", lambda file_name, records: saved.append(records))
    monkeypatch.setitem(source_main.simulation, "mode", "normal")
    monkeypatch.setitem(source_main.simulation, "count", 0)
    return SimpleNamespace(client=TestClient(source_main.app), saved=saved)


def test_admin_endpoints_refuse_requests_without_a_key(source):
    for method, url in ADMIN_REQUESTS:
        response = source.client.request(method, url)
        assert response.status_code == 401, url
        assert response.json() == {"detail": "Invalid or missing API key"}
    assert source.saved == []


def test_admin_endpoints_refuse_a_wrong_key(source):
    for method, url in ADMIN_REQUESTS:
        response = source.client.request(method, url, headers={"X-API-Key": "wrong-key"})
        assert response.status_code == 401, url
    assert source.saved == []


def test_admin_endpoints_refuse_everything_when_no_key_is_set_on_the_server(source, monkeypatch):
    monkeypatch.delenv("API_KEY")
    for method, url in ADMIN_REQUESTS:
        response = source.client.request(method, url, headers={"X-API-Key": KEY})
        assert response.status_code == 401, url
    assert source.saved == []


def test_admin_endpoints_work_with_the_right_key(source):
    for method, url in ADMIN_REQUESTS:
        response = source.client.request(method, url, headers={"X-API-Key": KEY})
        assert response.status_code == 200, url
    assert len(source.saved) == 2
    assert source.saved[1][0]["price"] == 5


def test_reading_endpoints_stay_open_without_a_key(source):
    response = source.client.get("/products")
    assert response.status_code == 200
    assert response.json()["total"] == 1