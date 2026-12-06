from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class WeatherObservation(Base, TimestampMixin):
    __tablename__ = "weather_observations"
    __table_args__ = (
        Index("ix_weather_obs_location", "location_key", "observed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    location_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(150), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False)
    precipitation_mm: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    wind_speed_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    humidity_pct: Mapped[Optional[float]] = mapped_column(Float)
    weather_code: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    condition_label: Mapped[str] = mapped_column(String(80), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="open-meteo", nullable=False)
    raw_payload: Mapped[Optional[dict]] = mapped_column(JSON)


class WeatherForecast(Base, TimestampMixin):
    __tablename__ = "weather_forecasts"
    __table_args__ = (
        Index("ix_weather_fcst_location", "location_key", "forecast_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    location_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    location_name: Mapped[str] = mapped_column(String(150), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    forecast_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    granularity: Mapped[str] = mapped_column(String(16), default="daily", nullable=False)  # hourly | daily
    temp_min_c: Mapped[Optional[float]] = mapped_column(Float)
    temp_max_c: Mapped[Optional[float]] = mapped_column(Float)
    precipitation_mm: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    precipitation_prob_pct: Mapped[Optional[float]] = mapped_column(Float)
    wind_speed_max_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    weather_code: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    condition_label: Mapped[str] = mapped_column(String(80), nullable=False)
    severe_risk_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="open-meteo", nullable=False)


class ModelRegistry(Base, TimestampMixin):
    __tablename__ = "model_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    algorithm: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    training_status: Mapped[str] = mapped_column(String(32), default="untrained", nullable=False)
    dataset_version: Mapped[Optional[str]] = mapped_column(String(64))
    artifact_path: Mapped[Optional[str]] = mapped_column(String(255))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feature_importance: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    trained_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Prediction(Base, TimestampMixin):
    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_type_entity", "prediction_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    prediction_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    model_registry_id: Mapped[Optional[int]] = mapped_column(ForeignKey("model_registry.id"))
    is_ml_trained: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    label_or_value: Mapped[str] = mapped_column(String(100), nullable=False)
    numeric_value: Mapped[Optional[float]] = mapped_column(Float)
    confidence_low: Mapped[Optional[float]] = mapped_column(Float)
    confidence_high: Mapped[Optional[float]] = mapped_column(Float)
    risk_level: Mapped[Optional[str]] = mapped_column(String(32))
    explanation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    horizon_days: Mapped[Optional[int]] = mapped_column(Integer)


class Alert(Base, TimestampMixin):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), default="warning", nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String(50))
    entity_id: Mapped[Optional[int]] = mapped_column(Integer)
    recommended_action: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)  # active, acknowledged, resolved
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Anomaly(Base, TimestampMixin):
    __tablename__ = "anomalies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    anomaly_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    entity_label: Mapped[str] = mapped_column(String(150), nullable=False)
    anomaly_type: Mapped[str] = mapped_column(String(80), nullable=False)
    detected_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_range: Mapped[str] = mapped_column(String(80), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False, index=True)  # open, investigated, resolved
    resolution_comments: Mapped[Optional[str]] = mapped_column(Text)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
