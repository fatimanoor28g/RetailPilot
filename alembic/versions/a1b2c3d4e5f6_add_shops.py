"""add shops table and shop_id on competitors

Revision ID: a1b2c3d4e5f6
Revises: 579869a2a0e9
Create Date: 2026-12-26
"""
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "579869a2a0e9"
branch_labels = None
depends_on = None

OWN_DOMAIN = "retailpilot.myshopify.com"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS shops (
            id SERIAL PRIMARY KEY,
            domain VARCHAR(200) NOT NULL UNIQUE,
            name VARCHAR(200) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute(f"""
        INSERT INTO shops (domain, name)
        VALUES ('{OWN_DOMAIN}', 'RetailPilot (own store)')
        ON CONFLICT (domain) DO NOTHING
    """)
    op.execute("ALTER TABLE competitors ADD COLUMN IF NOT EXISTS shop_id INTEGER REFERENCES shops(id)")
    op.execute(f"""
        UPDATE competitors
        SET shop_id = (SELECT id FROM shops WHERE domain = '{OWN_DOMAIN}')
        WHERE shop_id IS NULL
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE competitors DROP COLUMN IF EXISTS shop_id")
    op.execute("DROP TABLE IF EXISTS shops")
