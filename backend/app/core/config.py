"""
Configuration and Application Settings for SIH26010 Land Survey Application.
"""

import os
from pathlib import Path
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

class Settings(BaseModel):
    APP_NAME: str = "Bhu-Nirdeshak: Land Resurvey Prioritization Engine"
    API_V1_STR: str = "/api/v1"
    PROJECT_PROBLEM_CODE: str = "SIH26010"
    DEFAULT_CSV_PATH: Path = DATA_DIR / "synthetic_cadastral_records_5000.csv"
    CACHE_DIR: Path = DATA_DIR / "cache"
    DATABASE_URL: str = f"sqlite:///{DATA_DIR}/cadastral_records.db"
    CORS_ORIGINS: list[str] = ["*"]
    RANDOM_SEED: int = 2026

settings = Settings()
settings.CACHE_DIR.mkdir(parents=True, exist_ok=True)
