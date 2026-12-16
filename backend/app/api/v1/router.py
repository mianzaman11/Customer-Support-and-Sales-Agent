from fastapi import APIRouter

from app.api.v1.endpoints import agents, auth, health, knowledge_base, organizations

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(knowledge_base.router)
api_router.include_router(agents.router)
