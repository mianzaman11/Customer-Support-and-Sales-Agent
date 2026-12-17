"""Role-based access control: which role may do what inside an organization."""

from enum import StrEnum

from app.models.enums import Role


class Permission(StrEnum):
    ORG_READ = "org:read"
    ORG_UPDATE = "org:update"
    ORG_DELETE = "org:delete"
    MEMBERS_READ = "members:read"
    MEMBERS_MANAGE = "members:manage"
    AGENTS_READ = "agents:read"
    AGENTS_MANAGE = "agents:manage"
    KNOWLEDGE_READ = "knowledge:read"
    KNOWLEDGE_MANAGE = "knowledge:manage"
    CONVERSATIONS_READ = "conversations:read"
    CONVERSATIONS_HANDLE = "conversations:handle"
    LEADS_READ = "leads:read"
    LEADS_MANAGE = "leads:manage"
    LEADS_EXPORT = "leads:export"
    ANALYTICS_READ = "analytics:read"
    BILLING_READ = "billing:read"
    BILLING_MANAGE = "billing:manage"
    CHAT_TEST = "chat:test"


_VIEWER = {Permission.ORG_READ, Permission.MEMBERS_READ, Permission.AGENTS_READ, Permission.KNOWLEDGE_READ,
           Permission.CONVERSATIONS_READ, Permission.LEADS_READ, Permission.ANALYTICS_READ}
_SUPPORT = _VIEWER | {Permission.CONVERSATIONS_HANDLE, Permission.LEADS_MANAGE, Permission.CHAT_TEST}
_ADMIN = _SUPPORT | {Permission.ORG_UPDATE, Permission.MEMBERS_MANAGE, Permission.AGENTS_MANAGE,
                     Permission.KNOWLEDGE_MANAGE, Permission.LEADS_EXPORT, Permission.BILLING_READ}
_OWNER = _ADMIN | {Permission.ORG_DELETE, Permission.BILLING_MANAGE}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset(_VIEWER),
    Role.SUPPORT_AGENT: frozenset(_SUPPORT),
    Role.ADMIN: frozenset(_ADMIN),
    Role.OWNER: frozenset(_OWNER),
}

ROLE_RANK = {Role.VIEWER: 0, Role.SUPPORT_AGENT: 1, Role.ADMIN: 2, Role.OWNER: 3}


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS[role]
