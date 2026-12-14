from fastapi import APIRouter, HTTPException, Query
from app.schemas.carts import CartPage, CartWithItems
from app.schemas.common import ErrorResponse
from app.services.query_service import fetch_all, fetch_one, get_cart_items

router = APIRouter(prefix="/carts", tags=["carts"])

@router.get("", response_model=CartPage, summary="List carts")
def list_carts(skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)) -> dict:
    """Returns one page of carts (without their items)."""
    total = fetch_one("SELECT COUNT(*) AS count FROM carts")["count"]
    items = fetch_all("SELECT cart_id, customer_id, total_quantity, cart_total FROM carts " "ORDER BY cart_id LIMIT :limit OFFSET :skip",{"skip": skip, "limit": limit})
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/{cart_id}", response_model=CartWithItems, summary="Get one cart with its items",responses={404: {"model": ErrorResponse, "description": "Cart not found"}})
def get_cart(cart_id: int) -> dict:
    """Returns one cart by id, with all its items."""
    cart = fetch_one("SELECT cart_id, customer_id, total_quantity, cart_total FROM carts " "WHERE cart_id = :cart_id", {"cart_id": cart_id})
    if cart is None:
        raise HTTPException(status_code=404, detail="Cart not found")
    cart["items"] = get_cart_items(cart_id)
    return cart