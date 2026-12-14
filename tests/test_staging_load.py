from sqlalchemy import event
from app.database import engine
from app.services.query_service import fetch_one
from etl import load, transform


def product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma", "price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def customer():
    return {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}


def cart():
    return {"id": 1, "customer_id": 1, "items": [{"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}]}


def build_tables(raw_products):
    products, _ = transform.transform_products(raw_products)
    customers, _ = transform.transform_customers([customer()])
    carts, cart_items, _ = transform.transform_carts([cart()], customers, products)
    return {"products": products, "customers": customers, "carts": carts, "cart_items": cart_items}


def count(table):
    return fetch_one("SELECT COUNT(*) AS count FROM " + table)["count"]


def test_unchanged_rows_are_not_updated():
    load.load_all(build_tables([product()]))
    before = fetch_one("SELECT updated_at FROM products WHERE product_id = 1")["updated_at"]
    totals = load.load_all(build_tables([product()]))
    after = fetch_one("SELECT updated_at FROM products WHERE product_id = 1")["updated_at"]
    assert totals == {"inserted": 0, "updated": 0, "unchanged": 4, "deleted": 0}
    assert before == after


def test_only_the_changed_row_is_updated():
    load.load_all(build_tables([product()]))
    totals = load.load_all(build_tables([product(stock=6)]))
    assert totals == {"inserted": 0, "updated": 1, "unchanged": 3, "deleted": 0}
    assert fetch_one("SELECT stock FROM products WHERE product_id = 1")["stock"] == 6


def test_rows_are_loaded_in_batches(monkeypatch):
    chunk_sizes = []
    real_rows = load.dataframe_to_rows

    def spy(table):
        chunk_sizes.append(len(table))
        return real_rows(table)

    monkeypatch.setattr(load, "BATCH_SIZE", 2)
    monkeypatch.setattr(load, "dataframe_to_rows", spy)
    products = [product(id=number, name="Item " + str(number)) for number in range(1, 6)]
    load.load_all(build_tables(products))
    assert chunk_sizes[:3] == [2, 2, 1]
    assert count("products") == 5


def test_existing_rows_and_hashes_are_not_read_into_memory():
    load.load_all(build_tables([product()]))
    statements = []

    def record(connection, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        load.load_all(build_tables([product()]))
    finally:
        event.remove(engine, "before_cursor_execute", record)
    reads = [text for text in statements if text.lstrip().upper().startswith("SELECT") and "record_hash" in text]
    assert statements
    assert reads == []