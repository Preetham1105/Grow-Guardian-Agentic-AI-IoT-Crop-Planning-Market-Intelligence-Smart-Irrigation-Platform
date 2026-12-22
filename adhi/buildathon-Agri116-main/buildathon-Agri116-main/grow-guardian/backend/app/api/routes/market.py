from typing import Optional
from fastapi import APIRouter, Query

from app.ml.price_predictor import predict_vegetable_prices
from app.services.market_service import get_historical_price_analytics, get_market_prices


router = APIRouter(prefix="/api/market", tags=["Vegetable Market Intelligence"])


@router.get("/prices")
async def live_or_cached_prices(
    state: str = Query(default="Karnataka"),
    market: Optional[str] = Query(default="Mandya"),
    vegetable: Optional[str] = Query(default=None),
    refresh: bool = Query(default=False),
):
    return await get_market_prices(
        state=state,
        market=market,
        vegetable=vegetable,
        force_live_refresh=refresh,
    )


@router.get("/analytics")
def historical_analytics(
    vegetable: str = Query(default="Tomato"),
    market: str = Query(default="Mandya"),
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    days: int = Query(default=30, ge=7, le=90),
):
    return get_historical_price_analytics(
        vegetable=vegetable,
        market=market,
        period=period,
        days=days,
    )


@router.get("/predictions")
def price_predictions(
    vegetable: str = Query(default="Tomato"),
    market: str = Query(default="Mandya"),
):
    return predict_vegetable_prices(vegetable=vegetable, market=market).model_dump()
