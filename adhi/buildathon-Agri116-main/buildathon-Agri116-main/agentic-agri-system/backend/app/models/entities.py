from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(40), default="farmer", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    farms: Mapped[list["Farm"]] = relationship("Farm", back_populates="owner", cascade="all, delete-orphan")


class Farm(Base):
    __tablename__ = "farms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location_name: Mapped[str] = mapped_column(String(120), default="Mysuru, India", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, default=12.2958, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, default=76.6394, nullable=False)
    area_hectares: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    soil_type: Mapped[str] = mapped_column(String(60), default="Loamy", nullable=False)
    current_crop: Mapped[str] = mapped_column(String(80), default="rice", nullable=False)

    water_tank_capacity_liters: Mapped[float] = mapped_column(Float, default=10000.0, nullable=False)
    water_available_liters: Mapped[float] = mapped_column(Float, default=7200.0, nullable=False)

    moisture_min_threshold: Mapped[float] = mapped_column(Float, default=35.0, nullable=False)
    moisture_max_threshold: Mapped[float] = mapped_column(Float, default=75.0, nullable=False)
    temp_max_threshold: Mapped[float] = mapped_column(Float, default=35.0, nullable=False)
    ph_min_threshold: Mapped[float] = mapped_column(Float, default=5.5, nullable=False)
    ph_max_threshold: Mapped[float] = mapped_column(Float, default=7.8, nullable=False)

    simulation_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    pump_safety_armed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pump_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pump_authorized_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    esp32_device_id: Mapped[str] = mapped_column(String(80), default="esp32-node-01", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    owner: Mapped["User"] = relationship("User", back_populates="farms")
    sensor_readings: Mapped[list["SensorReading"]] = relationship(
        "SensorReading", back_populates="farm", cascade="all, delete-orphan"
    )
    crop_recommendations: Mapped[list["CropRecommendation"]] = relationship(
        "CropRecommendation", back_populates="farm", cascade="all, delete-orphan"
    )
    irrigation_history: Mapped[list["IrrigationHistory"]] = relationship(
        "IrrigationHistory", back_populates="farm", cascade="all, delete-orphan"
    )
    fertilizer_recommendations: Mapped[list["FertilizerRecommendation"]] = relationship(
        "FertilizerRecommendation", back_populates="farm", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["Alert"]] = relationship(
        "Alert", back_populates="farm", cascade="all, delete-orphan"
    )
    agent_decisions: Mapped[list["AgentDecision"]] = relationship(
        "AgentDecision", back_populates="farm", cascade="all, delete-orphan"
    )


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)

    soil_moisture: Mapped[float] = mapped_column(Float, nullable=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    soil_ph: Mapped[float] = mapped_column(Float, nullable=False)
    light_intensity: Mapped[float] = mapped_column(Float, nullable=False)

    nitrogen: Mapped[float] = mapped_column(Float, default=75.0, nullable=False)
    phosphorus: Mapped[float] = mapped_column(Float, default=42.0, nullable=False)
    potassium: Mapped[float] = mapped_column(Float, default=40.0, nullable=False)
    rainfall_mm: Mapped[float] = mapped_column(Float, default=120.0, nullable=False)
    water_available_liters: Mapped[float] = mapped_column(Float, default=7200.0, nullable=False)

    source: Mapped[str] = mapped_column(String(30), default="simulation", nullable=False)
    data_type: Mapped[str] = mapped_column(String(30), default="simulated", nullable=False)
    device_id: Mapped[str] = mapped_column(String(80), default="sim-node-01", nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="sensor_readings")


class CropRecommendation(Base):
    __tablename__ = "crop_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)

    nitrogen: Mapped[float] = mapped_column(Float, nullable=False)
    phosphorus: Mapped[float] = mapped_column(Float, nullable=False)
    potassium: Mapped[float] = mapped_column(Float, nullable=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    humidity: Mapped[float] = mapped_column(Float, nullable=False)
    soil_ph: Mapped[float] = mapped_column(Float, nullable=False)
    rainfall: Mapped[float] = mapped_column(Float, nullable=False)

    recommended_crop: Mapped[str] = mapped_column(String(80), nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    alternatives_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str] = mapped_column(String(60), default="rf-v1", nullable=False)
    data_type: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="crop_recommendations")


class IrrigationHistory(Base):
    __tablename__ = "irrigation_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)
    authorized_by_user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    trigger_source: Mapped[str] = mapped_column(String(50), default="manual_authorized", nullable=False)
    recommended_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_duration_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_water_liters: Mapped[float] = mapped_column(Float, nullable=False)
    soil_moisture_before: Mapped[float] = mapped_column(Float, nullable=False)
    soil_moisture_after: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    pump_status: Mapped[str] = mapped_column(String(30), default="completed", nullable=False)
    pump_mode: Mapped[str] = mapped_column(String(30), default="simulated", nullable=False)
    safety_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="irrigation_history")


class FertilizerRecommendation(Base):
    __tablename__ = "fertilizer_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)

    crop_name: Mapped[str] = mapped_column(String(80), nullable=False)
    current_n: Mapped[float] = mapped_column(Float, nullable=False)
    current_p: Mapped[float] = mapped_column(Float, nullable=False)
    current_k: Mapped[float] = mapped_column(Float, nullable=False)

    target_n: Mapped[float] = mapped_column(Float, nullable=False)
    target_p: Mapped[float] = mapped_column(Float, nullable=False)
    target_k: Mapped[float] = mapped_column(Float, nullable=False)

    deficient_nutrients_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    recommendations_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    wastage_reduction_tips_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    estimated_wastage_reduction_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    data_type: Mapped[str] = mapped_column(String(30), default="estimated", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="fertilizer_recommendations")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)

    alert_type: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(60), nullable=False)
    metric_value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold_value: Mapped[float] = mapped_column(Float, nullable=False)

    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="alerts")


class AgentDecision(Base):
    __tablename__ = "agent_decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)

    trigger_mode: Mapped[str] = mapped_column(String(40), default="manual_evaluate", nullable=False)
    ollama_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    llm_model: Mapped[str] = mapped_column(String(80), default="llama3.2", nullable=False)
    tools_invoked_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    anomaly_detected: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recommended_crop: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    irrigation_needed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recommended_irrigation_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_water_liters: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fertilizer_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    summary_reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    raw_tool_outputs_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)

    farm: Mapped["Farm"] = relationship("Farm", back_populates="agent_decisions")
