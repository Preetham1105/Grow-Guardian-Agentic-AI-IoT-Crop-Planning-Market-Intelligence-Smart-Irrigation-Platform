"""
Builds the 12-vegetable agricultural dataset (2,400 samples) from VEGETABLE_CATALOG
and trains a Scikit-learn RandomForestClassifier suitability model.
"""
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from app.data.crop_catalog import VEGETABLE_CATALOG


FEATURE_COLUMNS = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
DATA_PATH = Path(__file__).resolve().parent / "data" / "vegetable_crop_dataset.csv"
ARTIFACT_PATH = Path(__file__).resolve().parent / "artifacts" / "crop_suitability_model.joblib"
MODEL_VERSION = "GrowGuardian-RF-Veg-v1.0"


def generate_vegetable_dataset(samples_per_veg: int = 200) -> Path:
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed=2026)
    rows = []

    for veg, spec in VEGETABLE_CATALOG.items():
        bounds_map = {
            "N": spec["N"],
            "P": spec["P"],
            "K": spec["K"],
            "temperature": spec["temp"],
            "humidity": spec["humidity"],
            "ph": spec["ph"],
            "rainfall": spec["rainfall"],
        }
        for _ in range(samples_per_veg):
            row = {}
            for feat, (lo, hi) in bounds_map.items():
                center = (lo + hi) / 2.0
                std = max(0.2, (hi - lo) / 4.0)
                val = float(np.clip(rng.normal(center, std), lo, hi))
                row[feat] = int(round(val)) if feat in {"N", "P", "K"} else round(val, 2)
            row["label"] = veg
            rows.append(row)

    df = pd.DataFrame(rows, columns=[*FEATURE_COLUMNS, "label"])
    df = df.sample(frac=1.0, random_state=42).reset_index(drop=True)
    df.to_csv(DATA_PATH, index=False)
    return DATA_PATH


def train_and_save_crop_model(regenerate_dataset: bool = False) -> dict:
    if regenerate_dataset or not DATA_PATH.exists():
        generate_vegetable_dataset()

    df = pd.read_csv(DATA_PATH)
    X = df[FEATURE_COLUMNS]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=220,
        max_depth=16,
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)

    accuracy = round(float(accuracy_score(y_test, y_pred)), 4)
    f1_macro = round(float(f1_score(y_test, y_pred, average="macro")), 4)

    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": clf,
        "features": FEATURE_COLUMNS,
        "classes": [str(c) for c in clf.classes_],
        "accuracy": accuracy,
        "f1_macro": f1_macro,
        "dataset_samples": int(len(df)),
        "model_version": MODEL_VERSION,
    }
    joblib.dump(bundle, ARTIFACT_PATH)
    return {
        "artifact_path": str(ARTIFACT_PATH),
        "accuracy": accuracy,
        "f1_macro": f1_macro,
        "dataset_samples": int(len(df)),
        "model_version": MODEL_VERSION,
    }


if __name__ == "__main__":
    summary = train_and_save_crop_model(regenerate_dataset=True)
    print(summary)
