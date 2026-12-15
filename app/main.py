from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from app.database import create_tables
from app.routers import analytics, carts, customers, pipeline, products
from app.schemas.common import ErrorResponse, HealthResponse
from app.services.query_service import fetch_one
from app.utils.logger import get_logger

logger = get_logger("api")

DESCRIPTION = ("API for the ecommerce data pipeline. "
               "The /pipeline endpoints need the X-API-Key header: press Authorize and paste your key. "
               "Products, customers, carts and analytics are open for reading.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        create_tables()
    except Exception as error:
        logger.warning("Could not prepare the database tables at start: %s", type(error).__name__)
    yield


app = FastAPI(title="Ecommerce Data Pipeline API", description=DESCRIPTION, lifespan=lifespan,responses={500: {"model": ErrorResponse, "description": "Unexpected server error"}})
app.include_router(products.router)
app.include_router(customers.router)
app.include_router(carts.router)
app.include_router(pipeline.router)
app.include_router(analytics.router)


@app.exception_handler(OperationalError)
async def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
    logger.error("Database unavailable on %s", request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unexpected %s on %s %s", type(exc).__name__, request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", response_model=HealthResponse, summary="Check that the API and database are up")
def health() -> dict:
    fetch_one("SELECT 1 AS ok")
    return {"status": "ok", "database": "up"}