import pytest
from sqlalchemy import text

from app.database import engine
from app.services.query_service import fetch_one
from etl import pipeline, transform
from etl.extract import ExtractError


def clean_data():
    return {
        "products": [{"id": 1, "name": "Puma Hoodie", "category": "clothing","brand": "Puma", "price": 100.0, "discount_percentage": 10,  "rating": 4.5, "stock": 5}],
        "customers": [{"id": 1, "first_name": "Riya", "last_name": "Patel","email": "riya1@example.com", "phone": "9876543210","city": "Pune", "state": "Maharashtra", "country": "India"}],
        "carts": [{"id": 1, "customer_id": 1,"items": [{"product_id": 1, "quantity": 2, "price": 100.0,"discount_percentage": 10, "total": 200.0}]}],
    }


def dirty_data():
    data = clean_data()
    data["products"].append({"id": 2, "name": "Bad Item", "category": "clothing",
                             "brand": "Puma", "price": -5.0, "discount_percentage": 0,
                             "rating": 3, "stock": 1})
    return data


def make_fake_extract(extracted):
    def fake_extract_all(*args):
        summary = {name: {"count": len(records), "extracted_at": "now"}
                   for name, records in extracted.items()}
        return extracted, summary
    return fake_extract_all


def make_failing_extract(error):
    def fake_extract_all(*args):
        raise error
    return fake_extract_all


def get_run(run_id):
    return fetch_one("SELECT * FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})


def count(table):
    return fetch_one("SELECT COUNT(*) AS count FROM " + table)["count"]


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")


def test_clean_run_is_success(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(clean_data()))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "SUCCESS"
    assert row["status"] == "SUCCESS"
    assert row["load_type"] == "INCREMENTAL"
    assert row["extracted_count"] == 3
    assert row["valid_count"] == 3
    assert row["rejected_count"] == 0
    assert row["inserted_count"] == 4
    assert row["error_message"] is None
    assert row["started_at"] is not None
    assert row["ended_at"] is not None
    assert row["duration_seconds"] is not None


def test_run_with_rejected_records_is_partial_success(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(dirty_data()))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "PARTIAL_SUCCESS"
    assert row["extracted_count"] == 4
    assert row["valid_count"] == 3
    assert row["rejected_count"] == 1
    assert count("rejected_records") == 1
    rejected = fetch_one("SELECT run_id, entity, record_id, reason FROM rejected_records")
    assert rejected["run_id"] == run_id
    assert rejected["entity"] == "products"
    assert rejected["record_id"] == "2"
    assert rejected["reason"] == "negative price"


def test_extract_failure_marks_run_failed(monkeypatch):
    error = ExtractError("Could not get products after 3 attempts")
    monkeypatch.setattr(pipeline, "extract_all", make_failing_extract(error))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["status"] == "FAILED"
    assert row["error_message"] == "Could not get products after 3 attempts"
    assert count("products") == 0


def test_unexpected_error_stores_only_the_error_type(monkeypatch):
    error = RuntimeError("secret detail about riya@example.com")
    monkeypatch.setattr(pipeline, "extract_all", make_failing_extract(error))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["error_message"] == "RuntimeError"


def test_second_run_is_blocked_while_one_is_active():
    first_id = pipeline.create_run("INCREMENTAL")
    with pytest.raises(pipeline.AlreadyRunningError):
        pipeline.create_run("INCREMENTAL")
    assert get_run(first_id)["status"] == "PENDING"
    assert count("pipeline_runs") == 1


def test_new_run_is_allowed_after_the_previous_one_finishes(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(clean_data()))
    first_id, _ = pipeline.run_now()
    second_id, status = pipeline.run_now()
    row = get_run(second_id)
    assert second_id == first_id + 1
    assert status == "SUCCESS"
    assert row["inserted_count"] == 0
    assert row["unchanged_count"] == 4
    assert count("products") == 1


def test_failed_run_does_not_block_the_next_run(monkeypatch):
    error = ExtractError("Could not get products after 3 attempts")
    monkeypatch.setattr(pipeline, "extract_all", make_failing_extract(error))
    _, first_status = pipeline.run_now()
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(clean_data()))
    _, second_status = pipeline.run_now()
    assert first_status == "FAILED"
    assert second_status == "SUCCESS"


def test_stale_run_is_cleared_automatically():
    stale_id = pipeline.create_run("INCREMENTAL")
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET created_at = CURRENT_TIMESTAMP - INTERVAL '2 hours'"))
    new_id = pipeline.create_run("INCREMENTAL")
    stale = get_run(stale_id)
    assert new_id != stale_id
    assert stale["status"] == "FAILED"
    assert "stale" in stale["error_message"]


def test_full_load_type_is_recorded(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(clean_data()))
    run_id, status = pipeline.run_now("FULL")
    assert status == "SUCCESS"
    assert get_run(run_id)["load_type"] == "FULL"