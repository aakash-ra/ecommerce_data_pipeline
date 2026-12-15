import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from app import config
from app.main import app
from app.routers import pipeline as pipeline_router
from app.routers import products as products_router

SECRET = "very-secret-123"

def broken(*args, **kwargs):
    raise RuntimeError("could not connect, password=" + SECRET)

def database_down(*args, **kwargs):
    raise OperationalError("SELECT 1", None, Exception("connection refused, password=" + SECRET))

@pytest.fixture
def safe_client():
    return TestClient(app, raise_server_exceptions=False)

def test_unexpected_error_gives_a_safe_500_answer(monkeypatch, safe_client):
    monkeypatch.setattr(products_router, "fetch_one", broken)
    response = safe_client.get("/products")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert SECRET not in response.text

def test_unexpected_error_is_logged_without_its_message(monkeypatch, safe_client, caplog):
    monkeypatch.setattr(products_router, "fetch_one", broken)
    safe_client.get("/products")
    assert "RuntimeError" in caplog.text
    assert "/products" in caplog.text
    assert SECRET not in caplog.text

def test_database_down_gives_503_without_details(monkeypatch, safe_client, caplog):
    monkeypatch.setattr(products_router, "fetch_one", database_down)
    response = safe_client.get("/products")
    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert SECRET not in response.text
    assert SECRET not in caplog.text

def test_pipeline_endpoint_gives_a_safe_500_answer(monkeypatch, safe_client):
    monkeypatch.setattr(config, "API_KEY", "key-for-this-test")
    monkeypatch.setattr(pipeline_router, "fetch_one", broken)
    response = safe_client.get("/pipeline/status", headers={"X-API-Key": "key-for-this-test"})
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert SECRET not in response.text

def test_unexpected_error_answer_is_documented_in_swagger(client):
    spec = client.get("/openapi.json").json()
    assert "500" in spec["paths"]["/products"]["get"]["responses"]
    assert "500" in spec["paths"]["/pipeline/run"]["post"]["responses"]