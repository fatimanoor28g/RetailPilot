import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select

if "DATABASE_URL" in st.secrets:
    os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]

load_dotenv()

from db.models import ReturnSuggestion  # noqa: E402
from db.session import SessionLocal  # noqa: E402

TIMEZONE = "Asia/Karachi"

st.set_page_config(page_title="Return suggestions", layout="wide")
st.title("Return suggestions")
st.caption(
    "Recommendations only. Approve or decline each return in Shopify yourself. "
    "Rules: 4-day return window; gift cards and final-sale items are non-returnable."
)


@st.cache_data(ttl=300)
def load_returns() -> pd.DataFrame:
    with SessionLocal() as session:
        rows = session.execute(
            select(
                ReturnSuggestion.return_name,
                ReturnSuggestion.order_name,
                ReturnSuggestion.recommendation,
                ReturnSuggestion.reason,
                ReturnSuggestion.created_at,
            ).order_by(ReturnSuggestion.created_at.desc())
        ).all()

    df = pd.DataFrame(rows, columns=["return", "order", "recommendation", "reason", "created_at"])
    if not df.empty:
        df["created_at"] = df["created_at"].dt.tz_convert(TIMEZONE).dt.strftime("%d %b %Y, %H:%M")
    return df


try:
    df = load_returns()
except Exception:
    st.info("Return suggestions are not ready yet. They appear after run_returns.py has run once.")
else:
    if df.empty:
        st.info("No return requests yet.")
    else:
        col1, col2 = st.columns(2)
        col1.metric("Approve", int((df["recommendation"] == "approve").sum()))
        col2.metric("Escalate", int((df["recommendation"] == "escalate").sum()))
        st.dataframe(pd.DataFrame({
            "Return": df["return"],
            "Order": df["order"],
            "Recommendation": df["recommendation"].map(
                {"approve": "APPROVE", "escalate": "ESCALATE (review manually)"}
            ),
            "Why": df["reason"],
            "Recorded": df["created_at"],
        }), hide_index=True)
