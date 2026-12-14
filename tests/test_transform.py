from datetime import date
import json
import pandas as pd
import pytest
from etl import transform


def good_product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "Clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def good_customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya.patel1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}
    record.update(changes)
    return record


def good_item(**changes):
    item = {"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10, "total": 200.0}
    item.update(changes)
    return item


def good_cart(**changes):
    cart = {"id": 1, "customer_id": 1, "items": [good_item()]}
    cart.update(changes)
    return cart


def reasons(rejected):
    return [item["reason"] for item in rejected]


def reference_tables():
    products, _ = transform.transform_products([good_product(id=1), good_product(id=2)])
    customers, _ = transform.transform_customers([good_customer(id=1)])
    return customers, products


def test_valid_product_is_cleaned():
    products, rejected = transform.transform_products(
        [good_product(name="  Puma Hoodie ", category=" Clothing ")])
    assert rejected == []
    assert len(products) == 1
    assert products.iloc[0]["name"] == "Puma Hoodie"
    assert products.iloc[0]["category"] == "clothing"


def test_product_calculations():
    products, _ = transform.transform_products([good_product()])
    row = products.iloc[0]
    assert row["discounted_price"] == pytest.approx(90.0)
    assert row["stock_value"] == pytest.approx(500.0)
    assert row["availability"] == "In Stock"


def test_zero_stock_is_out_of_stock():
    products, _ = transform.transform_products([good_product(stock=0)])
    row = products.iloc[0]
    assert row["availability"] == "Out of Stock"
    assert row["stock_value"] == 0


def test_duplicate_product_id_is_rejected():
    products, rejected = transform.transform_products([good_product(), good_product()])
    assert len(products) == 1
    assert reasons(rejected) == ["duplicate id"]


def test_missing_name_is_rejected():
    record = good_product()
    del record["name"]
    products, rejected = transform.transform_products([record])
    assert len(products) == 0
    assert reasons(rejected) == ["missing field: name"]


def test_missing_optional_fields_use_defaults():
    record = good_product(brand=None, discount_percentage=None, rating=None)
    products, rejected = transform.transform_products([record])
    row = products.iloc[0]
    assert rejected == []
    assert row["brand"] == "Unknown"
    assert row["discount_percentage"] == 0
    assert pd.isna(row["rating"])
    assert row["discounted_price"] == pytest.approx(100.0)


def test_invalid_price_type_is_rejected():
    products, rejected = transform.transform_products([good_product(price="free")])
    assert len(products) == 0
    assert reasons(rejected) == ["invalid type: price"]


def test_negative_price_is_rejected():
    products, rejected = transform.transform_products([good_product(price=-50.0)])
    assert len(products) == 0
    assert reasons(rejected) == ["negative price"]


def test_negative_stock_is_rejected():
    products, rejected = transform.transform_products([good_product(stock=-1)])
    assert reasons(rejected) == ["negative stock"]


def test_invalid_discount_is_rejected():
    products, rejected = transform.transform_products([good_product(discount_percentage=150)])
    assert reasons(rejected) == ["invalid discount_percentage"]


def test_all_rejected_gives_empty_table_with_columns():
    products, rejected = transform.transform_products([good_product(price=-1)])
    assert len(products) == 0
    assert "discounted_price" in products.columns
    assert len(rejected) == 1


def test_customer_names_are_standardised():
    customers, rejected = transform.transform_customers(
        [good_customer(first_name="  sUNIL ", last_name="BHATT", email=" Sunil@Example.com ")])
    row = customers.iloc[0]
    assert rejected == []
    assert row["first_name"] == "Sunil"
    assert row["last_name"] == "Bhatt"
    assert row["full_name"] == "Sunil Bhatt"
    assert row["email"] == "sunil@example.com"


def test_invalid_email_is_rejected():
    customers, rejected = transform.transform_customers(
        [good_customer(email="neha.verma@@example")])
    assert len(customers) == 0
    assert reasons(rejected) == ["invalid email"]


def test_missing_first_name_is_rejected():
    customers, rejected = transform.transform_customers([good_customer(first_name=None)])
    assert reasons(rejected) == ["missing field: first_name"]


def test_duplicate_customer_id_is_rejected():
    customers, rejected = transform.transform_customers(
        [good_customer(), good_customer(email="other@example.com")])
    assert len(customers) == 1
    assert reasons(rejected) == ["duplicate id"]


def test_duplicate_customer_email_is_rejected():
    customers, rejected = transform.transform_customers(
        [good_customer(id=1), good_customer(id=2)])
    assert len(customers) == 1
    assert reasons(rejected) == ["duplicate email"]


def test_cart_items_are_flattened_with_totals():
    customers, products = reference_tables()
    cart = good_cart(items=[
        good_item(product_id=1, quantity=2, price=100.0, discount_percentage=10),
        good_item(product_id=2, quantity=1, price=50.0, discount_percentage=0)])
    carts, items, rejected = transform.transform_carts([cart], customers, products)
    assert rejected == []
    assert len(carts) == 1
    assert len(items) == 2
    assert carts.iloc[0]["total_quantity"] == 3
    assert carts.iloc[0]["cart_total"] == pytest.approx(230.0)
    assert items.iloc[0]["discounted_price"] == pytest.approx(90.0)
    assert items.iloc[0]["total"] == pytest.approx(180.0)


def test_cart_with_unknown_customer_is_rejected():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(customer_id=999)], customers, products)
    assert len(carts) == 0
    assert len(items) == 0
    assert reasons(rejected) == ["unknown customer"]


def test_cart_with_unknown_product_is_rejected():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(items=[good_item(product_id=9999)])], customers, products)
    assert reasons(rejected) == ["unknown product"]


def test_cart_with_negative_quantity_is_rejected():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(items=[good_item(quantity=-2)])], customers, products)
    assert reasons(rejected) == ["negative quantity"]


def test_duplicate_cart_id_is_rejected():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(), good_cart()], customers, products)
    assert len(carts) == 1
    assert reasons(rejected) == ["duplicate id"]


def test_cart_without_items_is_rejected():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(items=[])], customers, products)
    assert reasons(rejected) == ["cart has no items"]


def test_transform_all_returns_counts_and_saves_files(monkeypatch, tmp_path):
    monkeypatch.setattr(transform, "PROCESSED_DATA_DIR", tmp_path / "processed")
    monkeypatch.setattr(transform, "REJECTED_DATA_DIR", tmp_path / "rejected")
    extracted = {
        "products": [good_product(id=1), good_product(id=2, price=-1)],
        "customers": [good_customer(id=1)],
        "carts": [good_cart(id=1), good_cart(id=2, customer_id=999)],
    }
    tables, rejected, counts = transform.transform_all(extracted, 101, date(2026, 12, 11))
    assert counts["products"] == {"valid": 1, "rejected": 1}
    assert counts["customers"] == {"valid": 1, "rejected": 0}
    assert counts["carts"] == {"valid": 1, "rejected": 1}
    assert len(rejected) == 2

    names = sorted(path.name for path in (tmp_path / "processed").glob("*/*/*"))
    assert "products.csv" in names
    assert "products.parquet" in names
    assert "cart_items.csv" in names

    rejected_files = list((tmp_path / "rejected").glob("*/*/rejected_records.json"))
    assert len(rejected_files) == 1
    saved = json.loads(rejected_files[0].read_text(encoding="utf-8"))
    assert len(saved) == 2