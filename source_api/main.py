import json
import os
import secrets
import time
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Security
from fastapi.security import APIKeyHeader

load_dotenv()

DESCRIPTION = ("Fake source system for the pipeline. " "The /admin endpoints change the source data and need the X-API-Key header: "
               "press Authorize and paste your key. Products, customers and carts are open for reading.")

app = FastAPI(title="Source API", description=DESCRIPTION)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
UNAUTHORIZED = {401: {"description": "Missing or wrong API key"}}

DATA_DIR = Path(__file__).parent / "data"
SLOW_SECONDS = 15
simulation = {"mode": "normal", "count": 0}


def require_api_key(api_key: str | None = Security(api_key_header)) -> None:
    expected = os.getenv("API_KEY")
    if not expected or api_key is None:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    if not secrets.compare_digest(api_key.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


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


@app.post("/admin/add-product", dependencies=[Depends(require_api_key)], responses=UNAUTHORIZED)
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


@app.put("/admin/products/{product_id}/price", dependencies=[Depends(require_api_key)], responses=UNAUTHORIZED)
def change_price(product_id: int, price: float) -> dict:
    products = load_data("products.json")
    for product in products:
        if product["id"] == product_id:
            product["price"] = price
            save_data("products.json", products)
            return product
    raise HTTPException(status_code=404, detail="Product not found")


@app.post("/admin/simulate", dependencies=[Depends(require_api_key)], responses=UNAUTHORIZED)
def set_simulation(mode: str = Query("normal", pattern="^(normal|error|slow|flaky)$"),count: int = 2) -> dict:
    simulation["mode"] = mode
    simulation["count"] = count
    return simulation