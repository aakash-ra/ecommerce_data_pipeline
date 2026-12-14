from fastapi import APIRouter, HTTPException, Query
from app.config import LOW_STOCK_THRESHOLD
from app.schemas.common import ErrorResponse
from app.schemas.products import LowStockProducts, Product, ProductPage, ProductStatistics
from app.services.query_service import fetch_all, fetch_one

router = APIRouter(prefix="/products", tags=["products"])

PRODUCT_COLUMNS = ("product_id, name, category, brand, price, discount_percentage," "rating, stock, discounted_price, stock_value, availability")


@router.get("", response_model=ProductPage, summary="List products")
def list_products(category: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)) -> dict:
    """Returns one page of products. Use `category` to filter, `skip` and `limit` to page."""
    where = ""
    params = {}
    if category:
        where = " WHERE category = :category"
        params["category"] = category.strip().lower()
    total = fetch_one("SELECT COUNT(*) AS count FROM products" + where, params)["count"]
    params["skip"] = skip
    params["limit"] = limit
    items = fetch_all("SELECT " + PRODUCT_COLUMNS + " FROM products" + where + " ORDER BY product_id LIMIT :limit OFFSET :skip", params)
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/statistics", response_model=ProductStatistics, summary="Product statistics")
def product_statistics() -> dict:
    """Returns overall price and stock figures and a count and average price for each category."""
    summary = fetch_one(
        "SELECT COUNT(*) AS total_products, ROUND(AVG(price), 2) AS average_price, "
        "MIN(price) AS min_price, MAX(price) AS max_price, SUM(stock) AS total_stock, "
        "COALESCE(SUM(stock_value), 0) AS inventory_value FROM products")
    by_category = fetch_all(
        "SELECT category, COUNT(*) AS product_count, ROUND(AVG(price), 2) AS average_price " "FROM products GROUP BY category ORDER BY category")
    return {"summary": summary, "by_category": by_category}


@router.get("/low-stock", response_model=LowStockProducts, summary="Low stock products")
def low_stock_products() -> dict:
    """Returns the products whose stock is below the LOW_STOCK_THRESHOLD setting."""
    items = fetch_all("SELECT " + PRODUCT_COLUMNS + " FROM products WHERE stock < :threshold " "ORDER BY stock, product_id", {"threshold": LOW_STOCK_THRESHOLD})
    return {"threshold": LOW_STOCK_THRESHOLD, "count": len(items), "items": items}


@router.get("/{product_id}", response_model=Product, summary="Get one product",
            responses={404: {"model": ErrorResponse, "description": "Product not found"}})
def get_product(product_id: int) -> dict:
    """Returns one product by its id."""
    product = fetch_one("SELECT " + PRODUCT_COLUMNS + " FROM products " "WHERE product_id = :product_id", {"product_id": product_id})
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product