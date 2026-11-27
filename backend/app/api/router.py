"""
Central API Router for SIH26010 Land Resurvey Prioritization System.
"""

from fastapi import APIRouter
from app.api.parcels import router as parcels_router
from app.api.clustering import router as clustering_router
from app.api.validation import router as validation_router
from app.api.export import router as export_router

api_router = APIRouter()
api_router.include_router(parcels_router)
api_router.include_router(clustering_router)
api_router.include_router(validation_router)
api_router.include_router(export_router)
