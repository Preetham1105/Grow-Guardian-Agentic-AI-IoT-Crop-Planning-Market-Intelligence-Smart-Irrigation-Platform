"""
Train and persist the Scikit-learn RandomForest Crop Recommendation model.
Usage:
    python -m app.ml.train_crop_model
"""
from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split

from app.ml.build_dataset import generate_crop_dataset


FEATURE_COLUMNS = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
DATA_PATH = Path(__file__).resolve().parent / "data" / "crop_dataset.csv"
ARTIFACT_PATH = Path(__file__).resolve().parent / "artifacts" / "crop_model.joblib"
MODEL_VERSION = "RandomForestClassifier-v1.0"


def train_and_save_model() -> dict:
    if not DATA_PATH.exists():
        generate_crop_dataset(DATA_PATH)

    df = pd.read_csv(DATA_PATH)
    X = df[FEATURE_COLUMNS]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=200,
        max_depth=16,
        min_samples_split=2,
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    accuracy = float(accuracy_score(y_test, y_pred))
    f1_macro = float(f1_score(y_test, y_pred, average="macro"))

    # Compute empirical crop centroids & ranges for transparent explanations
    crop_profiles = {}
    for crop_name, group in df.groupby("label"):
        crop_profiles[str(crop_name)] = {
            feat: {
                "mean": round(float(group[feat].mean()), 2),
                "min": round(float(group[feat].min()), 2),
                "max": round(float(group[feat].max()), 2),
            }
            for feat in FEATURE_COLUMNS
        }

    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model": clf,
        "features": FEATURE_COLUMNS,
        "classes": [str(c) for c in clf.classes_],
        "crop_profiles": crop_profiles,
        "accuracy": round(accuracy, 4),
        "f1_macro": round(f1_macro, 4),
        "dataset_samples": int(len(df)),
        "model_version": MODEL_VERSION,
    }
    joblib.dump(bundle, ARTIFACT_PATH)
    return {
        "artifact_path": str(ARTIFACT_PATH),
        "accuracy": bundle["accuracy"],
        "f1_macro": bundle["f1_macro"],
        "dataset_samples": bundle["dataset_samples"],
        "crops_count": len(bundle["classes"]),
        "model_version": MODEL_VERSION,
    }


if __name__ == "__main__":
    summary = train_and_save_model()
    print(f"Trained {summary['model_version']} on {summary['dataset_samples']} samples.")
    print(f"Test Accuracy: {summary['accuracy'] * 100:.2f}% | Macro F1: {summary['f1_macro']:.4f}")
    print(f"Artifact saved to: {summary['artifact_path']}")
