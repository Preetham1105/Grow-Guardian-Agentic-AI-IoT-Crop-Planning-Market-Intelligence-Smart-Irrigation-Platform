"""
Generates the curated 22-crop agricultural recommendation dataset (2,200 rows)
based on established NPK, pH, temperature, humidity, and rainfall intervals.
"""
from pathlib import Path
import numpy as np
import pandas as pd

# Format: crop: {feature: (min, max)}
CROP_AGRONOMIC_BOUNDS = {
    "rice":         {"N": (60, 99),  "P": (35, 60),  "K": (35, 45),   "temperature": (20.0, 27.0), "humidity": (80.0, 85.0), "ph": (5.0, 7.8), "rainfall": (182.0, 298.0)},
    "maize":        {"N": (60, 100), "P": (35, 60),  "K": (15, 25),   "temperature": (18.0, 26.5), "humidity": (55.0, 74.0), "ph": (5.5, 7.0), "rainfall": (60.0, 110.0)},
    "chickpea":     {"N": (20, 60),  "P": (55, 80),  "K": (75, 85),   "temperature": (17.0, 21.0), "humidity": (14.0, 20.0), "ph": (6.0, 8.8), "rainfall": (65.0, 95.0)},
    "kidneybeans":  {"N": (0, 40),   "P": (55, 80),  "K": (15, 25),   "temperature": (15.5, 24.5), "humidity": (18.0, 25.0), "ph": (5.5, 6.0), "rainfall": (60.0, 150.0)},
    "pigeonpeas":   {"N": (0, 40),   "P": (55, 80),  "K": (15, 25),   "temperature": (18.0, 37.0), "humidity": (30.0, 70.0), "ph": (4.5, 7.5), "rainfall": (90.0, 198.0)},
    "mothbeans":    {"N": (0, 40),   "P": (35, 60),  "K": (15, 25),   "temperature": (24.0, 32.0), "humidity": (40.0, 65.0), "ph": (3.5, 9.5), "rainfall": (30.0, 75.0)},
    "mungbean":     {"N": (0, 40),   "P": (35, 60),  "K": (15, 25),   "temperature": (27.0, 30.0), "humidity": (80.0, 90.0), "ph": (6.2, 7.2), "rainfall": (36.0, 60.0)},
    "blackgram":    {"N": (20, 60),  "P": (55, 80),  "K": (15, 25),   "temperature": (25.0, 35.0), "humidity": (60.0, 70.0), "ph": (6.5, 7.8), "rainfall": (60.0, 75.0)},
    "lentil":       {"N": (0, 40),   "P": (55, 80),  "K": (15, 25),   "temperature": (18.0, 30.0), "humidity": (60.0, 70.0), "ph": (5.9, 7.8), "rainfall": (35.0, 55.0)},
    "pomegranate":  {"N": (0, 40),   "P": (5, 30),   "K": (35, 45),   "temperature": (18.0, 25.0), "humidity": (85.0, 95.0), "ph": (5.5, 7.2), "rainfall": (102.0, 113.0)},
    "banana":       {"N": (80, 120), "P": (70, 95),  "K": (45, 55),   "temperature": (25.0, 30.0), "humidity": (75.0, 85.0), "ph": (5.5, 6.5), "rainfall": (90.0, 120.0)},
    "mango":        {"N": (0, 40),   "P": (15, 40),  "K": (25, 35),   "temperature": (27.0, 36.0), "humidity": (45.0, 55.0), "ph": (4.5, 7.0), "rainfall": (89.0, 101.0)},
    "grapes":       {"N": (0, 40),   "P": (120, 145),"K": (195, 205), "temperature": (9.0, 41.0),  "humidity": (80.0, 84.0), "ph": (5.5, 6.5), "rainfall": (65.0, 75.0)},
    "watermelon":   {"N": (80, 120), "P": (5, 30),   "K": (45, 55),   "temperature": (24.0, 27.0), "humidity": (80.0, 90.0), "ph": (6.0, 7.0), "rainfall": (40.0, 60.0)},
    "muskmelon":    {"N": (80, 120), "P": (5, 30),   "K": (45, 55),   "temperature": (27.0, 30.0), "humidity": (90.0, 95.0), "ph": (6.0, 6.8), "rainfall": (20.0, 30.0)},
    "apple":        {"N": (0, 40),   "P": (120, 145),"K": (195, 205), "temperature": (21.0, 24.0), "humidity": (90.0, 95.0), "ph": (5.5, 6.5), "rainfall": (100.0, 125.0)},
    "orange":       {"N": (0, 40),   "P": (5, 30),   "K": (5, 15),    "temperature": (10.0, 35.0), "humidity": (90.0, 95.0), "ph": (6.0, 8.0), "rainfall": (100.0, 120.0)},
    "papaya":       {"N": (31, 70),  "P": (46, 70),  "K": (45, 55),   "temperature": (23.0, 43.0), "humidity": (90.0, 95.0), "ph": (6.5, 7.0), "rainfall": (40.0, 248.0)},
    "coconut":      {"N": (0, 40),   "P": (5, 30),   "K": (25, 35),   "temperature": (25.0, 30.0), "humidity": (90.0, 100.0),"ph": (5.5, 6.5), "rainfall": (131.0, 225.0)},
    "cotton":       {"N": (100, 140),"P": (35, 60),  "K": (15, 25),   "temperature": (22.0, 26.0), "humidity": (75.0, 85.0), "ph": (5.8, 8.0), "rainfall": (60.0, 100.0)},
    "jute":         {"N": (60, 100), "P": (35, 60),  "K": (35, 45),   "temperature": (23.0, 27.0), "humidity": (70.0, 90.0), "ph": (6.0, 7.5), "rainfall": (150.0, 200.0)},
    "coffee":       {"N": (80, 120), "P": (15, 40),  "K": (25, 35),   "temperature": (23.0, 28.0), "humidity": (50.0, 70.0), "ph": (6.0, 7.5), "rainfall": (115.0, 199.0)},
}


def generate_crop_dataset(output_path: Path | None = None, samples_per_crop: int = 100) -> Path:
    if output_path is None:
        output_path = Path(__file__).resolve().parent / "data" / "crop_dataset.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed=42)
    rows = []

    for crop, bounds in CROP_AGRONOMIC_BOUNDS.items():
        for _ in range(samples_per_crop):
            row = {}
            for feat, (low, high) in bounds.items():
                center = (low + high) / 2.0
                std = max(0.15, (high - low) / 4.2)
                val = float(np.clip(rng.normal(center, std), low, high))
                if feat in {"N", "P", "K"}:
                    row[feat] = int(round(val))
                else:
                    row[feat] = round(val, 2)
            row["label"] = crop
            rows.append(row)

    df = pd.DataFrame(rows, columns=["N", "P", "K", "temperature", "humidity", "ph", "rainfall", "label"])
    df = df.sample(frac=1.0, random_state=42).reset_index(drop=True)
    df.to_csv(output_path, index=False)
    return output_path


if __name__ == "__main__":
    out = generate_crop_dataset()
    print(f"Generated dataset at: {out}")
