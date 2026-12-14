from fastapi import APIRouter, HTTPException, Query
from app.schemas.common import ErrorResponse
from app.schemas.customers import Customer, CustomerCarts, CustomerPage
from app.services.query_service import fetch_all, fetch_one, get_cart_items

router = APIRouter(prefix="/customers", tags=["customers"])
CUSTOMER_COLUMNS = ("customer_id, first_name, last_name, full_name, email, " "phone, city, state, country")


@router.get("", response_model=CustomerPage, summary="List customers")
def list_customers(skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)) -> dict:
    """Returns one page of customers."""
    total = fetch_one("SELECT COUNT(*) AS count FROM customers")["count"]
    items = fetch_all("SELECT " + CUSTOMER_COLUMNS + " FROM customers ""ORDER BY customer_id LIMIT :limit OFFSET :skip",{"skip": skip, "limit": limit})
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/{customer_id}", response_model=Customer, summary="Get one customer",responses={404: {"model": ErrorResponse, "description": "Customer not found"}})
def get_customer(customer_id: int) -> dict:
    """Returns one customer by id."""
    customer = fetch_one("SELECT " + CUSTOMER_COLUMNS + " FROM customers ""WHERE customer_id = :customer_id", {"customer_id": customer_id})
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return customer


@router.get("/{customer_id}/carts", response_model=CustomerCarts, summary="Get the carts of a customer",
            responses={404: {"model": ErrorResponse, "description": "Customer not found"}})
def get_customer_carts(customer_id: int) -> dict:
    """Returns all carts of one customer, each cart with its items."""
    customer = fetch_one("SELECT customer_id FROM customers WHERE customer_id = :customer_id",{"customer_id": customer_id})
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    carts = fetch_all("SELECT cart_id, customer_id, total_quantity, cart_total FROM carts " "WHERE customer_id = :customer_id ORDER BY cart_id",{"customer_id": customer_id})
    for cart in carts:
        cart["items"] = get_cart_items(cart["cart_id"])
    return {"customer_id": customer_id, "count": len(carts), "carts": carts}