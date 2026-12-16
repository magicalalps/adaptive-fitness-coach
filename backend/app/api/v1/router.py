from fastapi import APIRouter

from app.api.v1 import analytics, auth, goals, health_data, sync, users, wearable_connections

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(goals.router)
api_v1_router.include_router(wearable_connections.router)
api_v1_router.include_router(sync.router)
api_v1_router.include_router(health_data.router)
api_v1_router.include_router(analytics.router)
