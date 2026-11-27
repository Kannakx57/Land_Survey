"""
Single-command launcher for SIH26010 Land Resurvey Prioritization Engine.
Starts FastAPI server on http://localhost:8000
"""

import sys
import subprocess
from pathlib import Path

def main():
    backend_dir = Path(__file__).resolve().parent / "backend"
    sys.path.insert(0, str(backend_dir))

    import uvicorn
    print("\n" + "="*70)
    print("  BHU-NIRDESHAK: Land Resurvey Prioritization Engine (SIH26010)")
    print("  Distance-Metric Grouping: Euclidean vs. Gower for Rural Cadastres")
    print("="*70)
    print("\n🚀 Starting server...")
    print("👉 Web Application: http://localhost:8000")
    print("👉 REST API Docs:   http://localhost:8000/docs")
    print("👉 ReDoc Specs:     http://localhost:8000/redoc\n")

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False, app_dir=str(backend_dir))

if __name__ == "__main__":
    main()
