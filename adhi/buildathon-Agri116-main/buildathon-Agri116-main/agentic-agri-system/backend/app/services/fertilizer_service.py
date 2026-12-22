from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.entities import (
    Alert,
    Farm,
    FertilizerRecommendation,
    IrrigationHistory,
    SensorReading,
)
from app.schemas.fertilizer import (
    FertilizerActionItem,
    FertilizerAnalysisOut,
    NutrientStatus,
    ResourceReportOut,
)


# Target NPK levels (mg/kg) derived from crop agronomic profiles
CROP_NPK_TARGETS: Dict[str, Tuple[float, float, float]] = {
    "rice": (80.0, 48.0, 40.0),
    "maize": (80.0, 48.0, 20.0),
    "chickpea": (40.0, 68.0, 80.0),
    "kidneybeans": (20.0, 68.0, 20.0),
    "pigeonpeas": (20.0, 68.0, 20.0),
    "mothbeans": (20.0, 48.0, 20.0),
    "mungbean": (20.0, 48.0, 20.0),
    "blackgram": (40.0, 68.0, 20.0),
    "lentil": (20.0, 68.0, 20.0),
    "pomegranate": (20.0, 18.0, 40.0),
    "banana": (100.0, 82.0, 50.0),
    "mango": (20.0, 28.0, 30.0),
    "grapes": (20.0, 132.0, 200.0),
    "watermelon": (100.0, 18.0, 50.0),
    "muskmelon": (100.0, 18.0, 50.0),
    "apple": (20.0, 132.0, 200.0),
    "orange": (20.0, 18.0, 10.0),
    "papaya": (50.0, 58.0, 50.0),
    "coconut": (20.0, 18.0, 30.0),
    "cotton": (120.0, 48.0, 20.0),
    "jute": (80.0, 48.0, 40.0),
    "coffee": (100.0, 28.0, 30.0),
}


def analyze_fertilizer_needs(
    db: Session,
    farm: Farm,
    latest_reading: Optional[SensorReading],
    crop_override: Optional[str] = None,
    persist: bool = True,
) -> FertilizerAnalysisOut:
    crop_name = (crop_override or farm.current_crop or "rice").lower().strip()
    target_n, target_p, target_k = CROP_NPK_TARGETS.get(crop_name, (75.0, 45.0, 40.0))

    cur_n = latest_reading.nitrogen if latest_reading else 75.0
    cur_p = latest_reading.phosphorus if latest_reading else 42.0
    cur_k = latest_reading.potassium if latest_reading else 40.0
    reading_source = (
        f"{latest_reading.source} ({latest_reading.data_type})"
        if latest_reading
        else "farm baseline default"
    )

    nutrients = [
        ("Nitrogen (N)", cur_n, target_n, "Urea (46% N) / Neem-Coated Urea", "Vermicompost + Azospirillum biofertilizer", "Split dose: 50% basal, 25% vegetative, 25% pre-flowering"),
        ("Phosphorus (P)", cur_p, target_p, "Diammonium Phosphate (DAP / SSP)", "Rock phosphate + Phosphate Solubilizing Bacteria (PSB)", "Basal root-zone placement prior to planting"),
        ("Potassium (K)", cur_k, target_k, "Muriate of Potash (MOP / SOP)", "Composted banana peel / Wood ash + Potash Mobilizer", "Basal + fruit/grain filling stage fertigation"),
    ]

    statuses: List[NutrientStatus] = []
    deficient_names: List[str] = []
    actions: List[FertilizerActionItem] = []

    for label, current_val, target_val, synth_prod, org_alt, timing in nutrients:
        deficit = round(max(0.0, target_val - current_val), 1)
        ratio = current_val / target_val if target_val > 0 else 1.0
        if ratio < 0.85:
            status_tag = "deficient"
            deficient_names.append(label)
        elif ratio > 1.25:
            status_tag = "excess"
        else:
            status_tag = "optimal"

        statuses.append(
            NutrientStatus(
                nutrient=label,
                measured_or_input_mg_kg=round(current_val, 1),
                target_mg_kg=round(target_val, 1),
                deficit_mg_kg=deficit,
                status=status_tag,
                data_source=reading_source,
            )
        )

        if deficit > 0.0 and status_tag == "deficient":
            # Convert mg/kg soil deficit (~2.0 factor for top 15cm furrow slice) -> kg/ha product
            dosage_per_ha = round(deficit * 1.85, 1)
            total_farm_kg = round(dosage_per_ha * farm.area_hectares, 1)
            actions.append(
                FertilizerActionItem(
                    nutrient=label,
                    product_suggestion=synth_prod,
                    dosage_kg_per_hectare=dosage_per_ha,
                    total_farm_kg=total_farm_kg,
                    organic_alternative=org_alt,
                    application_timing=timing,
                )
            )

    tips: List[str] = []
    if not deficient_names:
        tips.append(
            f"All primary NPK nutrients are balanced for {crop_name}. Skip blanket fertilization this cycle to save 100% of unnecessary chemical inputs."
        )
        wastage_pct = 28.0
    else:
        tips.append(
            "Use split-dose fertigation instead of broadcast spreading to cut nitrogen volatilization & leaching by 22–30%."
        )
        wastage_pct = 22.0

    for st in statuses:
        if st.status == "excess":
            tips.append(
                f"{st.nutrient} is already in excess ({st.measured_or_input_mg_kg} vs target {st.target_mg_kg} mg/kg) — eliminate {st.nutrient} additives immediately."
            )
            wastage_pct += 6.0

    if latest_reading and (latest_reading.soil_ph < 5.8 or latest_reading.soil_ph > 7.6):
        tips.append(
            f"Soil pH is {latest_reading.soil_ph:.2f}; amend pH toward 6.2–7.0 first so applied nutrients remain bio-available instead of locking up."
        )

    tips.append(
        "Schedule irrigation strictly when soil moisture drops below crop threshold to prevent fertilizer runoff."
    )

    wastage_pct = round(min(45.0, wastage_pct), 1)

    record_id: Optional[int] = None
    created_at: Optional[datetime] = datetime.now(timezone.utc)

    if persist:
        rec = FertilizerRecommendation(
            farm_id=farm.id,
            crop_name=crop_name,
            current_n=round(cur_n, 1),
            current_p=round(cur_p, 1),
            current_k=round(cur_k, 1),
            target_n=target_n,
            target_p=target_p,
            target_k=target_k,
            deficient_nutrients_json=deficient_names,
            recommendations_json=[a.model_dump() for a in actions],
            wastage_reduction_tips_json=tips,
            estimated_wastage_reduction_pct=wastage_pct,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        record_id = rec.id
        created_at = rec.created_at

    return FertilizerAnalysisOut(
        id=record_id,
        farm_id=farm.id,
        crop_name=crop_name,
        area_hectares=farm.area_hectares,
        nutrient_statuses=statuses,
        deficient_nutrients=deficient_names,
        recommendations=actions,
        wastage_reduction_tips=tips,
        estimated_wastage_reduction_pct=wastage_pct,
        created_at=created_at,
    )


def compute_resource_report(db: Session, farm: Farm) -> ResourceReportOut:
    irr_rows = (
        db.query(IrrigationHistory)
        .filter(
            IrrigationHistory.farm_id == farm.id,
            IrrigationHistory.pump_status.in_(["completed", "running"]),
        )
        .all()
    )
    total_events = len(irr_rows)
    total_liters = round(sum(r.estimated_water_liters for r in irr_rows), 1)

    # Traditional flood irrigation typically consumes ~1.45x precision drip water volume
    baseline_flood = round(total_liters * 1.45, 1) if total_liters > 0 else 0.0
    saved_liters = round(max(0.0, baseline_flood - total_liters), 1)
    efficiency_pct = round((saved_liters / baseline_flood) * 100.0, 1) if baseline_flood > 0 else 31.0

    fert_rows = (
        db.query(FertilizerRecommendation)
        .filter(FertilizerRecommendation.farm_id == farm.id)
        .all()
    )
    avg_wastage = (
        round(sum(f.estimated_wastage_reduction_pct for f in fert_rows) / len(fert_rows), 1)
        if fert_rows
        else 24.0
    )

    sensor_count = db.query(SensorReading).filter(SensorReading.farm_id == farm.id).count()
    active_alerts = (
        db.query(Alert)
        .filter(Alert.farm_id == farm.id, Alert.is_acknowledged == False)  # noqa: E712
        .count()
    )

    summary = [
        f"Precision drip scheduling saved an estimated {saved_liters:,.0f} L compared to flood irrigation.",
        f"Targeted NPK planning reduces projected fertilizer wastage by {avg_wastage:.1f}%.",
    ]
    if active_alerts > 0:
        summary.append(f"Resolve {active_alerts} active field alert(s) to maintain peak sustainability efficiency.")
    else:
        summary.append("All monitored field thresholds are healthy with zero active resource anomalies.")

    return ResourceReportOut(
        farm_id=farm.id,
        total_irrigation_events=total_events,
        total_estimated_water_liters=total_liters,
        water_available_liters=round(farm.water_available_liters, 1),
        water_tank_capacity_liters=round(farm.water_tank_capacity_liters, 1),
        baseline_flood_irrigation_liters=baseline_flood,
        estimated_water_saved_liters=saved_liters,
        water_efficiency_pct=efficiency_pct,
        fertilizer_analyses_count=len(fert_rows),
        avg_wastage_reduction_pct=avg_wastage,
        sensor_readings_count=sensor_count,
        active_alerts_count=active_alerts,
        recommendations_summary=summary,
    )
