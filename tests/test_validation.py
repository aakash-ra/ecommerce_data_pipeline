from etl import transform

def good_product(**changes):
    record = {"id": 1, "name": "Puma Hoodie", "category": "Clothing", "brand": "Puma","price": 100.0, "discount_percentage": 10, "rating": 4.5, "stock": 5}
    record.update(changes)
    return record


def good_customer(**changes):
    record = {"id": 1, "first_name": "Riya", "last_name": "Patel", "email": "riya.patel1@example.com", "phone": "9876543210", "city": "Pune", "state": "Maharashtra", "country": "India"}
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
    products, _ = transform.transform_products([good_product(id=1)])
    customers, _ = transform.transform_customers([good_customer(id=1)])
    return customers, products


def test_records_with_wrong_structure_are_rejected_not_crashed():
    bad_records = ["oops", None, 42, [1, 2]]
    products, rejected = transform.transform_products([good_product()] + bad_records)
    assert len(products) == 1
    assert reasons(rejected) == ["invalid record structure"] * 4
    assert all(item["record_id"] is None for item in rejected)

    customers, rejected = transform.transform_customers([good_customer()] + bad_records)
    assert len(customers) == 1
    assert reasons(rejected) == ["invalid record structure"] * 4

    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart()] + bad_records, customers, products)
    assert len(carts) == 1
    assert reasons(rejected) == ["invalid record structure"] * 4


def test_cart_item_that_is_not_a_dict_rejects_only_that_cart():
    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(id=1), good_cart(id=2, items=["oops"])], customers, products)
    assert len(carts) == 1
    assert reasons(rejected) == ["invalid item"]


def test_zero_negative_and_too_large_ids_are_rejected():
    for bad_id in [0, -5, 2147483648]:
        products, rejected = transform.transform_products([good_product(id=bad_id)])
        assert len(products) == 0
        assert reasons(rejected) == ["invalid id"]
        customers, rejected = transform.transform_customers([good_customer(id=bad_id)])
        assert len(customers) == 0
        assert reasons(rejected) == ["invalid id"]

    customers, products = reference_tables()
    for bad_id in [0, -5, 2147483648]:
        carts, items, rejected = transform.transform_carts(
            [good_cart(id=bad_id)], customers, products)
        assert reasons(rejected) == ["invalid id"]
        carts, items, rejected = transform.transform_carts(
            [good_cart(customer_id=bad_id)], customers, products)
        assert reasons(rejected) == ["invalid customer_id"]
        carts, items, rejected = transform.transform_carts(
            [good_cart(items=[good_item(product_id=bad_id)])], customers, products)
        assert reasons(rejected) == ["item invalid id: product_id"]


def test_booleans_are_not_accepted_as_integers():
    products, rejected = transform.transform_products([good_product(id=True)])
    assert reasons(rejected) == ["invalid type: id"]
    products, rejected = transform.transform_products([good_product(stock=True)])
    assert reasons(rejected) == ["invalid type: stock"]
    customers, rejected = transform.transform_customers([good_customer(id=True)])
    assert reasons(rejected) == ["invalid type: id"]

    customers, products = reference_tables()
    carts, items, rejected = transform.transform_carts(
        [good_cart(id=True)], customers, products)
    assert reasons(rejected) == ["invalid type: id"]
    carts, items, rejected = transform.transform_carts(
        [good_cart(customer_id=True)], customers, products)
    assert reasons(rejected) == ["invalid type: customer_id"]
    carts, items, rejected = transform.transform_carts(
        [good_cart(items=[good_item(quantity=True)])], customers, products)
    assert reasons(rejected) == ["item invalid type: product_id or quantity"]
    carts, items, rejected = transform.transform_carts(
        [good_cart(items=[good_item(product_id=True)])], customers, products)
    assert reasons(rejected) == ["item invalid type: product_id or quantity"]


def test_text_and_decimal_values_are_not_accepted_as_ids():
    for bad_id in ["7", 1.5]:
        products, rejected = transform.transform_products([good_product(id=bad_id)])
        assert reasons(rejected) == ["invalid type: id"]


def test_optional_fields_with_wrong_type_are_rejected():
    products, rejected = transform.transform_products([good_product(brand=123)])
    assert reasons(rejected) == ["invalid type: brand"]
    for field in ["phone", "city", "state", "country"]:
        customers, rejected = transform.transform_customers([good_customer(**{field: 123})])
        assert reasons(rejected) == ["invalid type: " + field]


def test_missing_optional_fields_are_still_accepted():
    products, rejected = transform.transform_products([good_product(brand=None)])
    assert rejected == []
    assert products.iloc[0]["brand"] == "Unknown"
    customers, rejected = transform.transform_customers(
        [good_customer(phone=None, city=None, state=None, country=None)])
    assert rejected == []