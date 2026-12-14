from decimal import Decimal
from typing import Annotated
from pydantic import BaseModel, PlainSerializer

# (Decimal values (prices, percentages, ratings, seconds) stay Decimal in Python.
# In the JSON answer they are written as plain numbers, for example 100.5)

DecimalNumber = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
class ErrorResponse(BaseModel):
    detail: str

class HealthResponse(BaseModel):
    status: str
    database: str