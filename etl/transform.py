import json
import math
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import pandas as pd
from app.config import PROCESSED_DATA_DIR, RAW_DATA_DIR, REJECTED_DATA_DIR
from app.utils.logger import get_logger

logger = get_logger("transform")

PRODUCT_COLUMNS = ["product_id", "name", "category", "brand", "price","discount_percentage", "rating", "stock"]
CUSTOMER_COLUMNS = ["customer_id", "first_name", "last_name", "full_name","email", "phone", "city", "state", "country"]
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_INT = 2147483647
MAX_PRICE = 9999999999
MAX_AMOUNT = 999999999999
PRODUCT_TEXT_LIMITS = {"name": 200, "category": 100, "brand": 100}
CUSTOMER_TEXT_LIMITS = {"first_name": 100, "last_name": 100, "email": 255, "phone": 30,"city": 100, "state": 100, "country": 100}

CART_COLUMNS = ["cart_id", "customer_id", "total_quantity", "cart_total"]
CART_ITEM_COLUMNS = ["cart_id", "customer_id", "product_id", "quantity","price", "discounted_price", "total"]

def clean_for_json(value: object) -> object:
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {key: clean_for_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_for_json(item) for item in value]
    return value


def make_rejected(entity: str, record: object, reason: str) -> dict:
    record_id = record.get("id") if isinstance(record, dict) else None
    return {"entity": entity, "record_id": record_id, "reason": reason,
            "record": clean_for_json(record)}


def is_missing(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_finite_number(value: object) -> bool:
    return isinstance(value, int) or math.isfinite(value)


def is_whole_number(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def too_long(record: dict, limits: dict) -> str | None:
    for field, limit in limits.items():
        value = record.get(field)
        if isinstance(value, str) and len(value.strip()) > limit:
            return field + " too long"
    return None


def check_id(value: object, label: str = "id") -> str | None:
    if not is_whole_number(value):
        return "invalid type: " + label
    if not 1 <= value <= MAX_INT:
        return "invalid " + label
    return None


TWO_PLACES = Decimal("0.01")
ONE_PLACE = Decimal("0.1")


def to_decimal(value: int | float | Decimal) -> Decimal:
    return Decimal(str(value))


def round_decimal(value: Decimal, places: Decimal = TWO_PLACES) -> Decimal:
    return value.quantize(places, rounding=ROUND_HALF_UP)


def calc_discounted_price(price: Decimal, discount: Decimal) -> Decimal:
    return round_decimal(price * (100 - discount) / 100)


def check_product(record: object) -> str | None:
    if not isinstance(record, dict):
        return "invalid record structure"
    for field in ["id", "name", "category", "price", "stock"]:
        if is_missing(record.get(field)):
            return "missing field: " + field
    reason = check_id(record["id"])
    if reason is not None:
        return reason
    if not isinstance(record["name"], str) or not isinstance(record["category"], str):
        return "invalid type: name or category"
    if not is_number(record["price"]):
        return "invalid type: price"
    if not is_whole_number(record["stock"]):
        return "invalid type: stock"
    brand = record.get("brand")
    if brand is not None and not isinstance(brand, str):
        return "invalid type: brand"
    reason = too_long(record, PRODUCT_TEXT_LIMITS)
    if reason is not None:
        return reason
    if not is_finite_number(record["price"]):
        return "invalid number: price"
    if record["price"] < 0:
        return "negative price"
    if record["stock"] < 0:
        return "negative stock"
    if record["price"] > MAX_PRICE:
        return "price too large"
    if record["stock"] > MAX_INT:
        return "stock too large"
    if round_decimal(to_decimal(record["price"])) * record["stock"] > MAX_AMOUNT:
        return "stock value too large"
    discount = record.get("discount_percentage")
    if discount is not None and (not is_number(discount) or not 0 <= discount <= 100):
        return "invalid discount_percentage"
    rating = record.get("rating")
    if rating is not None and (not is_number(rating) or not 0 <= rating <= 5):
        return "invalid rating"
    return None


def transform_products(raw_products: list) -> tuple[pd.DataFrame, list]:
    valid = []
    rejected = []
    seen_ids = set()
    for record in raw_products:
        reason = check_product(record)
        if reason is None and record["id"] in seen_ids:
            reason = "duplicate id"
        if reason is not None:
            rejected.append(make_rejected("products", record, reason))
            continue
        seen_ids.add(record["id"])
        price = round_decimal(to_decimal(record["price"]))
        discount = round_decimal(to_decimal(record.get("discount_percentage") or 0))
        rating = record.get("rating")
        if rating is not None:
            rating = round_decimal(to_decimal(rating), ONE_PLACE)
        valid.append({
            "product_id": record["id"],
            "name": record["name"].strip(),
            "category": record["category"].strip().lower(),
            "brand": record.get("brand") or "Unknown",
            "price": price,
            "discount_percentage": discount,
            "rating": rating,
            "stock": record["stock"],
            "discounted_price": calc_discounted_price(price, discount),
            "stock_value": round_decimal(price * record["stock"]),
        })

    products = pd.DataFrame(valid, columns=PRODUCT_COLUMNS + ["discounted_price", "stock_value"])
    products["availability"] = "Out of Stock"
    products.loc[products["stock"] > 0, "availability"] = "In Stock"
    return products, rejected


def load_raw(entity: str) -> list:
    path = RAW_DATA_DIR / date.today().isoformat() / (entity + ".json")
    with open(path, encoding="utf-8") as file:
        return json.load(file)["records"]


def clean_text(value: object) -> str | None:
    if is_missing(value):
        return None
    return str(value).strip()


def check_customer(record: object) -> str | None:
    if not isinstance(record, dict):
        return "invalid record structure"
    for field in ["id", "first_name", "last_name", "email"]:
        if is_missing(record.get(field)):
            return "missing field: " + field
    reason = check_id(record["id"])
    if reason is not None:
        return reason
    if not isinstance(record["first_name"], str) or not isinstance(record["last_name"], str):
        return "invalid type: name"
    if not isinstance(record["email"], str) or not EMAIL_PATTERN.match(record["email"].strip()):
        return "invalid email"
    for field in ["phone", "city", "state", "country"]:
        value = record.get(field)
        if value is not None and not isinstance(value, str):
            return "invalid type: " + field
    reason = too_long(record, CUSTOMER_TEXT_LIMITS)
    if reason is not None:
        return reason
    if len(record["first_name"].strip()) + len(record["last_name"].strip()) + 1 > 200:
        return "full_name too long"
    return None


def transform_customers(raw_customers: list) -> tuple[pd.DataFrame, list]:
    valid = []
    rejected = []
    seen_ids = set()
    seen_emails = set()
    for record in raw_customers:
        reason = check_customer(record)
        if reason is None and record["id"] in seen_ids:
            reason = "duplicate id"
        if reason is None and record["email"].strip().lower() in seen_emails:
            reason = "duplicate email"
        if reason is not None:
            rejected.append(make_rejected("customers", record, reason))
            continue
        email = record["email"].strip().lower()
        seen_ids.add(record["id"])
        seen_emails.add(email)
        first_name = record["first_name"].strip().title()
        last_name = record["last_name"].strip().title()
        valid.append({
            "customer_id": record["id"],
            "first_name": first_name,
            "last_name": last_name,
            "full_name": first_name + " " + last_name,
            "email": email,
            "phone": clean_text(record.get("phone")),
            "city": clean_text(record.get("city")),
            "state": clean_text(record.get("state")),
            "country": clean_text(record.get("country")),
        })

    customers = pd.DataFrame(valid, columns=CUSTOMER_COLUMNS)
    return customers, rejected


def check_item(item: object, valid_product_ids: set) -> str | None:
    if not isinstance(item, dict):
        return "invalid item"
    for field in ["product_id", "quantity", "price"]:
        if is_missing(item.get(field)):
            return "item missing field: " + field
    if not is_whole_number(item["product_id"]) or not is_whole_number(item["quantity"]):
        return "item invalid type: product_id or quantity"
    if not 1 <= item["product_id"] <= MAX_INT:
        return "item invalid id: product_id"
    if not is_number(item["price"]):
        return "item invalid type: price"
    if not is_finite_number(item["price"]):
        return "invalid number: price"
    if item["quantity"] < 0:
        return "negative quantity"
    if item["quantity"] == 0:
        return "zero quantity"
    if item["quantity"] > MAX_INT:
        return "quantity too large"
    if item["price"] < 0:
        return "negative price"
    if item["price"] > MAX_PRICE:
        return "price too large"
    discount = item.get("discount_percentage")
    if discount is not None and (not is_number(discount) or not 0 <= discount <= 100):
        return "invalid discount_percentage"
    if round_decimal(to_decimal(item["price"])) * item["quantity"] > MAX_AMOUNT:
        return "item total too large"
    if item["product_id"] not in valid_product_ids:
        return "unknown product"
    return None


def check_cart(record: object, valid_customer_ids: set, valid_product_ids: set) -> str | None:
    if not isinstance(record, dict):
        return "invalid record structure"
    for field in ["id", "customer_id", "items"]:
        if is_missing(record.get(field)):
            return "missing field: " + field
    reason = check_id(record["id"])
    if reason is not None:
        return reason
    reason = check_id(record["customer_id"], "customer_id")
    if reason is not None:
        return reason
    if not isinstance(record["items"], list) or len(record["items"]) == 0:
        return "cart has no items"
    if record["customer_id"] not in valid_customer_ids:
        return "unknown customer"
    seen_products = set()
    total_quantity = 0
    total_amount = Decimal("0")
    for item in record["items"]:
        reason = check_item(item, valid_product_ids)
        if reason is not None:
            return reason
        if item["product_id"] in seen_products:
            return "duplicate product in cart"
        seen_products.add(item["product_id"])
        total_quantity += item["quantity"]
        total_amount += round_decimal(to_decimal(item["price"])) * item["quantity"]
    if total_quantity > MAX_INT:
        return "total quantity too large"
    if total_amount > MAX_AMOUNT:
        return "cart total too large"
    return None


def transform_carts(raw_carts: list, customers: pd.DataFrame,
                    products: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list]:
    valid_customer_ids = set(customers["customer_id"])
    valid_product_ids = set(products["product_id"])
    carts = []
    items = []
    rejected = []
    seen_ids = set()
    for record in raw_carts:
        reason = check_cart(record, valid_customer_ids, valid_product_ids)
        if reason is None and record["id"] in seen_ids:
            reason = "duplicate id"
        if reason is not None:
            rejected.append(make_rejected("carts", record, reason))
            continue
        seen_ids.add(record["id"])
        cart_total = Decimal("0.00")
        total_quantity = 0
        for item in record["items"]:
            price = round_decimal(to_decimal(item["price"]))
            discount = round_decimal(to_decimal(item.get("discount_percentage") or 0))
            discounted_price = calc_discounted_price(price, discount)
            total = round_decimal(discounted_price * item["quantity"])
            items.append({
                "cart_id": record["id"],
                "customer_id": record["customer_id"],
                "product_id": item["product_id"],
                "quantity": item["quantity"],
                "price": price,
                "discounted_price": discounted_price,
                "total": total,
            })
            cart_total += total
            total_quantity += item["quantity"]
        carts.append({"cart_id": record["id"], "customer_id": record["customer_id"],
                      "total_quantity": total_quantity, "cart_total": round_decimal(cart_total)})
    carts_table = pd.DataFrame(carts, columns=CART_COLUMNS)
    items_table = pd.DataFrame(items, columns=CART_ITEM_COLUMNS)
    return carts_table, items_table, rejected


def save_outputs(tables: dict, rejected: list) -> None:
    today = date.today().isoformat()
    processed_folder = PROCESSED_DATA_DIR / today
    processed_folder.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(processed_folder / (name + ".csv"), index=False)
        table.to_parquet(processed_folder / (name + ".parquet"), index=False)

    rejected_folder = REJECTED_DATA_DIR / today
    rejected_folder.mkdir(parents=True, exist_ok=True)
    with open(rejected_folder / "rejected_records.json", "w", encoding="utf-8") as file:
        json.dump(rejected, file, indent=2)


def transform_all(extracted: dict) -> tuple[dict, list, dict]:
    products, rejected_products = transform_products(extracted["products"])
    customers, rejected_customers = transform_customers(extracted["customers"])
    carts, cart_items, rejected_carts = transform_carts(extracted["carts"], customers, products)

    tables = {"products": products, "customers": customers,
              "carts": carts, "cart_items": cart_items}
    rejected = rejected_products + rejected_customers + rejected_carts
    counts = {
        "products": {"valid": len(products), "rejected": len(rejected_products)},
        "customers": {"valid": len(customers), "rejected": len(rejected_customers)},
        "carts": {"valid": len(carts), "rejected": len(rejected_carts)},
    }
    save_outputs(tables, rejected)
    logger.info("Transform finished: %s", counts)
    return tables, rejected, counts



if __name__ == "__main__":
    extracted = {name: load_raw(name) for name in ["products", "customers", "carts"]}
    tables, rejected, counts = transform_all(extracted)
    print(counts)
    print(len(tables["cart_items"]), "cart item rows")
    for item in rejected:
        if item["entity"] == "carts":
            print(item["entity"], item["record_id"], item["reason"])
    print(tables["cart_items"].head(3).to_string())