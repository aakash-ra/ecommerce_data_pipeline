import json
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query

app = FastAPI(title="Source API")

DATA_DIR = Path(__file__).parent / "data"
SLOW_SECONDS = 15
simulation = {"mode": "normal", "count": 0}


def load_data(file_name: str) -> list:
    with open(DATA_DIR / file_name, encoding="utf-8") as file:
        return json.load(file)


def save_data(file_name: str, records: list) -> None:
    with open(DATA_DIR / file_name, "w", encoding="utf-8") as file:
        json.dump(records, file, indent=2)


def paginate(records: list, skip: int, limit: int, key: str) -> dict:
    return {
        "total": len(records),
        "skip": skip,
        "limit": limit,
        key: records[skip:skip + limit],
    }


def check_simulation() -> None:
    mode = simulation["mode"]
    if mode == "slow":
        time.sleep(SLOW_SECONDS)
    elif mode == "error":
        raise HTTPException(status_code=500, detail="Simulated server error")
    elif mode == "flaky" and simulation["count"] > 0:
        simulation["count"] -= 1
        raise HTTPException(status_code=500, detail="Simulated temporary error")


@app.get("/products")
def get_products(skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)) -> dict:
    check_simulation()
    return paginate(load_data("products.json"), skip, limit, "products")


@app.get("/customers")
def get_customers(skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)) -> dict:
    check_simulation()
    return paginate(load_data("customers.json"), skip, limit, "customers")


@app.get("/carts")
def get_carts(skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)) -> dict:
    check_simulation()
    return paginate(load_data("carts.json"), skip, limit, "carts")


@app.post("/admin/add-product")
def add_product(name: str, category: str, brand: str, price: float,
                stock: int = 50, discount_percentage: float = 0, rating: float = 4.0) -> dict:
    products = load_data("products.json")
    new_id = max(product["id"] for product in products) + 1
    product = {"id": new_id, "name": name, "category": category, "brand": brand,
               "price": price, "discount_percentage": discount_percentage,
               "rating": rating, "stock": stock}
    products.append(product)
    save_data("products.json", products)
    return product


@app.put("/admin/products/{product_id}/price")
def change_price(product_id: int, price: float) -> dict:
    products = load_data("products.json")
    for product in products:
        if product["id"] == product_id:
            product["price"] = price
            save_data("products.json", products)
            return product
    raise HTTPException(status_code=404, detail="Product not found")


@app.post("/admin/simulate")
def set_simulation(mode: str = Query("normal", pattern="^(normal|error|slow|flaky)$"),
                   count: int = 2) -> dict:
    simulation["mode"] = mode
    simulation["count"] = count
    return simulation