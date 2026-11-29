"""Version 1 API router composition."""

from fastapi import APIRouter

from app.api.v1 import auth, connections, governance, organizations, scans, schema

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(connections.router)
api_router.include_router(schema.router)
api_router.include_router(scans.router)
api_router.include_router(governance.router)
