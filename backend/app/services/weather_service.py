from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.models.intelligence import WeatherForecast, WeatherObservation
from app.models.logistics import Shipment
from app.models.supply_chain import Warehouse

logger = configure_logging()

WMO_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def decode_wmo_code(code: int) -> str:
    return WMO_CODES.get(code, f"Weather code {code}")


class BaseWeatherProvider(ABC):
    @abstractmethod
    async def fetch_forecast_bundle(self, latitude: float, longitude: float) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    async def search_locations(self, query: str, count: int = 8) -> list[dict[str, Any]]:
        raise NotImplementedError


class OpenMeteoProvider(BaseWeatherProvider):
    """Official Open-Meteo REST API integration (https://open-meteo.com/en/docs)."""

    def __init__(self) -> None:
        settings = get_settings()
        self.base_url = settings.OPEN_METEO_BASE_URL.rstrip("/")
        self.geocoding_url = settings.OPEN_METEO_GEOCODING_URL.rstrip("/")

    async def fetch_forecast_bundle(self, latitude: float, longitude: float) -> dict[str, Any]:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m",
            "hourly": "temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
            "timezone": "UTC",
            "forecast_days": 7,
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{self.base_url}/forecast", params=params)
            if resp.status_code == 429:
                raise RuntimeError("Open-Meteo rate limit exceeded (HTTP 429).")
            resp.raise_for_status()
            data = resp.json()
            if "current" not in data or "daily" not in data:
                raise ValueError("Invalid response payload from Open-Meteo API.")
            return data

    async def search_locations(self, query: str, count: int = 8) -> list[dict[str, Any]]:
        params = {"name": query, "count": count, "language": "en", "format": "json"}
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{self.geocoding_url}/search", params=params)
            resp.raise_for_status()
            data = resp.json()
            results = []
            for item in data.get("results", []):
                results.append({
                    "name": item.get("name"),
                    "country": item.get("country", ""),
                    "admin1": item.get("admin1", ""),
                    "latitude": item.get("latitude"),
                    "longitude": item.get("longitude"),
                })
            return results


def _location_key(lat: float, lon: float) -> str:
    return f"{round(lat, 2)}_{round(lon, 2)}"


def _assess_conditions(
    precipitation_mm: float,
    wind_kmh: float,
    temp_c: float,
    weather_code: int,
    precip_prob_pct: Optional[float] = None,
) -> tuple[str, list[str], float]:
    """Evaluates weather disruption risk from physical thresholds."""
    reasons: list[str] = []
    score = 0.0

    if precipitation_mm >= 25.0 or (precip_prob_pct is not None and precip_prob_pct >= 80 and precipitation_mm >= 10):
        score += 45.0
        reasons.append(f"Heavy rainfall ({precipitation_mm:.1f} mm)")
    elif precipitation_mm >= 8.0:
        score += 22.0
        reasons.append(f"Moderate rainfall ({precipitation_mm:.1f} mm)")

    if wind_kmh >= 60.0:
        score += 40.0
        reasons.append(f"Strong winds ({wind_kmh:.1f} km/h)")
    elif wind_kmh >= 38.0:
        score += 18.0
        reasons.append(f"Elevated winds ({wind_kmh:.1f} km/h)")

    if temp_c <= -5.0 or temp_c >= 40.0:
        score += 25.0
        reasons.append(f"Extreme temperature ({temp_c:.1f} °C)")

    if weather_code in {65, 67, 75, 82, 86, 95, 96, 99}:
        score += 35.0
        reasons.append(f"Severe weather event ({decode_wmo_code(weather_code)})")

    score = min(100.0, round(score, 1))
    if score >= 65.0:
        level = "Critical"
    elif score >= 40.0:
        level = "High"
    elif score >= 18.0:
        level = "Medium"
    else:
        level = "Low"
    return level, reasons, score


class WeatherService:
    def __init__(self, provider: Optional[BaseWeatherProvider] = None) -> None:
        self.provider = provider or OpenMeteoProvider()
        self.settings = get_settings()

    async def get_location_weather(
        self,
        db: Session,
        latitude: float,
        longitude: float,
        location_name: str = "Selected Location",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        loc_key = _location_key(latitude, longitude)
        ttl = timedelta(seconds=self.settings.WEATHER_CACHE_TTL_SECONDS)
        now = datetime.now(timezone.utc)

        latest_obs = (
            db.query(WeatherObservation)
            .filter(WeatherObservation.location_key == loc_key)
            .order_by(WeatherObservation.observed_at.desc())
            .first()
        )

        obs_time = latest_obs.observed_at if latest_obs else None
        if obs_time and obs_time.tzinfo is None:
            obs_time = obs_time.replace(tzinfo=timezone.utc)

        is_fresh = bool(obs_time and (now - obs_time) < ttl and not force_refresh)

        if not is_fresh:
            try:
                bundle = await self.provider.fetch_forecast_bundle(latitude, longitude)
                current = bundle["current"]
                w_code = int(current.get("weather_code", 0))
                obs = WeatherObservation(
                    location_key=loc_key,
                    location_name=location_name,
                    latitude=latitude,
                    longitude=longitude,
                    observed_at=now,
                    temperature_c=float(current.get("temperature_2m", 0.0)),
                    precipitation_mm=float(current.get("precipitation", 0.0)),
                    wind_speed_kmh=float(current.get("wind_speed_10m", 0.0)),
                    humidity_pct=float(current["relative_humidity_2m"]) if current.get("relative_humidity_2m") is not None else None,
                    weather_code=w_code,
                    condition_label=decode_wmo_code(w_code),
                    provider="open-meteo",
                    raw_payload={"fetched_at": now.isoformat()},
                )
                db.add(obs)

                # Replace cached forecasts for this location
                db.query(WeatherForecast).filter(WeatherForecast.location_key == loc_key).delete(synchronize_session=False)

                daily = bundle.get("daily", {})
                dates = daily.get("time", [])
                for idx, d_str in enumerate(dates):
                    d_code = int((daily.get("weather_code") or [0])[idx] or 0)
                    p_sum = float((daily.get("precipitation_sum") or [0.0])[idx] or 0.0)
                    p_prob = (daily.get("precipitation_probability_max") or [None])[idx]
                    w_max = float((daily.get("wind_speed_10m_max") or [0.0])[idx] or 0.0)
                    t_max = float((daily.get("temperature_2m_max") or [0.0])[idx] or 0.0)
                    t_min = float((daily.get("temperature_2m_min") or [0.0])[idx] or 0.0)
                    lvl, _, _ = _assess_conditions(p_sum, w_max, t_max, d_code, p_prob)
                    fc_time = datetime.fromisoformat(d_str).replace(tzinfo=timezone.utc)
                    db.add(
                        WeatherForecast(
                            location_key=loc_key,
                            location_name=location_name,
                            latitude=latitude,
                            longitude=longitude,
                            forecast_time=fc_time,
                            granularity="daily",
                            temp_min_c=t_min,
                            temp_max_c=t_max,
                            precipitation_mm=p_sum,
                            precipitation_prob_pct=float(p_prob) if p_prob is not None else None,
                            wind_speed_max_kmh=w_max,
                            weather_code=d_code,
                            condition_label=decode_wmo_code(d_code),
                            severe_risk_flag=lvl in {"High", "Critical"},
                            provider="open-meteo",
                        )
                    )

                hourly = bundle.get("hourly", {})
                h_times = hourly.get("time", [])[:24]
                for idx, h_str in enumerate(h_times):
                    h_code = int((hourly.get("weather_code") or [0])[idx] or 0)
                    h_precip = float((hourly.get("precipitation") or [0.0])[idx] or 0.0)
                    h_prob = (hourly.get("precipitation_probability") or [None])[idx]
                    h_wind = float((hourly.get("wind_speed_10m") or [0.0])[idx] or 0.0)
                    h_temp = float((hourly.get("temperature_2m") or [0.0])[idx] or 0.0)
                    lvl, _, _ = _assess_conditions(h_precip, h_wind, h_temp, h_code, h_prob)
                    db.add(
                        WeatherForecast(
                            location_key=loc_key,
                            location_name=location_name,
                            latitude=latitude,
                            longitude=longitude,
                            forecast_time=datetime.fromisoformat(h_str).replace(tzinfo=timezone.utc),
                            granularity="hourly",
                            temp_min_c=h_temp,
                            temp_max_c=h_temp,
                            precipitation_mm=h_precip,
                            precipitation_prob_pct=float(h_prob) if h_prob is not None else None,
                            wind_speed_max_kmh=h_wind,
                            weather_code=h_code,
                            condition_label=decode_wmo_code(h_code),
                            severe_risk_flag=lvl in {"High", "Critical"},
                            provider="open-meteo",
                        )
                    )

                db.commit()
                db.refresh(obs)
                return self._format_weather_response(db, obs, is_stale=False, status="live")
            except Exception as exc:
                logger.warning("Open-Meteo fetch failed for (%s, %s): %s", latitude, longitude, exc)
                if latest_obs:
                    return self._format_weather_response(
                        db,
                        latest_obs,
                        is_stale=True,
                        status="cached_stale",
                        error_note=f"Live weather API unavailable ({exc}); serving cached observation.",
                    )
                return {
                    "status": "unavailable",
                    "is_stale": True,
                    "location_name": location_name,
                    "latitude": latitude,
                    "longitude": longitude,
                    "provider": "open-meteo",
                    "last_updated": None,
                    "error_note": f"Open-Meteo weather data unavailable and no cached data exists: {exc}",
                    "current": None,
                    "daily_forecast": [],
                    "hourly_forecast": [],
                }

        return self._format_weather_response(db, latest_obs, is_stale=False, status="cached_fresh")

    def _format_weather_response(
        self,
        db: Session,
        obs: WeatherObservation,
        is_stale: bool,
        status: str,
        error_note: Optional[str] = None,
    ) -> dict[str, Any]:
        daily_rows = (
            db.query(WeatherForecast)
            .filter(WeatherForecast.location_key == obs.location_key, WeatherForecast.granularity == "daily")
            .order_by(WeatherForecast.forecast_time.asc())
            .all()
        )
        hourly_rows = (
            db.query(WeatherForecast)
            .filter(WeatherForecast.location_key == obs.location_key, WeatherForecast.granularity == "hourly")
            .order_by(WeatherForecast.forecast_time.asc())
            .all()
        )

        lvl, reasons, risk_score = _assess_conditions(
            obs.precipitation_mm,
            obs.wind_speed_kmh,
            obs.temperature_c,
            obs.weather_code,
        )

        return {
            "status": status,
            "is_stale": is_stale,
            "location_name": obs.location_name,
            "latitude": obs.latitude,
            "longitude": obs.longitude,
            "provider": obs.provider,
            "last_updated": obs.observed_at.isoformat(),
            "error_note": error_note,
            "risk_level": lvl,
            "risk_score": risk_score,
            "risk_reasons": reasons,
            "current": {
                "temperature_c": obs.temperature_c,
                "precipitation_mm": obs.precipitation_mm,
                "wind_speed_kmh": obs.wind_speed_kmh,
                "humidity_pct": obs.humidity_pct,
                "weather_code": obs.weather_code,
                "condition_label": obs.condition_label,
            },
            "daily_forecast": [
                {
                    "date": r.forecast_time.date().isoformat(),
                    "temp_min_c": r.temp_min_c,
                    "temp_max_c": r.temp_max_c,
                    "precipitation_mm": r.precipitation_mm,
                    "precipitation_prob_pct": r.precipitation_prob_pct,
                    "wind_speed_max_kmh": r.wind_speed_max_kmh,
                    "weather_code": r.weather_code,
                    "condition_label": r.condition_label,
                    "severe_risk_flag": r.severe_risk_flag,
                }
                for r in daily_rows
            ],
            "hourly_forecast": [
                {
                    "time": r.forecast_time.isoformat(),
                    "temperature_c": r.temp_max_c,
                    "precipitation_mm": r.precipitation_mm,
                    "precipitation_prob_pct": r.precipitation_prob_pct,
                    "wind_speed_kmh": r.wind_speed_max_kmh,
                    "weather_code": r.weather_code,
                    "condition_label": r.condition_label,
                    "severe_risk_flag": r.severe_risk_flag,
                }
                for r in hourly_rows
            ],
        }

    async def evaluate_active_shipments_weather(self, db: Session, limit: int = 20) -> dict[str, Any]:
        active_shipments = (
            db.query(Shipment)
            .filter(Shipment.status.in_(["Pending", "Processing", "In Transit", "Delayed"]))
            .order_by(Shipment.expected_delivery.asc())
            .limit(limit)
            .all()
        )
        # Deduplicate destination/origin coordinate checks per warehouse/city for efficiency
        cache_by_key: dict[str, dict[str, Any]] = {}
        results: list[dict[str, Any]] = []
        unavailable_count = 0

        for shp in active_shipments:
            o_key = _location_key(shp.origin_lat, shp.origin_lon)
            d_key = _location_key(shp.destination_lat, shp.destination_lon)

            if o_key not in cache_by_key:
                cache_by_key[o_key] = await self.get_location_weather(
                    db, shp.origin_lat, shp.origin_lon, f"{shp.origin_city}, {shp.origin_country}"
                )
            if d_key not in cache_by_key:
                cache_by_key[d_key] = await self.get_location_weather(
                    db, shp.destination_lat, shp.destination_lon, f"{shp.destination_city}, {shp.destination_country}"
                )

            origin_w = cache_by_key[o_key]
            dest_w = cache_by_key[d_key]

            if origin_w["status"] == "unavailable" and dest_w["status"] == "unavailable":
                unavailable_count += 1
                results.append({
                    "shipment_id": shp.id,
                    "shipment_code": shp.shipment_code,
                    "origin": f"{shp.origin_city}, {shp.origin_country}",
                    "destination": f"{shp.destination_city}, {shp.destination_country}",
                    "status": shp.status,
                    "weather_risk_level": "Unknown",
                    "weather_risk_score": None,
                    "factors": ["Weather API unavailable; no cached observation for route."],
                    "is_stale": True,
                    "last_updated": None,
                })
                continue

            # Evaluate both current and 48h daily forecast peak risk across origin & destination
            peak_score = 0.0
            factors: list[str] = []
            is_stale = bool(origin_w.get("is_stale") or dest_w.get("is_stale"))
            last_updated = dest_w.get("last_updated") or origin_w.get("last_updated")

            for label, w_data in [("Origin", origin_w), ("Destination", dest_w)]:
                if w_data.get("current"):
                    cur_score = float(w_data.get("risk_score") or 0.0)
                    peak_score = max(peak_score, cur_score)
                    for r in w_data.get("risk_reasons", []):
                        factors.append(f"{label} ({w_data['location_name']}): {r}")
                for fc in w_data.get("daily_forecast", [])[:2]:
                    lvl, f_reasons, f_score = _assess_conditions(
                        fc["precipitation_mm"],
                        fc["wind_speed_max_kmh"],
                        fc["temp_max_c"] or 15.0,
                        fc["weather_code"],
                        fc.get("precipitation_prob_pct"),
                    )
                    if f_score > 0:
                        peak_score = max(peak_score, f_score)
                        for r in f_reasons:
                            factors.append(f"{label} forecast {fc['date']}: {r}")

            if peak_score >= 65:
                risk_lvl = "Critical"
            elif peak_score >= 40:
                risk_lvl = "High"
            elif peak_score >= 18:
                risk_lvl = "Medium"
            else:
                risk_lvl = "Low"

            results.append({
                "shipment_id": shp.id,
                "shipment_code": shp.shipment_code,
                "origin": f"{shp.origin_city}, {shp.origin_country}",
                "destination": f"{shp.destination_city}, {shp.destination_country}",
                "status": shp.status,
                "weather_risk_level": risk_lvl,
                "weather_risk_score": round(peak_score, 1),
                "factors": list(dict.fromkeys(factors))[:5] or ["Favorable route conditions observed."],
                "is_stale": is_stale,
                "last_updated": last_updated,
                "origin_weather": origin_w.get("current"),
                "destination_weather": dest_w.get("current"),
            })

        high_risk = [r for r in results if r["weather_risk_level"] in {"High", "Critical"}]
        return {
            "provider": "open-meteo",
            "evaluated_shipments": len(results),
            "high_risk_count": len(high_risk),
            "unavailable_count": unavailable_count,
            "shipments": results,
        }

    async def get_warehouse_weather_summary(self, db: Session) -> list[dict[str, Any]]:
        warehouses = db.query(Warehouse).all()
        summaries = []
        for wh in warehouses:
            data = await self.get_location_weather(
                db, wh.latitude, wh.longitude, f"{wh.city}, {wh.country}"
            )
            summaries.append({
                "warehouse_id": wh.id,
                "warehouse_code": wh.code,
                "warehouse_name": wh.name,
                **data,
            })
        return summaries
