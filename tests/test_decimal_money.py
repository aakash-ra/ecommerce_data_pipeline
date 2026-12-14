from decimal import Decimal
from app.services.query_service import fetch_one
from etl import load, transform


def product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "clothing", "brand": "Puma","price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya1@example.com","phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}
    record.update(changes)
    return record


def item(product_id, quantity=1, price=100.0, discount=10):
    return {"product_id": product_id, "quantity": quantity, "price": price,
            "discount_percentage": discount}


def build_tables(raw_products, raw_carts):
    products, _ = transform.transform_products(raw_products)
    customers, _ = transform.transform_customers([customer()])
    carts, cart_items, _ = transform.transform_carts(raw_carts, customers, products)
    return {"products": products, "customers": customers,
            "carts": carts, "cart_items": cart_items}


def test_money_values_are_decimal():
    products, _ = transform.transform_products(
        [product(price=19.99, discount_percentage=15, stock=3)])
    row = products.iloc[0]
    assert isinstance(row["price"], Decimal)
    assert isinstance(row["discounted_price"], Decimal)
    assert isinstance(row["stock_value"], Decimal)
    assert row["price"] == Decimal("19.99")
    assert row["discounted_price"] == Decimal("16.99")
    assert row["stock_value"] == Decimal("59.97")


def test_discounted_price_rounds_half_up():
    products, _ = transform.transform_products(
        [product(price=1.15, discount_percentage=10)])
    assert products.iloc[0]["discounted_price"] == Decimal("1.04")


def test_cart_totals_are_exact():
    raw_products = [product(id=1), product(id=2)]
    raw_carts = [{"id": 1, "customer_id": 1, "items": [
        item(1, quantity=3, price=1.15, discount=10),
        item(2, quantity=1, price=19.99, discount=0)]}]
    tables = build_tables(raw_products, raw_carts)
    items = tables["cart_items"]
    assert items.iloc[0]["discounted_price"] == Decimal("1.04")
    assert items.iloc[0]["total"] == Decimal("3.12")
    assert tables["carts"].iloc[0]["cart_total"] == Decimal("23.11")


def test_float_input_is_converted_without_noise():
    assert transform.to_decimal(19.99) == Decimal("19.99")
    assert transform.round_decimal(transform.to_decimal(0.1 + 0.2)) == Decimal("0.30")


def test_decimal_values_match_postgres_numeric():
    raw_carts = [{"id": 1, "customer_id": 1, "items": [item(1, quantity=3, price=1.15)]}]
    load.load_all(build_tables([product(id=1, price=1.15, discount_percentage=10)], raw_carts))
    row = fetch_one(
        "SELECT price, discounted_price, stock_value, "
        "ROUND(price * (100 - discount_percentage) / 100, 2) AS sql_discounted_price, "
        "ROUND(price * stock, 2) AS sql_stock_value "
        "FROM products WHERE product_id = 1")
    assert row["price"] == Decimal("1.15")
    assert row["discounted_price"] == Decimal("1.04")
    assert row["discounted_price"] == row["sql_discounted_price"]
    assert row["stock_value"] == row["sql_stock_value"]
    cart = fetch_one(
        "SELECT cart_total, (SELECT SUM(total) FROM cart_items WHERE cart_id = 1) AS items_total "
        "FROM carts WHERE cart_id = 1")
    assert cart["cart_total"] == Decimal("3.12")
    assert cart["cart_total"] == cart["items_total"]