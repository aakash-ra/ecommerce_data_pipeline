import pytest
from app.routers import products as products_router
from etl import load, pipeline, transform


def product(product_id, name, category, price, stock):
    return {"id": product_id, "name": name, "category": category, "brand": "Puma","price": price, "discount_percentage": 10, "rating": 4.0, "stock": stock}


def customer(customer_id, email):
    return {"id": customer_id, "first_name": "Riya", "last_name": "Patel", "email": email,"phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}


def item(product_id, quantity, price):
    return {"product_id": product_id, "quantity": quantity, "price": price,"discount_percentage": 10, "total": price * quantity}


def api_data(with_bad_product=False):
    data = {
        "products": [product(1, "Puma Hoodie", "clothing", 100.0, 5)],
        "customers": [customer(1, "riya1@example.com")],
        "carts": [{"id": 1, "customer_id": 1, "items": [item(1, 2, 100.0)]}],
    }
    if with_bad_product:
        data["products"].append(product(2, "Bad Item", "clothing", -5.0, 1))
    return data


def make_fake_extract(extracted):
    def fake_extract_all(*args):
        summary = {name: {"count": len(records), "extracted_at": "now"}
                   for name, records in extracted.items()}
        return extracted, summary
    return fake_extract_all


@pytest.fixture(autouse=True)
def isolated_output(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")


@pytest.fixture
def seeded():
    raw_products = [
        product(1, "Puma Hoodie", "clothing", 100.0, 5),
        product(2, "Nova Cap", "clothing", 50.0, 40),
        product(3, "Pixel Earbuds", "electronics", 200.0, 0),
    ]
    raw_customers = [customer(1, "riya1@example.com"), customer(2, "meera2@example.com")]
    raw_carts = [
        {"id": 1, "customer_id": 1, "items": [item(1, 2, 100.0), item(2, 1, 50.0)]},
        {"id": 2, "customer_id": 2, "items": [item(1, 1, 100.0)]},
    ]
    products, _ = transform.transform_products(raw_products)
    customers, _ = transform.transform_customers(raw_customers)
    carts, cart_items, _ = transform.transform_carts(raw_carts, customers, products)
    load.load_all({"products": products, "customers": customers,
                   "carts": carts, "cart_items": cart_items})


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


def test_list_products(client, seeded):
    body = client.get("/products").json()
    assert body["total"] == 3
    assert len(body["items"]) == 3


def test_products_pagination(client, seeded):
    first = client.get("/products", params={"skip": 0, "limit": 2}).json()
    second = client.get("/products", params={"skip": 2, "limit": 2}).json()
    assert first["total"] == 3
    assert [row["product_id"] for row in first["items"]] == [1, 2]
    assert [row["product_id"] for row in second["items"]] == [3]


def test_products_filter_by_category(client, seeded):
    body = client.get("/products", params={"category": "clothing"}).json()
    assert body["total"] == 2
    assert all(row["category"] == "clothing" for row in body["items"])
    assert client.get("/products", params={"category": "CLOTHING"}).json()["total"] == 2
    assert client.get("/products", params={"category": "toys"}).json()["total"] == 0


def test_invalid_pagination_values_are_rejected(client, seeded):
    assert client.get("/products", params={"limit": 0}).status_code == 422
    assert client.get("/products", params={"skip": -1}).status_code == 422


def test_get_one_product(client, seeded):
    response = client.get("/products/1")
    assert response.status_code == 200
    assert response.json()["name"] == "Puma Hoodie"


def test_unknown_or_invalid_product_id(client, seeded):
    assert client.get("/products/999").status_code == 404
    assert client.get("/products/abc").status_code == 422


def test_product_statistics(client, seeded):
    body = client.get("/products/statistics").json()
    summary = body["summary"]
    assert summary["total_products"] == 3
    assert summary["average_price"] == pytest.approx(116.67)
    assert summary["min_price"] == pytest.approx(50.0)
    assert summary["max_price"] == pytest.approx(200.0)
    assert summary["total_stock"] == 45
    assert summary["inventory_value"] == pytest.approx(2500.0)
    by_category = {row["category"]: row for row in body["by_category"]}
    assert by_category["clothing"]["product_count"] == 2
    assert by_category["clothing"]["average_price"] == pytest.approx(75.0)
    assert by_category["electronics"]["product_count"] == 1


def test_low_stock_report(client, seeded, monkeypatch):
    monkeypatch.setattr(products_router, "LOW_STOCK_THRESHOLD", 10)
    body = client.get("/products/low-stock").json()
    assert body["threshold"] == 10
    assert body["count"] == 2
    assert [row["product_id"] for row in body["items"]] == [3, 1]


def test_customers_list_and_detail(client, seeded):
    assert client.get("/customers").json()["total"] == 2
    detail = client.get("/customers/1").json()
    assert detail["email"] == "riya1@example.com"
    assert detail["full_name"] == "Riya Patel"


def test_unknown_customer_returns_404(client, seeded):
    assert client.get("/customers/999").status_code == 404
    assert client.get("/customers/999/carts").status_code == 404


def test_customer_carts_include_items(client, seeded):
    body = client.get("/customers/1/carts").json()
    assert body["count"] == 1
    assert len(body["carts"][0]["items"]) == 2


def test_carts_list(client, seeded):
    body = client.get("/carts").json()
    assert body["total"] == 2
    assert len(body["items"]) == 2


def test_cart_detail_has_items_and_total(client, seeded):
    cart = client.get("/carts/1").json()
    assert cart["cart_total"] == pytest.approx(225.0)
    assert len(cart["items"]) == 2
    assert cart["items"][0]["product_id"] == 1


def test_unknown_cart_returns_404(client, seeded):
    assert client.get("/carts/999").status_code == 404


def test_pipeline_status_before_any_run(client):
    body = client.get("/pipeline/status").json()
    assert body == {"message": "The pipeline has not run yet"}


def test_trigger_run_returns_run_id_and_run_finishes(client, monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(api_data()))
    response = client.post("/pipeline/run")
    assert response.status_code == 202
    assert response.json()["status"] == "PENDING"
    run_id = response.json()["run_id"]
    detail = client.get("/pipeline/history/" + str(run_id)).json()
    assert detail["status"] == "SUCCESS"
    assert detail["inserted_count"] == 4


def test_trigger_is_blocked_while_a_run_is_active(client):
    pipeline.create_run("INCREMENTAL")
    response = client.post("/pipeline/run")
    assert response.status_code == 409


def test_invalid_load_type_is_rejected(client):
    response = client.post("/pipeline/run", params={"load_type": "weekly"})
    assert response.status_code == 422


def test_status_and_history_after_a_run(client, monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all", make_fake_extract(api_data()))
    run_id = client.post("/pipeline/run").json()["run_id"]
    status = client.get("/pipeline/status").json()
    assert status["is_running"] is False
    assert status["latest_run"]["status"] == "SUCCESS"
    history = client.get("/pipeline/history").json()
    assert history["total"] == 1
    assert history["items"][0]["run_id"] == run_id
    assert client.get("/pipeline/history/999").status_code == 404


def test_rejected_records_can_be_filtered(client, monkeypatch):
    monkeypatch.setattr(pipeline, "extract_all",
                        make_fake_extract(api_data(with_bad_product=True)))
    run_id = client.post("/pipeline/run").json()["run_id"]
    everything = client.get("/pipeline/rejected-records").json()
    assert everything["total"] == 1
    assert everything["items"][0]["reason"] == "negative price"
    by_run = client.get("/pipeline/rejected-records", params={"run_id": run_id}).json()
    assert by_run["total"] == 1
    by_entity = client.get("/pipeline/rejected-records", params={"entity": "products"}).json()
    assert by_entity["total"] == 1
    other_entity = client.get("/pipeline/rejected-records", params={"entity": "carts"}).json()
    assert other_entity["total"] == 0
    unknown_run = client.get("/pipeline/rejected-records", params={"run_id": 999}).json()
    assert unknown_run["total"] == 0


def test_analytics_summary(client, seeded):
    body = client.get("/analytics/summary").json()
    assert body["total_products"] == 3
    assert body["total_customers"] == 2
    assert body["total_carts"] == 2
    assert body["total_inventory_stock_value"] == pytest.approx(2500.0)


def test_top_products_by_price(client, seeded):
    body = client.get("/analytics/top-products-by-price").json()
    assert [row["product_id"] for row in body] == [3, 1, 2]


def test_top_products_by_cart_quantity(client, seeded):
    body = client.get("/analytics/top-products-by-cart-quantity").json()
    assert body[0]["product_id"] == 1
    assert body[0]["total_quantity"] == 3
    assert body[1]["product_id"] == 2


def test_customer_cart_amounts(client, seeded):
    body = client.get("/analytics/customer-cart-amounts").json()
    assert "not confirmed" in body["note"]
    assert body["items"][0]["customer_id"] == 1
    assert body["items"][0]["total_cart_amount"] == pytest.approx(225.0)
    assert body["items"][1]["total_cart_amount"] == pytest.approx(90.0)