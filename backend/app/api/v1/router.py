from fastapi import APIRouter

from app.api.v1.endpoints import (
    agents,
    analytics,
    auth,
    chat,
    conversations,
    health,
    knowledge_base,
    leads,
    organizations,
    public_chat,
    subscriptions,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(knowledge_base.router)
api_router.include_router(agents.router)
api_router.include_router(chat.router)
api_router.include_router(conversations.router)
api_router.include_router(public_chat.router)
api_router.include_router(leads.router)
api_router.include_router(analytics.router)
api_router.include_router(subscriptions.router)
