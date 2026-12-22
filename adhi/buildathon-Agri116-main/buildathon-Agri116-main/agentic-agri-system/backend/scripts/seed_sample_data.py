"""
Seed realistic sample farm data, sensor readings, irrigation history, and alerts.
Usage:
    python scripts/seed_sample_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import Base, SessionLocal, engine
from app.services.seed_service import seed_initial_data_if_empty


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        result = seed_initial_data_if_empty(db)
        print(result)


if __name__ == "__main__":
    main()
