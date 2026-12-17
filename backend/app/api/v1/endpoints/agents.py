import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import DbSession, OrgContext, require
from app.core.permissions import Permission
from app.schemas.agent import AgentCreate, AgentOut, AgentUpdate
from app.services.agent_service import AgentService, to_out

router = APIRouter(prefix="/agents", tags=["agents"])

CanRead = Annotated[OrgContext, Depends(require(Permission.AGENTS_READ))]
CanManage = Annotated[OrgContext, Depends(require(Permission.AGENTS_MANAGE))]


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(body: AgentCreate, ctx: CanManage, db: DbSession) -> AgentOut:
    return to_out(await AgentService(db).create(ctx, body))


@router.get("", response_model=list[AgentOut])
async def list_agents(ctx: CanRead, db: DbSession) -> list[AgentOut]:
    return [to_out(a) for a in await AgentService(db).list(ctx)]


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: uuid.UUID, ctx: CanRead, db: DbSession) -> AgentOut:
    return to_out(await AgentService(db).get(ctx, agent_id))


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(agent_id: uuid.UUID, body: AgentUpdate, ctx: CanManage, db: DbSession) -> AgentOut:
    return to_out(await AgentService(db).update(ctx, agent_id, body))


@router.post("/{agent_id}/rotate-key", response_model=AgentOut)
async def rotate_public_key(agent_id: uuid.UUID, ctx: CanManage, db: DbSession) -> AgentOut:
    """Issue a new widget key. Websites using the old snippet stop working."""
    return to_out(await AgentService(db).rotate_key(ctx, agent_id))


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(agent_id: uuid.UUID, ctx: CanManage, db: DbSession) -> Response:
    await AgentService(db).delete(ctx, agent_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
