from sqlalchemy import text
from app.database import engine


def fetch_all(sql: str, params: dict | None = None) -> list:
    with engine.connect() as connection:
        rows = connection.execute(text(sql), params or {}).mappings().all()
    return [dict(row) for row in rows]


def fetch_one(sql: str, params: dict | None = None) -> dict | None:
    rows = fetch_all(sql, params)
    return rows[0] if rows else None


def get_cart_items(cart_id: int) -> list:
    return fetch_all(
        "SELECT product_id, quantity, price, discounted_price, total "
        "FROM cart_items WHERE cart_id = :cart_id ORDER BY product_id",
        {"cart_id": cart_id})