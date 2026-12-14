import json
from decimal import Decimal
from etl import transform


def good_product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "Clothing", "brand": "Puma","price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def good_customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel","email": "riya.patel1@example.com", "phone": "9876543210","city": "Pune", "state": "Maharashtra", "country": "India"}
    record.update(changes)
    return record


def good_item(**changes):
    item = {"product_id": 1, "quantity": 2, "price": 100.0, "discount_percentage": 10}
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


def cart_reasons(cart):
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts([cart], customers, products)
    return reasons(rejected)


def test_nan_and_infinity_are_rejected_in_products():
    for bad in [float("nan"), float("inf"), float("-inf")]:
        products, rejected = transform.transform_products([good_product(price=bad)])
        assert len(products) == 0
        assert reasons(rejected) == ["invalid number: price"]
        products, rejected = transform.transform_products([good_product(discount_percentage=bad)])
        assert reasons(rejected) == ["invalid discount_percentage"]
        products, rejected = transform.transform_products([good_product(rating=bad)])
        assert reasons(rejected) == ["invalid rating"]


def test_nan_and_infinity_are_rejected_in_cart_items():
    for bad in [float("nan"), float("inf"), float("-inf")]:
        assert cart_reasons(good_cart(items=[good_item(price=bad)])) == ["invalid number: price"]
        assert cart_reasons(good_cart(
            items=[good_item(discount_percentage=bad)])) == ["invalid discount_percentage"]


def test_rejected_record_with_nan_can_be_stored_as_json():
    good = good_product(id=1)
    bad = good_product(id=2, price=float("nan"), rating=float("inf"))
    products, rejected = transform.transform_products([good, bad])
    assert len(products) == 1
    assert len(rejected) == 1
    saved = json.dumps(rejected[0]["record"], allow_nan=False)
    assert json.loads(saved)["price"] == "nan"
    assert json.loads(saved)["rating"] == "inf"


def test_values_too_big_for_the_database_are_rejected():
    products, rejected = transform.transform_products([good_product(price=10 ** 10)])
    assert reasons(rejected) == ["price too large"]
    products, rejected = transform.transform_products([good_product(price=10 ** 400)])
    assert reasons(rejected) == ["price too large"]
    products, rejected = transform.transform_products([good_product(stock=2147483648)])
    assert reasons(rejected) == ["stock too large"]
    products, rejected = transform.transform_products(
        [good_product(price=9999999999, stock=2147483647)])
    assert reasons(rejected) == ["stock value too large"]


def test_cart_values_too_big_for_the_database_are_rejected():
    assert cart_reasons(good_cart(items=[good_item(price=10 ** 10)])) == ["price too large"]
    assert cart_reasons(good_cart(
        items=[good_item(quantity=2147483648)])) == ["quantity too large"]
    assert cart_reasons(good_cart(
        items=[good_item(price=9999999999, quantity=1000)])) == ["item total too large"]
    two_big_items = [good_item(product_id=1, price=9999999999, quantity=60),
                     good_item(product_id=2, price=9999999999, quantity=60)]
    assert cart_reasons(good_cart(items=two_big_items)) == ["cart total too large"]
    too_many_units = [good_item(product_id=1, price=0, quantity=2147483647),
                      good_item(product_id=2, price=0, quantity=1)]
    assert cart_reasons(good_cart(items=too_many_units)) == ["total quantity too large"]


def test_zero_and_negative_quantity_are_rejected():
    assert cart_reasons(good_cart(items=[good_item(quantity=0)])) == ["zero quantity"]
    assert cart_reasons(good_cart(items=[good_item(quantity=-1)])) == ["negative quantity"]
    assert cart_reasons(good_cart(items=[good_item(quantity=1)])) == []


def test_text_too_long_for_the_database_is_rejected():
    products, rejected = transform.transform_products([good_product(name="a" * 201)])
    assert reasons(rejected) == ["name too long"]
    products, rejected = transform.transform_products([good_product(category="a" * 101)])
    assert reasons(rejected) == ["category too long"]
    products, rejected = transform.transform_products([good_product(brand="a" * 101)])
    assert reasons(rejected) == ["brand too long"]
    customers, rejected = transform.transform_customers([good_customer(phone="1" * 31)])
    assert reasons(rejected) == ["phone too long"]
    long_email = "a" * 250 + "@x.com"
    customers, rejected = transform.transform_customers([good_customer(email=long_email)])
    assert reasons(rejected) == ["email too long"]
    customers, rejected = transform.transform_customers(
        [good_customer(first_name="a" * 100, last_name="b" * 100)])
    assert reasons(rejected) == ["full_name too long"]


def test_text_at_the_limit_is_accepted():
    products, rejected = transform.transform_products([good_product(name="a" * 200)])
    assert rejected == []
    customers, rejected = transform.transform_customers(
        [good_customer(first_name="a" * 99, last_name="b" * 100)])
    assert rejected == []


def test_extra_decimals_are_rounded_half_up():
    products, rejected = transform.transform_products(
        [good_product(price=19.999999, discount_percentage=12.345, rating=4.25)])
    assert rejected == []
    row = products.iloc[0]
    assert row["price"] == Decimal("20.00")
    assert row["discount_percentage"] == Decimal("12.35")
    assert row["rating"] == Decimal("4.3")
    products, rejected = transform.transform_products([good_product(price=19.994)])
    assert products.iloc[0]["price"] == Decimal("19.99")