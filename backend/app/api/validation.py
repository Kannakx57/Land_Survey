"""
Validation API Endpoints.
Serves statistical rigor benchmarks, ROC/PR curves, paired permutation tests,
cluster dispute enrichment, and executive decision verdicts.
"""

import json
from pathlib import Path
from fastapi import APIRouter, HTTPException
from app.core.config import settings

router = APIRouter(prefix="/validation", tags=["Validation"])

@router.get("/summary")
def get_validation_summary():
    val_file = settings.CACHE_DIR / "validation_summary.json"
    if val_file.exists():
        with open(val_file, "r") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="Validation summary not found. Run seed script first.")

@router.get("/diagnostics")
def get_feature_diagnostics():
    diag_file = settings.CACHE_DIR / "feature_diagnostics.json"
    if diag_file.exists():
        with open(diag_file, "r") as f:
            return json.load(f)
    raise HTTPException(status_code=404, detail="Feature diagnostics not found. Run seed script first.")
