from db.session import SessionLocal, init_db
from db.models import AbandonedCheckout
from sqlalchemy import delete

init_db()
with SessionLocal() as session:
    session.execute(delete(AbandonedCheckout).where(AbandonedCheckout.name.like("DEMO-%")))
    session.commit()
print("Demo checkouts removed")
