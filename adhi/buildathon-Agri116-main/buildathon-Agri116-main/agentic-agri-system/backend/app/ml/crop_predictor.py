from functools import lru_cache
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd

from app.ml.train_crop_model import ARTIFACT_PATH, FEATURE_COLUMNS, train_and_save_model


@lru_cache(maxsize=1)
def load_crop_bundle() -> Dict[str, Any]:
    if not ARTIFACT_PATH.exists():
        train_and_save_model()
    return joblib.load(ARTIFACT_PATH)


def get_model_metadata() -> Dict[str, Any]:
    bundle = load_crop_bundle()
    return {
        "model_name": "Scikit-learn RandomForestClassifier",
        "model_version": bundle["model_version"],
        "accuracy": bundle["accuracy"],
        "f1_macro": bundle["f1_macro"],
        "dataset_samples": bundle["dataset_samples"],
        "supported_crops": bundle["classes"],
        "features": bundle["features"],
    }


def predict_crop_recommendation(
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    rainfall: float,
) -> Dict[str, Any]:
    bundle = load_crop_bundle()
    model = bundle["model"]
    classes: List[str] = bundle["classes"]
    profiles: Dict[str, Dict[str, Dict[str, float]]] = bundle["crop_profiles"]

    input_row = pd.DataFrame(
        [[nitrogen, phosphorus, potassium, temperature, humidity, soil_ph, rainfall]],
        columns=FEATURE_COLUMNS,
    )
    probs = model.predict_proba(input_row)[0]
    ranked_indices = np.argsort(probs)[::-1]

    top_idx = int(ranked_indices[0])
    top_crop = classes[top_idx]
    top_confidence = round(float(probs[top_idx]) * 100.0, 2)

    alternatives = []
    for idx in ranked_indices[1:4]:
        alternatives.append(
            {
                "crop": classes[int(idx)],
                "confidence": round(float(probs[int(idx)]) * 100.0, 2),
            }
        )

    # Build grounded explanation comparing input features to the recommended crop's trained profile
    profile = profiles.get(top_crop, {})
    input_map = {
        "N": nitrogen,
        "P": phosphorus,
        "K": potassium,
        "temperature": temperature,
        "humidity": humidity,
        "ph": soil_ph,
        "rainfall": rainfall,
    }
    feature_labels = {
        "N": "Nitrogen",
        "P": "Phosphorus",
        "K": "Potassium",
        "temperature": "Temperature",
        "humidity": "Humidity",
        "ph": "Soil pH",
        "rainfall": "Rainfall",
    }

    aligned = []
    deviating = []
    for key, val in input_map.items():
        stats = profile.get(key)
        if not stats:
            continue
        if stats["min"] <= val <= stats["max"]:
            aligned.append(f"{feature_labels[key]} ({val:.1f} within {stats['min']}–{stats['max']})")
        else:
            deviating.append(f"{feature_labels[key]} ({val:.1f} vs ideal avg {stats['mean']})")

    explanation_parts = [
        f"Trained {bundle['model_version']} recommends '{top_crop}' with {top_confidence:.1f}% probability."
    ]
    if aligned:
        explanation_parts.append("Strong alignment: " + ", ".join(aligned[:4]) + ".")
    if deviating:
        explanation_parts.append("Monitor/adjust: " + ", ".join(deviating[:3]) + ".")

    return {
        "recommended_crop": top_crop,
        "confidence_score": top_confidence,
        "alternatives": alternatives,
        "explanation": " ".join(explanation_parts),
        "model_version": bundle["model_version"],
        "data_type": "estimated",
    }
