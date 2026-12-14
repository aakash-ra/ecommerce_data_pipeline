from pydantic import BaseModel
from app.schemas.common import DecimalNumber

class AnalyticsSummary(BaseModel):
    total_products: int
    total_customers: int
    total_carts: int
    total_inventory_stock_value: DecimalNumber

class TopProductByPrice(BaseModel):
    product_id: int
    name: str
    category: str
    price: DecimalNumber

class TopProductByQuantity(BaseModel):
    product_id: int
    name: str
    total_quantity: int

class CustomerCartAmount(BaseModel):
    customer_id: int
    full_name: str
    cart_count: int
    total_cart_amount: DecimalNumber

class CustomerCartAmounts(BaseModel):
    note: str
    items: list[CustomerCartAmount]