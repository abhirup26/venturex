"""
VentureX — FastAPI backend entry point (Part 3).

Business Intelligence API over the Part 2 SQLite database.

Route modules
-------------
  /api/health                     — health + database connectivity
  /api/overview/*                 — dashboard KPIs, trends, city & category performance
  /api/revenue/*                  — revenue summary, monthly, daily, by city, by category
  /api/customers/*                — directory, summary, segments, top, retention
  /api/products/*                 — catalogue, performance, categories, low performers
  /api/marketing/*                — campaigns, discount analysis, campaign ROI
  /api/finance/*                  — P&L summary, profitability, monthly expenses
  /api/cities/*                   — directory, performance, comparison

Interactive documentation: /docs (Swagger UI) and /redoc.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import settings
from app.core.errors import AppError
from app.database import seed_data_if_empty
from app.database.session import check_database, get_db, engine
from app.database import sa_models as _db_models
from app.routes import (
    cities,
    customers,
    data,
    expansion,
    financial,
    marketing,
    market,
    overview,
    products,
    recommendations,
    reports,
    revenue,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the Part 2 demo data exists once; never rebuild an existing database.
    if check_database() is None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, seed_data_if_empty)
    try:
        from sqlalchemy.orm import sessionmaker
        _db_models.Base.metadata.create_all(bind=engine)
        app.state.db = engine
        app.state.db_session_maker = sessionmaker(bind=engine)
    except Exception as _init_db_err:
        import logging
        logging.getLogger(__name__).warning("Could not initialise application.db for tests: %s", _init_db_err)
    yield


OPENAPI_TAGS = [
    {"name": "health", "description": "Service and database health."},
    {"name": "overview", "description": "Dashboard-level KPIs and performance summaries."},
    {"name": "revenue", "description": "Revenue analytics with consistent accounting rules."},
    {"name": "customers", "description": "Customer activity, RFM segments and retention."},
    {"name": "products", "description": "Product and category performance."},
    {"name": "marketing", "description": "Discounts, campaigns and attributed ROI."},
    {"name": "finance", "description": "P&L, profitability and operating expenses."},
    {"name": "cities", "description": "City performance and comparison."},
    {"name": "market expansion", "description": "Market expansion, opportunity scoring, competitive intelligence and market-research import."},
    {"name": "business recommendations", "description": "Data-driven business recommendations, priority scoring, status management and impact analysis."},
]

app = FastAPI(
    title="VentureX API",
    description=(
        "Business Growth & Market Intelligence API for QuickBite.\n\n"
        "All figures are computed from the synthetic demo database created in Part 2. "
        "Only completed, non-returned orders count as sales. Metrics that cannot be "
        "computed reliably are returned as null rather than estimated.\n\n"
        "Shared filters on analytics endpoints: `start_date`, `end_date`, `city_id`, "
        "`category`, `order_status`, `segment`."
    ),
    version="3.0.0",
    lifespan=lifespan,
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------------------- error shapes


def _error(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "data": None,
            "error": {"code": code, "message": message, "details": details},
        },
    )


@app.exception_handler(AppError)
async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
    return _error(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error(
        422,
        "invalid_request",
        "Request validation failed.",
        jsonable_encoder(exc.errors()),
    )


@app.exception_handler(SQLAlchemyError)
async def handle_database_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return _error(
        503,
        "database_error",
        "The database could not complete this request.",
        {"type": exc.__class__.__name__},
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(exc.status_code, "http_error", str(exc.detail))


# ------------------------------------------------------------------- routers

app.include_router(overview.router, prefix="/api")
app.include_router(revenue.router, prefix="/api")
app.include_router(customers.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(marketing.router, prefix="/api")
app.include_router(financial.router, prefix="/api")
app.include_router(cities.router, prefix="/api")

# Kept from Part 1/2 placeholders — outside Part 3 scope, not yet DB-backed.
app.include_router(expansion.router, prefix="/api")
app.include_router(recommendations.router, prefix="/api")
app.include_router(data.router, prefix="/api")
app.include_router(reports.router, prefix="/api")

# Part 9 — market expansion & competitive intelligence (real DB-backed).
app.include_router(market.router, prefix="/api")


# -------------------------------------------------------------------- health


@app.get("/api/health", tags=["health"], summary="Health check")
def health() -> Dict[str, Any]:
    error = check_database()
    if error:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "status": "unavailable",
                "service": "venturex",
                "database": "unavailable",
                "message": error,
                "checked_at": datetime.utcnow().isoformat() + "Z",
            },
        )
    return {
        "success": True,
        "status": "ok",
        "service": "venturex",
        "version": app.version,
        "database": "connected",
        "checked_at": datetime.utcnow().isoformat() + "Z",
    }
