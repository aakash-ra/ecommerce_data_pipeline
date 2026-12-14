from fastapi import APIRouter
from app.schemas.analytics import (AnalyticsSummary, CustomerCartAmounts,TopProductByPrice, TopProductByQuantity)
from app.services.query_service import fetch_all, fetch_one
router = APIRouter(prefix="/analytics", tags=["analytics"])
NOTE = "Cart amounts are not confirmed sales or revenue"


@router.get("/summary", response_model=AnalyticsSummary, summary="Totals of the loaded data")
def summary() -> dict:
    """Returns how many products, customers and carts are loaded and the total stock value."""
    return fetch_one(
        "SELECT (SELECT COUNT(*) FROM products) AS total_products, "
        "(SELECT COUNT(*) FROM customers) AS total_customers, "
        "(SELECT COUNT(*) FROM carts) AS total_carts, "
        "(SELECT COALESCE(SUM(stock_value), 0) FROM products) AS total_inventory_stock_value")


@router.get("/top-products-by-price", response_model=list[TopProductByPrice],summary="Top 10 products by price")
def top_products_by_price() -> list:
    """Returns the 10 most expensive products."""
    return fetch_all("SELECT product_id, name, category, price FROM products " "ORDER BY price DESC, product_id LIMIT 10")


@router.get("/top-products-by-cart-quantity", response_model=list[TopProductByQuantity],
            summary="Top 10 products by quantity in carts")
def top_products_by_cart_quantity() -> list:
    """Returns the 10 products with the largest total quantity across all cart items."""
    return fetch_all(
        "SELECT p.product_id, p.name, SUM(ci.quantity) AS total_quantity "
        "FROM cart_items ci JOIN products p ON p.product_id = ci.product_id "
        "GROUP BY p.product_id, p.name ORDER BY total_quantity DESC, p.product_id LIMIT 10")


@router.get("/customer-cart-amounts", response_model=CustomerCartAmounts,
            summary="Cart amount of each customer")
def customer_cart_amounts() -> dict:
    """Returns the number of carts and the total cart amount of each customer. Cart amounts are not confirmed sales."""
    items = fetch_all(
        "SELECT c.customer_id, c.full_name, COUNT(ca.cart_id) AS cart_count, "
        "COALESCE(SUM(ca.cart_total), 0) AS total_cart_amount "
        "FROM customers c LEFT JOIN carts ca ON ca.customer_id = c.customer_id "
        "GROUP BY c.customer_id, c.full_name ORDER BY total_cart_amount DESC, c.customer_id")
    return {"note": NOTE, "items": items}