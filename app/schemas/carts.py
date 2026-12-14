from pydantic import BaseModel
from app.schemas.common import DecimalNumber

class CartItem(BaseModel):
    product_id: int
    quantity: int
    price: DecimalNumber
    discounted_price: DecimalNumber
    total: DecimalNumber

class Cart(BaseModel):
    cart_id: int
    customer_id: int
    total_quantity: int
    cart_total: DecimalNumber

class CartWithItems(Cart):
    items: list[CartItem]

class CartPage(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[Cart]