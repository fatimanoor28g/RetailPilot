"""order_lines table for real-time sales

Revision ID: c3d4e5f6a7b8
Revises: b7c8d9e0f1a2
Create Date: 2026-12-28
"""
from alembic import op

revision = "c3d4e5f6a7b8"
down_revision = "b7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS order_lines (
            id SERIAL PRIMARY KEY,
            shopify_order_id BIGINT NOT NULL,
            shopify_line_id BIGINT,
            shopify_variant_id BIGINT,
            quantity INTEGER NOT NULL,
            order_created_at TIMESTAMPTZ,
            cancelled BOOLEAN NOT NULL DEFAULT FALSE
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_order_lines_shopify_order_id ON order_lines (shopify_order_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_order_lines_shopify_variant_id ON order_lines (shopify_variant_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS order_lines")
