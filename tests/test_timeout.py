import time
from datetime import datetime, timedelta
import pytest
from app.services.query_service import fetch_one
from etl import pipeline, transform

def clean_data():
    return {
        "products": [{"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}],
        "customers": [{"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}],
        "carts": [{"id": 1, "customer_id": 1, "items": [{"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}]}],
    }


def make_extract(seconds_to_wait):
    def fake_extract_all(*args):
        time.sleep(seconds_to_wait)
        data = clean_data()
        summary = {name: {"count": len(records), "extracted_at": "now"} for name, records in data.items()}
        return data, summary
    return fake_extract_all


def get_run(run_id):
    return fetch_one("SELECT * FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")


def test_check_timeout_passes_inside_the_limit():
    pipeline.check_timeout(datetime.now())


def test_check_timeout_stops_after_the_limit(monkeypatch):
    monkeypatch.setattr(pipeline, "PIPELINE_TIMEOUT_MINUTES", 1)
    with pytest.raises(pipeline.PipelineTimeoutError):
        pipeline.check_timeout(datetime.now() - timedelta(minutes=2))


def test_run_that_takes_too_long_is_stopped_before_loading(monkeypatch):
    monkeypatch.setattr(pipeline, "PIPELINE_TIMEOUT_MINUTES", 0.001)
    monkeypatch.setattr(pipeline, "extract_all", make_extract(0.2))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["status"] == "FAILED"
    assert "time limit" in row["error_message"]
    assert row["extracted_count"] == 3
    assert fetch_one("SELECT COUNT(*) AS count FROM products")["count"] == 0


def test_new_run_can_start_after_a_timeout(monkeypatch):
    monkeypatch.setattr(pipeline, "PIPELINE_TIMEOUT_MINUTES", 0.001)
    monkeypatch.setattr(pipeline, "extract_all", make_extract(0.2))
    _, first_status = pipeline.run_now()
    monkeypatch.setattr(pipeline, "PIPELINE_TIMEOUT_MINUTES", 120)
    monkeypatch.setattr(pipeline, "extract_all", make_extract(0))
    _, second_status = pipeline.run_now()
    assert first_status == "FAILED"
    assert second_status == "SUCCESS"