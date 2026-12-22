"""
Seed Grow Guardian structures into Firebase Realtime Database.
Usage:
    python scripts/seed_firebase_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.seed_service import seed_firebase_if_empty


if __name__ == "__main__":
    print(seed_firebase_if_empty())
