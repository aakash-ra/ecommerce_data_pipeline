import pytest
from app.services.query_service import fetch_one
from etl import load, pipeline, transform

def product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}
    record.update(changes)
    return record


def item(product_id, quantity=1, price=100.0):
    return {"product_id": product_id, "quantity": quantity, "price": price, "discount_percentage": 10}


def sample_raw():
    products = [product(id=1), product(id=2, name="Nova Cap", price=50.0)]
    customers = [customer(id=1), customer(id=2, email="meera2@example.com")]
    carts = [
        {"id": 1, "customer_id": 1, "items": [item(1, 2), item(2, 1, 50.0)]},
        {"id": 2, "customer_id": 2, "items": [item(1, 1)]},
    ]
    return {"products": products, "customers": customers, "carts": carts}


def build_tables(raw):
    products, _ = transform.transform_products(raw["products"])
    customers, _ = transform.transform_customers(raw["customers"])
    carts, cart_items, _ = transform.transform_carts(raw["carts"], customers, products)
    return {"products": products, "customers": customers, "carts": carts, "cart_items": cart_items}


def count(table):
    return fetch_one("SELECT COUNT(*) AS count FROM " + table)["count"]


def get_run(run_id):
    return fetch_one("SELECT * FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})


def make_fake_extract(raw):
    def fake_extract_all(*args):
        summary = {name: {"count": len(records), "extracted_at": "now"} for name, records in raw.items()}
        return raw, summary
    return fake_extract_all


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")


def test_removed_cart_item_is_deleted_and_analytics_follow():
    load.load_all(build_tables(sample_raw()))
    raw = sample_raw()
    raw["carts"][0]["items"] = [item(1, 2)]
    totals = load.load_all(build_tables(raw))
    assert totals["deleted"] == 1
    assert count("cart_items") == 2
    gone = fetch_one("SELECT COUNT(*) AS count FROM cart_items WHERE cart_id = 1 AND product_id = 2")
    assert gone["count"] == 0
    cart_sum = fetch_one("SELECT SUM(total) AS total FROM cart_items WHERE cart_id = 1")
    assert float(cart_sum["total"]) == 180.0


def test_removed_cart_is_deleted_together_with_its_items():
    load.load_all(build_tables(sample_raw()))
    raw = sample_raw()
    raw["carts"] = [raw["carts"][0]]
    totals = load.load_all(build_tables(raw))
    assert totals["deleted"] == 2
    assert count("carts") == 1
    assert count("cart_items") == 2


def test_removed_product_and_customer_are_deleted():
    load.load_all(build_tables(sample_raw()))
    raw = sample_raw()
    raw["products"] = [raw["products"][0]]
    raw["customers"] = [raw["customers"][0]]
    raw["carts"] = [{"id": 1, "customer_id": 1, "items": [item(1, 2)]}]
    totals = load.load_all(build_tables(raw))
    assert totals["deleted"] == 5
    assert count("products") == 1
    assert count("customers") == 1
    assert count("carts") == 1
    assert count("cart_items") == 1


def test_empty_source_is_refused_on_incremental_load():
    load.load_all(build_tables(sample_raw()))
    empty = {"products": [], "customers": [], "carts": []}
    with pytest.raises(load.EmptySourceError) as error:
        load.load_all(build_tables(empty))
    assert "Nothing was deleted" in str(error.value)
    assert count("products") == 2
    assert count("customers") == 2
    assert count("carts") == 2
    assert count("cart_items") == 3


def test_full_load_is_allowed_to_replace_with_an_empty_source():
    load.load_all(build_tables(sample_raw()))
    empty = {"products": [], "customers": [], "carts": []}
    load.load_all(build_tables(empty), "FULL")
    assert count("products") == 0
    assert count("cart_items") == 0


def test_run_reports_the_deleted_count(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(sample_raw()))
    pipeline.run_now()
    raw = sample_raw()
    raw["products"] = [raw["products"][0]]
    raw["carts"][0]["items"] = [item(1, 2)]
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(raw))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "SUCCESS"
    assert row["deleted_count"] == 2
    assert count("products") == 1
    assert count("cart_items") == 2


def test_run_with_an_empty_source_fails_and_keeps_the_data(monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(sample_raw()))
    pipeline.run_now()
    empty = {"products": [], "customers": [], "carts": []}
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(empty))
    run_id, status = pipeline.run_now()
    row = get_run(run_id)
    assert status == "FAILED"
    assert "Nothing was deleted" in row["error_message"]
    assert row["deleted_count"] == 0
    assert row["load_committed_at"] is None
    assert count("products") == 2
    assert count("cart_items") == 3