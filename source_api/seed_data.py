import json
import random
from pathlib import Path

random.seed(1)
DATA_DIR = Path(__file__).parent / "data"

CATEGORIES = {
    "home_kitchen": [
        "Pressure Cooker", "Non-Stick Pan", "Water Bottle", "Dinner Set", "Storage Container"
    ],
    "clothing": [
        "Cotton Shirt", "Slim Fit Jeans", "Hoodie", "Track Pants", "Casual Sneakers"
    ],
    "gym_fit": [
        "Yoga Mat", "Dumbbells", "Treadmills", "Gym Gloves", "Cycle"
    ],
    "office_setup": ["Chair", "Desk", "Bookshelf", "Lamp", "Bag"],
    "electronics": [
        "Bluetooth Earbuds", "Wireless Mouse", "USB Cable", "Laptop Stand", "Smartwatch"
    ],
}

BRANDS = [
    "Levi's", "Allen Solly", "Peter England", "Roadster",
    "Decathlon", "Nivia", "Puma", "Logitech", "Samsung"
]


def make_products() -> list:
    products = []
    for product_id in range(1, 101):
        category = random.choice(list(CATEGORIES))
        item = random.choice(CATEGORIES[category])
        brand = random.choice(BRANDS)
        product = {
            "id": product_id,
            "name": brand + " " + item,
            "category": category,
            "brand": brand,
            "price": round(random.uniform(5, 500), 2),
            "discount_percentage": round(random.uniform(0, 30), 2),
            "rating": round(random.uniform(1, 5), 1),
            "stock": random.randint(0, 150),
        }
        products.append(product)
    return products


def add_dirty_products(products: list) -> list:
    products.append(dict(products[4]))
    products.append({"id": 101, "name": "Broken Desk Lamp", "category": "office_setup",
                     "brand": "Logitech", "price": -50.0, "discount_percentage": 10,
                     "rating": 4.0, "stock": 20})
    products.append({"id": 102, "category": "clothing", "brand": "Puma",
                     "price": 99.0, "discount_percentage": 5,
                     "rating": 3.5, "stock": 8})
    products.append({"id": 103, "name": "Mystery Cable", "category": "electronics",
                     "brand": "Samsung", "price": "free", "discount_percentage": 0,
                     "rating": 3.0, "stock": 30})
    return products


FIRST_NAMES = ["Aarav", "Riya", "Kabir", "Meera", "Rohan",
               "Isha", "Vikram", "Anaya", "Arjun", "Diya"]
LAST_NAMES = ["Sharma", "Patel", "Mehta", "Singh", "Iyer",
              "Gupta", "Shah", "Reddy", "Nair", "Joshi"]
LOCATIONS = [
    ("Ahmedabad", "Gujarat"),
    ("Mumbai", "Maharashtra"),
    ("Pune", "Maharashtra"),
    ("Bengaluru", "Karnataka"),
    ("Chennai", "Tamil Nadu"),
    ("Delhi", "Delhi"),
]


def make_customers() -> list:
    customers = []
    for customer_id in range(1, 51):
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        city, state = random.choice(LOCATIONS)
        customer = {
            "id": customer_id,
            "first_name": first,
            "last_name": last,
            "email": first.lower() + "." + last.lower() + str(customer_id) + "@example.com",
            "phone": "9" + str(random.randint(100000000, 999999999)),
            "city": city,
            "state": state,
            "country": "India",
        }
        customers.append(customer)
    return customers


def add_dirty_customers(customers: list) -> list:
    customers.append(dict(customers[9]))
    customers.append({"id": 51, "first_name": "Neha", "last_name": "Verma",
                      "email": "neha.verma@@example", "phone": "9876543210",
                      "city": "Pune", "state": "Maharashtra", "country": "India"})
    customers.append({"id": 52, "last_name": "Kumar",
                      "email": "kumar52@example.com", "phone": "9123456780",
                      "city": "Delhi", "state": "Delhi", "country": "India"})
    customers.append({"id": 53, "first_name": "  sUNIL ", "last_name": "BHATT",
                      "email": "sunil.bhatt@example.com", "phone": "9988776655",
                      "city": "Ahmedabad", "state": "Gujarat", "country": "India"})
    return customers


def make_carts(products: list) -> list:
    carts = []
    for cart_id in range(1, 51):
        items = []
        for product in random.sample(products, random.randint(1, 4)):
            quantity = random.randint(1, 5)
            items.append({
                "product_id": product["id"],
                "quantity": quantity,
                "price": product["price"],
                "discount_percentage": product["discount_percentage"],
                "total": round(product["price"] * quantity, 2),
            })
        carts.append({"id": cart_id, "customer_id": random.randint(1, 50), "items": items})
    return carts


def add_dirty_carts(carts: list) -> list:
    carts.append(dict(carts[2]))
    carts.append({"id": 51, "customer_id": 999, "items": [
        {"product_id": 1, "quantity": 2, "price": 100.0,
         "discount_percentage": 5.0, "total": 200.0}]})
    carts.append({"id": 52, "customer_id": 5, "items": [
        {"product_id": 9999, "quantity": 1, "price": 50.0,
         "discount_percentage": 0, "total": 50.0}]})
    carts.append({"id": 53, "customer_id": 7, "items": [
        {"product_id": 3, "quantity": -2, "price": 80.0,
         "discount_percentage": 10, "total": -160.0}]})
    return carts


def save_json(file_name: str, records: list) -> None:
    with open(DATA_DIR / file_name, "w", encoding="utf-8") as file:
        json.dump(records, file, indent=2)


if __name__ == "__main__":
    products = make_products()
    customers = make_customers()
    carts = make_carts(products)
    products = add_dirty_products(products)
    customers = add_dirty_customers(customers)
    carts = add_dirty_carts(carts)
    save_json("products.json", products)
    save_json("customers.json", customers)
    save_json("carts.json", carts)
    print("products:", len(products))
    print("customers:", len(customers))
    print("carts:", len(carts))