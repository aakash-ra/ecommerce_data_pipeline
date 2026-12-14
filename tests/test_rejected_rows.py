import json
from app.services.query_service import fetch_one
from etl import pipeline
from etl.rejected import prepare_rejected_rows


def rejected_item(**changes):
    item = {"entity": "products", "record_id": 7, "reason": "negative price","record": {"id": 7, "name": "Bad Item", "price": -5.0}}
    item.update(changes)
    return item


def one_row(item):
    return prepare_rejected_rows(1, [item])[0]


def test_normal_rejected_record_is_prepared_as_it_is():
    row = one_row(rejected_item())
    assert row["run_id"] == 1
    assert row["entity"] == "products"
    assert row["record_id"] == "7"
    assert row["reason"] == "negative price"
    assert json.loads(row["raw_record"]) == {"id": 7, "name": "Bad Item", "price": -5.0}


def test_long_record_id_is_cut_to_50_characters():
    row = one_row(rejected_item(record_id="x" * 80))
    assert row["record_id"] == "x" * 50


def test_missing_record_id_is_saved_as_empty():
    row = one_row(rejected_item(record_id=None))
    assert row["record_id"] is None


def test_long_reason_is_cut_to_255_characters():
    row = one_row(rejected_item(reason="r" * 400))
    assert row["reason"] == "r" * 255


def test_nul_character_and_broken_characters_are_removed():
    record = {"id": 7, "name": "Bad\u0000Name", "brand": "Pu\ud800ma"}
    row = one_row(rejected_item(record=record))
    saved = json.loads(row["raw_record"])
    assert saved["name"] == "BadName"
    assert saved["brand"] == "Puma"
    assert "\\u0000" not in row["raw_record"]


def test_nan_and_infinity_become_text_in_the_saved_record():
    record = {"id": 7, "price": float("nan"), "stock": float("inf")}
    row = one_row(rejected_item(record=record))
    saved = json.loads(row["raw_record"])
    assert saved["price"] == "nan"
    assert saved["stock"] == "inf"
    assert "NaN" not in row["raw_record"]


def test_awkward_rejected_record_can_be_saved_in_the_database():
    run_id = pipeline.create_run("INCREMENTAL")
    record = {"id": "y" * 80, "name": "Bad\u0000Name", "price": float("nan")}
    item = rejected_item(record_id="y" * 80, record=record)
    pipeline.save_rejected(run_id, [item])
    row = fetch_one("SELECT record_id, raw_record FROM rejected_records WHERE run_id = :run_id", {"run_id": run_id})
    assert row["record_id"] == "y" * 50
    assert row["raw_record"]["name"] == "BadName"
    assert row["raw_record"]["price"] == "nan"