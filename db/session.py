import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from db.models import Base

DATABASE_URL = os.environ["DATABASE_URL"].strip().strip('"').strip("'").split("DATABASE_URL=")[-1].strip().strip('"')

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    # Creates missing tables, then adds newer columns to tables that already exist.
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE price_history ADD COLUMN IF NOT EXISTS quantity INTEGER"))
        conn.execute(text("ALTER TABLE variants ADD COLUMN IF NOT EXISTS units_sold_30d INTEGER"))
