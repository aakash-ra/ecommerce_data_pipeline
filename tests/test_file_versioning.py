import json
from datetime import date
import pytest
from app.services.query_service import fetch_one
from etl import extract, pipeline, transform

EXPECTED_FILES = {
    "raw": ["products.json", "customers.json", "carts.json"],
    "processed": ["products.csv", "products.parquet", "customers.csv", "carts.csv","cart_items.csv"],
    "rejected": ["rejected_records.json"],
}


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def good_data(product_name="Puma Hoodie", with_bad_product=False):
    products = [{"id": 1, "name": product_name, "category": "clothing", "brand": "Puma","price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}]
    if with_bad_product:
        products.append({"id": 2, "name": "Bad Item", "category": "clothing", "brand": "Puma","price": -5.0, "discount_percentage": 0, "rating": 3, "stock": 1})
    customers = [{"id": 1, "first_name": "Riya", "last_name": "Patel",
                  "email": "riya.patel1@example.com", "phone": "9876543210","city": "Pune", "state": "Maharashtra", "country": "India"}]
    carts = [{"id": 1, "customer_id": 1, "items": [{"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}]}]
    return {"products": products, "customers": customers, "carts": carts}


@pytest.fixture
def source_data(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "RAW_DATA_DIR", tmp_path / "raw")
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")
    source = {"data": good_data()}

    def fake_get(url, params=None, timeout=None):
        endpoint = url.rsplit("/", 1)[1]
        records = source["data"][endpoint]
        return FakeResponse({endpoint: records, "total": len(records)})

    monkeypatch.setattr(extract.requests, "get", fake_get)
    return source


def run_folder(tmp_path, kind, run_id):
    return tmp_path / kind / date.today().isoformat() / ("run_" + str(run_id))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_two_runs_on_the_same_day_keep_their_own_files(source_data, tmp_path):
    first_id, first_status = pipeline.run_now()
    source_data["data"] = good_data(product_name="Renamed Hoodie")
    second_id, second_status = pipeline.run_now()
    assert (first_status, second_status) == ("SUCCESS", "SUCCESS")
    assert first_id != second_id
    for kind, names in EXPECTED_FILES.items():
        for run_id in (first_id, second_id):
            for name in names:
                assert (run_folder(tmp_path, kind, run_id) / name).is_file()
    first_raw = read_json(run_folder(tmp_path, "raw", first_id) / "products.json")
    second_raw = read_json(run_folder(tmp_path, "raw", second_id) / "products.json")
    assert first_raw["records"][0]["name"] == "Puma Hoodie"
    assert second_raw["records"][0]["name"] == "Renamed Hoodie"


def test_run_history_shows_the_folders_of_the_run(source_data):
    run_id, _ = pipeline.run_now()
    row = fetch_one("SELECT raw_folder, processed_folder, rejected_folder ""FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})
    ending = date.today().isoformat() + "/run_" + str(run_id)
    assert row["raw_folder"] == "data/raw/" + ending
    assert row["processed_folder"] == "data/processed/" + ending
    assert row["rejected_folder"] == "data/rejected/" + ending


def test_history_api_shows_the_folders(client, source_data):
    run_id = client.post("/pipeline/run").json()["run_id"]
    ending = "/run_" + str(run_id)
    detail = client.get("/pipeline/history/" + str(run_id)).json()
    assert detail["raw_folder"].endswith(ending)
    assert detail["processed_folder"].endswith(ending)
    assert detail["rejected_folder"].endswith(ending)
    newest = client.get("/pipeline/history").json()["items"][0]
    assert newest["raw_folder"] == detail["raw_folder"]


def test_run_fails_instead_of_overwriting_an_existing_folder(source_data, tmp_path):
    old_folder = run_folder(tmp_path, "raw", 1)
    old_folder.mkdir(parents=True)
    (old_folder / "products.json").write_text("old data", encoding="utf-8")
    run_id, status = pipeline.run_now()
    assert run_id == 1
    assert status == "FAILED"
    row = fetch_one("SELECT error_message FROM pipeline_runs WHERE run_id = 1")
    assert row["error_message"] == "FileExistsError"
    assert (old_folder / "products.json").read_text(encoding="utf-8") == "old data"


def test_rejected_file_of_each_run_matches_the_database(source_data, tmp_path):
    first_id, _ = pipeline.run_now()
    source_data["data"] = good_data(with_bad_product=True)
    second_id, second_status = pipeline.run_now()
    assert second_status == "PARTIAL_SUCCESS"
    first_file = read_json(run_folder(tmp_path, "rejected", first_id) / "rejected_records.json")
    second_file = read_json(run_folder(tmp_path, "rejected", second_id) / "rejected_records.json")
    assert first_file == []
    assert len(second_file) == 1
    in_database = fetch_one("SELECT COUNT(*) AS count FROM rejected_records " "WHERE run_id = :run_id", {"run_id": second_id})["count"]
    assert in_database == len(second_file)