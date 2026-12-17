"""Keyword search column on document chunks for hybrid (keyword + vector) retrieval.

Revision ID: 3b8f1c2d9e41
Revises: ca7957ca2b01
Create Date: 2026-12-17 07:10:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '3b8f1c2d9e41'
down_revision: str | None = 'ca7957ca2b01'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A stored generated column fills itself for existing rows, so no re-embedding is needed.
    op.add_column('document_chunks', sa.Column(
        'search_vector', postgresql.TSVECTOR(),
        sa.Computed("to_tsvector('english', content)", persisted=True), nullable=True))
    op.create_index('ix_document_chunks_search_vector', 'document_chunks', ['search_vector'],
                    unique=False, postgresql_using='gin')


def downgrade() -> None:
    op.drop_index('ix_document_chunks_search_vector', table_name='document_chunks', postgresql_using='gin')
    op.drop_column('document_chunks', 'search_vector')
