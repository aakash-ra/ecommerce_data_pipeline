from pydantic import BaseModel
from app.schemas.common import DecimalNumber

class Product(BaseModel):
    product_id: int
    name: str
    category: str
    brand: str
    price: DecimalNumber
    discount_percentage: DecimalNumber
    rating: DecimalNumber | None
    stock: int
    discounted_price: DecimalNumber
    stock_value: DecimalNumber
    availability: str

class ProductPage(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[Product]

class ProductSummary(BaseModel):
    total_products: int
    average_price: DecimalNumber | None
    min_price: DecimalNumber | None
    max_price: DecimalNumber | None
    total_stock: int | None
    inventory_value: DecimalNumber

class CategoryStatistics(BaseModel):
    category: str
    product_count: int
    average_price: DecimalNumber

class ProductStatistics(BaseModel):
    summary: ProductSummary
    by_category: list[CategoryStatistics]

class LowStockProducts(BaseModel):
    threshold: int
    count: int
    items: list[Product]