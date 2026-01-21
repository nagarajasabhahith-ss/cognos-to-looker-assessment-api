"""
API v1 Router - Central routing for all API endpoints.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import auth, assessments, assets, dashboard, organizations

api_router = APIRouter()

# Include endpoint routers
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(organizations.router, prefix="/organizations", tags=["Organizations"])
api_router.include_router(assessments.router, prefix="/assessments", tags=["Assessments"])
api_router.include_router(assets.router, prefix="/assets", tags=["Assets"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["Dashboard"])
