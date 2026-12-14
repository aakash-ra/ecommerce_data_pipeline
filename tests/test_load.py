import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.services.query_service import fetch_one
from etl import load, transform


def product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel",  "email": "riya1@example.com", "phone": "9876543210",  "city": "Pune", "state": "Maharashtra", "country": "India"}
    record.update(changes)
    return record


def item(product_id, quantity=1, price=100.0):
    return {"product_id": product_id, "quantity": quantity, "price": price,  "discount_percentage": 10, "total": price * quantity}


def sample_raw():
    products = [product(id=1), product(id=2, name="Nova Cap", price=50.0)]
    customers = [customer(id=1), customer(id=2, email="meera2@example.com")]
    carts = [{"id": 1, "customer_id": 1, "items": [item(1, 2), item(2, 1, 50.0)]}, {"id": 2, "customer_id": 2, "items": [item(1, 1)]}]
    return products, customers, carts


def build_tables(raw_products, raw_customers, raw_carts):
    products, _ = transform.transform_products(raw_products)
    customers, _ = transform.transform_customers(raw_customers)
    carts, cart_items, _ = transform.transform_carts(raw_carts, customers, products)
    return {"products": products, "customers": customers,  "carts": carts, "cart_items": cart_items}


def count(table):
    return fetch_one("SELECT COUNT(*) AS count FROM " + table)["count"]


def test_first_load_inserts_everything():
    totals = load.load_all(build_tables(*sample_raw()))
    assert totals == {"inserted": 9, "updated": 0, "unchanged": 0, "deleted": 0}
    assert count("products") == 2
    assert count("customers") == 2
    assert count("carts") == 2
    assert count("cart_items") == 3


def test_repeated_load_creates_no_duplicates():
    load.load_all(build_tables(*sample_raw()))
    totals = load.load_all(build_tables(*sample_raw()))
    assert totals == {"inserted": 0, "updated": 0, "unchanged": 9, "deleted": 0}
    assert count("products") == 2
    assert count("cart_items") == 3


def test_changed_price_is_updated():
    products, customers, carts = sample_raw()
    load.load_all(build_tables(products, customers, carts))
    products[0]["price"] = 120.0
    totals = load.load_all(build_tables(products, customers, carts))
    assert totals == {"inserted": 0, "updated": 1, "unchanged": 8, "deleted": 0}
    row = fetch_one("SELECT price, discounted_price FROM products WHERE product_id = 1")
    assert float(row["price"]) == 120.0
    assert float(row["discounted_price"]) == pytest.approx(108.0)


def test_new_product_is_inserted_on_incremental_load():
    products, customers, carts = sample_raw()
    load.load_all(build_tables(products, customers, carts))
    products.append(product(id=3, name="Orbit Bag"))
    totals = load.load_all(build_tables(products, customers, carts))
    assert totals == {"inserted": 1, "updated": 0, "unchanged": 9, "deleted": 0}
    assert count("products") == 3


def test_full_load_replaces_the_data():
    products, customers, carts = sample_raw()
    load.load_all(build_tables(products, customers, carts))
    smaller = build_tables([products[0]], customers, [carts[1]])
    totals = load.load_all(smaller, "FULL")
    assert totals == {"inserted": 5, "updated": 0, "unchanged": 0, "deleted": 0}
    assert count("products") == 1
    assert count("carts") == 1
    assert count("cart_items") == 1


def test_cart_for_unknown_customer_is_blocked_by_foreign_key():
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO carts (cart_id, customer_id, total_quantity, cart_total, " "record_hash) VALUES (1, 999, 1, 10, 'x')"))


def test_customer_email_must_be_unique():
    sql = text("INSERT INTO customers (customer_id, first_name, last_name, full_name, " "email, record_hash) VALUES (:id, 'A', 'B', 'A B', :email, 'x')")
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(sql, {"id": 1, "email": "same@example.com"})
            connection.execute(sql, {"id": 2, "email": "same@example.com"})


def test_failure_rolls_back_the_whole_load():
    tables = build_tables([product(id=1)], [customer(id=1)], [{"id": 1, "customer_id": 1, "items": [item(1)]}])
    tables["cart_items"]["product_id"] = 999
    with pytest.raises(IntegrityError):
        load.load_all(tables)
    assert count("products") == 0
    assert count("customers") == 0
    assert count("carts") == 0


def test_hash_changes_only_when_values_change():
    row = {"a": 1, "b": "x"}
    same = {"a": 1, "b": "x"}
    different = {"a": 2, "b": "x"}
    assert load.make_hash(row, ["a", "b"]) == load.make_hash(same, ["a", "b"])
    assert load.make_hash(row, ["a", "b"]) != load.make_hash(different, ["a", "b"])