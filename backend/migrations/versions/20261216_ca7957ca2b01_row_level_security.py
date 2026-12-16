"""Row-Level Security on tenant tables.

When a request sets app.current_org_id (see app.core.dependencies.set_tenant), PostgreSQL only
returns and accepts rows of that organization, even if a query forgets its organization filter.
When it is unset (auth flows, the public widget lookup, background workers), queries rely on the
service-layer filters. Superusers bypass RLS, so the app must connect as a non-superuser role.


Revision ID: ca7957ca2b01
Revises: 062d58ff0d09
Create Date: 2026-12-16 10:05:18.086303
"""
from collections.abc import Sequence

from alembic import op

revision: str = 'ca7957ca2b01'
down_revision: str | None = '062d58ff0d09'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TENANT_TABLES = [
    "knowledge_bases", "agents", "documents", "document_chunks", "conversations", "messages",
    "conversation_notes", "leads", "lead_notes", "usage_counters", "daily_metrics", "llm_usage",
    "background_jobs", "invitations",
]

# NULLIF turns an unset or empty setting into NULL, so the uuid cast never sees ''.
CONDITION = (
    "NULLIF(current_setting('app.current_org_id', true), '') IS NULL "
    "OR organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid"
)


def upgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} USING ({CONDITION}) WITH CHECK ({CONDITION})")


def downgrade() -> None:
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
