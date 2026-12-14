import hashlib
from decimal import Decimal
from app.services.query_service import fetch_one
from etl import load, transform

PRODUCT = {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma",
           "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
CUSTOMER = {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com",
            "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}
CART = {"id": 1, "customer_id": 1,
        "items": [{"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}]}


def product_row():
    products, _ = transform.transform_products([dict(PRODUCT)])
    return load.dataframe_to_rows(products)[0]


def test_hash_is_sha256_of_canonical_json():
    expected = hashlib.sha256(b'{"a":1,"b":"x"}').hexdigest()
    assert load.make_hash({"a": 1, "b": "x"}, ["a", "b"]) == expected


def test_hash_does_not_depend_on_column_order():
    row = {"a": 1, "b": "x"}
    assert load.make_hash(row, ["a", "b"]) == load.make_hash(row, ["b", "a"])


def test_decimal_is_written_as_plain_text():
    expected = hashlib.sha256(b'{"price":"100.00"}').hexdigest()
    assert load.make_hash({"price": Decimal("100.00")}, ["price"]) == expected
    assert load.make_hash({"price": Decimal("1E+2")}, ["price"]) == load.make_hash({"price": Decimal("100")}, ["price"])


def test_empty_value_and_the_text_none_get_different_hashes():
    assert load.make_hash({"a": None}, ["a"]) != load.make_hash({"a": "None"}, ["a"])


def test_same_record_gives_the_same_hash_after_two_transforms():
    columns = load.TABLES[0][2]
    first = load.make_hash(product_row(), columns)
    second = load.make_hash(product_row(), columns)
    assert first == second
    assert len(first) == 64


def test_changed_record_gives_a_different_hash():
    columns = load.TABLES[0][2]
    changed = product_row()
    changed["stock"] = 6
    assert load.make_hash(product_row(), columns) != load.make_hash(changed, columns)


def test_stored_hash_matches_the_canonical_hash():
    products, _ = transform.transform_products([dict(PRODUCT)])
    customers, _ = transform.transform_customers([dict(CUSTOMER)])
    carts, cart_items, _ = transform.transform_carts([dict(CART)], customers, products)
    load.load_all({"products": products, "customers": customers,"carts": carts, "cart_items": cart_items})
    stored = fetch_one("SELECT record_hash FROM products WHERE product_id = 1")
    assert stored["record_hash"] == load.make_hash(product_row(), load.TABLES[0][2])