from functools import lru_cache
from typing import Any, Dict

import numpy as np
import pandas as pd
import joblib

from app.data.crop_catalog import TARGET_VEGETABLES, VEGETABLE_CATALOG
from app.ml.train_crop_model import ARTIFACT_PATH, FEATURE_COLUMNS, train_and_save_crop_model


@lru_cache(maxsize=1)
def load_crop_bundle() -> Dict[str, Any]:
    if not ARTIFACT_PATH.exists():
        train_and_save_crop_model()
    return joblib.load(ARTIFACT_PATH)


def _range_fit_score(value: float, bounds: tuple[float, float], tolerance: float) -> float:
    lo, hi = bounds
    if lo <= value <= hi:
        # Higher closer to center
        center = (lo + hi) / 2.0
        half = max(0.1, (hi - lo) / 2.0)
        return 100.0 - 10.0 * (abs(value - center) / half)
    dist = (lo - value) if value < lo else (value - hi)
    return max(0.0, 88.0 - (dist / max(0.1, tolerance)) * 45.0)


def score_all_vegetables_agronomy(
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    rainfall: float,
    soil_moisture: float,
    water_availability: str,
) -> Dict[str, Dict[str, Any]]:
    """
    Combines Scikit-learn RandomForestClassifier class probabilities with deterministic
    agronomic range-fit scoring (including water availability & soil moisture compatibility).
    """
    bundle = load_crop_bundle()
    model = bundle["model"]
    classes = bundle["classes"]

    row_df = pd.DataFrame(
        [[nitrogen, phosphorus, potassium, temperature, humidity, soil_ph, rainfall]],
        columns=FEATURE_COLUMNS,
    )
    probs = model.predict_proba(row_df)[0]
    prob_map = {classes[i]: float(probs[i]) * 100.0 for i in range(len(classes))}

    water_rank = {"Low": 1, "Medium": 2, "High": 3}.get(water_availability, 2)
    results: Dict[str, Dict[str, Any]] = {}

    for veg in TARGET_VEGETABLES:
        spec = VEGETABLE_CATALOG[veg]
        ml_prob = prob_map.get(veg, 0.0)

        ph_score = _range_fit_score(soil_ph, spec["ph"], 0.8)
        temp_score = _range_fit_score(temperature, spec["temp"], 5.0)
        hum_score = _range_fit_score(humidity, spec["humidity"], 18.0)
        rain_score = _range_fit_score(rainfall, spec["rainfall"], 45.0)
        moist_score = _range_fit_score(soil_moisture, (spec["moisture_min"], spec["moisture_target"] + 8.0), 15.0)

        crop_water_rank = {"Low": 1, "Medium": 2, "High": 3}.get(spec["water_need_level"], 2)
        if crop_water_rank <= water_rank:
            water_compat = 100.0
        elif crop_water_rank - water_rank == 1:
            water_compat = 68.0
        else:
            water_compat = 32.0

        agronomy_fit = (
            0.24 * ph_score
            + 0.24 * temp_score
            + 0.14 * hum_score
            + 0.12 * rain_score
            + 0.12 * moist_score
            + 0.14 * water_compat
        )

        # Blend ML classifier probability boost with full agronomic boundary score
        suitability = round(min(99.5, 0.78 * agronomy_fit + 0.22 * min(100.0, ml_prob * 2.2)), 2)

        results[veg] = {
            "vegetable": veg,
            "suitability_score": suitability,
            "ml_probability_pct": round(ml_prob, 2),
            "water_compatibility": water_compat,
            "ph_fit": round(ph_score, 1),
            "temp_fit": round(temp_score, 1),
            "model_version": bundle["model_version"],
        }

    return results
