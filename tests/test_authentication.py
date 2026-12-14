import pytest
from fastapi.testclient import TestClient
from app import config
from app.main import app
from app.routers import pipeline as pipeline_router
from app.services.query_service import fetch_one

GOOD_KEY = "good-key-for-tests"
WRONG_KEY = "wrong-key-for-tests"

PROTECTED = [
    ("POST", "/pipeline/run"),
    ("GET", "/pipeline/status"),
    ("GET", "/pipeline/history"),
    ("GET", "/pipeline/history/1"),
    ("GET", "/pipeline/rejected-records"),
]


@pytest.fixture(autouse=True)
def prepare(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", GOOD_KEY)
    monkeypatch.setattr(pipeline_router, "run_pipeline", lambda run_id, load_type: "SUCCESS")


@pytest.fixture
def open_client():
    return TestClient(app)


def run_count():
    return fetch_one("SELECT COUNT(*) AS count FROM pipeline_runs")["count"]


@pytest.mark.parametrize("method, url", PROTECTED)
def test_pipeline_endpoints_refuse_a_missing_key(open_client, method, url):
    response = open_client.request(method, url)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}


@pytest.mark.parametrize("method, url", PROTECTED)
def test_pipeline_endpoints_refuse_a_wrong_key(open_client, method, url):
    response = open_client.request(method, url, headers={"X-API-Key": WRONG_KEY})
    assert response.status_code == 401


def test_a_refused_request_does_not_start_a_run(open_client):
    open_client.post("/pipeline/run")
    open_client.post("/pipeline/run", headers={"X-API-Key": WRONG_KEY})
    assert run_count() == 0


def test_the_right_key_starts_a_run(open_client):
    response = open_client.post("/pipeline/run", headers={"X-API-Key": GOOD_KEY})
    assert response.status_code == 202
    assert run_count() == 1


def test_the_right_key_can_read_status_history_and_rejected_records(open_client):
    headers = {"X-API-Key": GOOD_KEY}
    assert open_client.get("/pipeline/status", headers=headers).status_code == 200
    assert open_client.get("/pipeline/history", headers=headers).status_code == 200
    assert open_client.get("/pipeline/rejected-records", headers=headers).status_code == 200


@pytest.mark.parametrize("not_set", [None, ""])
def test_nothing_is_allowed_when_no_key_is_set_in_env(open_client, monkeypatch, not_set):
    monkeypatch.setattr(config, "API_KEY", not_set)
    response = open_client.get("/pipeline/status", headers={"X-API-Key": GOOD_KEY})
    assert response.status_code == 401


def test_data_endpoints_stay_open(open_client):
    assert open_client.get("/health").status_code == 200
    assert open_client.get("/products").status_code == 200
    assert open_client.get("/customers").status_code == 200
    assert open_client.get("/carts").status_code == 200
    assert open_client.get("/analytics/summary").status_code == 200


def test_the_key_is_never_written_to_the_logs(open_client, caplog):
    open_client.get("/pipeline/status", headers={"X-API-Key": WRONG_KEY})
    open_client.get("/pipeline/status", headers={"X-API-Key": GOOD_KEY})
    assert "refused" in caplog.text
    assert WRONG_KEY not in caplog.text
    assert GOOD_KEY not in caplog.text