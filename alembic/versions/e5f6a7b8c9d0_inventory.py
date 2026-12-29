"""inventory_item_links and inventory_levels

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-30
"""
from alembic import op

revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS inventory_item_links (
            id SERIAL PRIMARY KEY,
            variant_id INTEGER NOT NULL UNIQUE REFERENCES variants(id),
            inventory_item_id BIGINT NOT NULL UNIQUE
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS inventory_levels (
            id SERIAL PRIMARY KEY,
            inventory_item_id BIGINT NOT NULL,
            location_id BIGINT NOT NULL,
            available INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_inventory_levels_item_location UNIQUE (inventory_item_id, location_id)
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_inventory_levels_inventory_item_id ON inventory_levels (inventory_item_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS inventory_levels")
    op.execute("DROP TABLE IF EXISTS inventory_item_links")
