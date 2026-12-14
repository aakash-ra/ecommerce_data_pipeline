import pytest
from sqlalchemy import text
from app.database import engine
from app.services.query_service import fetch_one
from etl import load, pipeline, transform

class Crash(BaseException):
    pass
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


def make_heartbeat_old():
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET heartbeat_at = CURRENT_TIMESTAMP - INTERVAL '2 hours'"))


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")
    monkeypatch.setattr(pipeline, "extract_all", fake_extract_all)


def test_successful_load_saves_the_marker_and_counts(client):
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "PARTIAL_SUCCESS"
    assert row["load_committed_at"] is not None
    assert row["inserted_count"] > 0
    detail = client.get("/pipeline/history/" + str(run_id)).json()
    assert detail["load_committed_at"] is not None


def test_failed_load_leaves_no_marker_and_no_data(monkeypatch):
    real_merge = load.merge_table

    def fail_on_cart_items(connection, table, key_columns, columns, staged_count):
        if table == "cart_items":
            raise RuntimeError("cart items broke")
        return real_merge(connection, table, key_columns, columns, staged_count)

    monkeypatch.setattr(load, "merge_table", fail_on_cart_items)
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["load_committed_at"] is None
    assert count("products") == 0


def test_run_interrupted_after_data_saved_is_marked_partial_success():
    run_id = pipeline.create_run("INCREMENTAL")
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET status = 'RUNNING', load_committed_at = CURRENT_TIMESTAMP"))
    make_heartbeat_old()
    pipeline.create_run("INCREMENTAL")
    row = get_run(run_id)
    assert row["status"] == "PARTIAL_SUCCESS"
    assert "interrupted after its data was saved" in row["error_message"]


def test_crash_after_the_data_was_saved_is_recovered_as_partial_success(monkeypatch):
    def crash(run_id, rejected):
        raise Crash()

    monkeypatch.setattr(pipeline, "save_rejected", crash)
    run_id = pipeline.create_run("INCREMENTAL")
    with pytest.raises(Crash):
        pipeline.run_pipeline(run_id, "INCREMENTAL")
    assert get_run(run_id)["status"] == "RUNNING"
    make_heartbeat_old()
    pipeline.create_run("INCREMENTAL")
    row = get_run(run_id)
    assert row["status"] == "PARTIAL_SUCCESS"
    assert "interrupted after its data was saved" in row["error_message"]
    assert row["inserted_count"] > 0
    assert count("products") == 1