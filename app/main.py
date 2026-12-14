from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from app.routers import analytics, carts, customers, pipeline, products
from app.schemas.common import HealthResponse
from app.services.query_service import fetch_one
from app.utils.logger import get_logger

logger = get_logger("api")
app = FastAPI(title="Ecommerce Data Pipeline API")
app.include_router(products.router)
app.include_router(customers.router)
app.include_router(carts.router)
app.include_router(pipeline.router)
app.include_router(analytics.router)

@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
    logger.error("Database unavailable on %s", request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

@app.get("/health", response_model=HealthResponse, summary="Check that the API and database are up")
def health() -> dict:
    fetch_one("SELECT 1 AS ok")
    return {"status": "ok", "database": "up"}