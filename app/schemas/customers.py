from pydantic import BaseModel
from app.schemas.carts import CartWithItems

class Customer(BaseModel):
    customer_id: int
    first_name: str
    last_name: str
    full_name: str
    email: str
    phone: str | None
    city: str | None
    state: str | None
    country: str | None

class CustomerPage(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[Customer]

class CustomerCarts(BaseModel):
    customer_id: int
    count: int
    carts: list[CartWithItems]