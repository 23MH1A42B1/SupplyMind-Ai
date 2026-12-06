from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.models import User
from app.services.weather_service import WeatherService

router = APIRouter(prefix="/weather", tags=["Weather Intelligence"])


@router.get("/current")
async def get_current_weather(
    lat: float = Query(default=51.9244),
    lon: float = Query(default=4.4777),
    location_name: str = Query(default="Rotterdam, Netherlands"),
    refresh: bool = Query(default=False),
    _: User = Depends(require_module_access("weather")),
    db: Session = Depends(get_db),
):
    svc = WeatherService()
    data = await svc.get_location_weather(db, lat, lon, location_name, force_refresh=refresh)
    return data


@router.get("/forecast")
async def get_weather_forecast(
    lat: float = Query(default=51.9244),
    lon: float = Query(default=4.4777),
    location_name: str = Query(default="Rotterdam, Netherlands"),
    refresh: bool = Query(default=False),
    _: User = Depends(require_module_access("weather")),
    db: Session = Depends(get_db),
):
    svc = WeatherService()
    return await svc.get_location_weather(db, lat, lon, location_name, force_refresh=refresh)


@router.get("/locations")
async def search_weather_locations(
    query: str = Query(min_length=2),
    _: User = Depends(require_module_access("weather")),
):
    svc = WeatherService()
    try:
        results = await svc.provider.search_locations(query)
        return {"query": query, "results": results}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Open-Meteo location search unavailable: {exc}")


@router.get("/shipment-risk")
async def get_shipment_weather_risk(
    limit: int = Query(default=20, ge=1, le=50),
    _: User = Depends(require_module_access("weather")),
    db: Session = Depends(get_db),
):
    svc = WeatherService()
    return await svc.evaluate_active_shipments_weather(db, limit=limit)


@router.get("/warehouses")
async def get_warehouse_weather(
    _: User = Depends(require_module_access("weather")),
    db: Session = Depends(get_db),
):
    svc = WeatherService()
    return await svc.get_warehouse_weather_summary(db)
