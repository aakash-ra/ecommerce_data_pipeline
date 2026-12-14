import pytest
from app.services.query_service import fetch_one
from etl import pipeline, transform


def mixed_data():
    return {
        "products": [
            {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5},
            {"id": 2, "name": "Bad Item", "category": "clothing", "brand": "Puma", "price": -5.0, "discount_percentage": 0, "rating": 3, "stock": 1},
        ],
        "customers": [{"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}],
        "carts": [{"id": 1, "customer_id": 1, "items": [{"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}]}],
    }


def fake_extract_all(*args):
    data = mixed_data()
    summary = {name: {"count": len(records), "extracted_at": "now"} for name, records in data.items()}
    return data, summary


def count(table):
    return fetch_one("SELECT COUNT(*) AS count FROM " + table)["count"]


def get_run(run_id):
    return fetch_one("SELECT * FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")
    monkeypatch.setattr(pipeline, "extract_all", fake_extract_all)


def test_rejected_storage_failure_keeps_the_loaded_data(monkeypatch):
    def too_long_entity_rows(run_id, rejected):
        return [{"run_id": run_id, "entity": "e" * 40, "record_id": "2","reason": "negative price", "raw_record": "{}"}]

    monkeypatch.setattr(pipeline, "prepare_rejected_rows", too_long_entity_rows)
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "PARTIAL_SUCCESS"
    assert row["status"] == "PARTIAL_SUCCESS"
    assert "rejected records could not be saved" in row["error_message"]
    assert row["rejected_count"] == 1
    assert row["inserted_count"] > 0
    assert count("products") == 1
    assert count("rejected_records") == 0


def test_load_failure_marks_the_run_failed_and_saves_nothing(monkeypatch):
    def broken_load(tables, load_type, run_id=None):
        raise RuntimeError("load broke")

    monkeypatch.setattr(pipeline, "load_all", broken_load)
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["status"] == "FAILED"
    assert row["error_message"] == "RuntimeError"
    assert count("products") == 0
    assert count("rejected_records") == 0