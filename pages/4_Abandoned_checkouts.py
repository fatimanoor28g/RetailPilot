import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select

if "DATABASE_URL" in st.secrets:
    os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]

load_dotenv()

from db.models import AbandonedCheckout  # noqa: E402
from db.session import SessionLocal  # noqa: E402

TIMEZONE = "Asia/Karachi"
EMPTY_ITEMS = "no items recorded"

st.set_page_config(page_title="Abandoned checkouts", layout="wide")
st.title("Abandoned checkouts")
st.caption(
    "Owner view only. No customer names, emails or addresses are stored, "
    "and no messages are sent to customers from this page."
)


@st.cache_data(ttl=300)
def load_checkouts() -> pd.DataFrame:
    with SessionLocal() as session:
        rows = session.execute(
            select(
                AbandonedCheckout.name,
                AbandonedCheckout.created_at,
                AbandonedCheckout.total,
                AbandonedCheckout.currency,
                AbandonedCheckout.items_summary,
                AbandonedCheckout.status,
            ).order_by(AbandonedCheckout.created_at.desc())
        ).all()

    df = pd.DataFrame(rows, columns=["name", "created_at", "total", "currency", "items", "status"])
    if not df.empty:
        df["total"] = df["total"].astype(float)
        df["created_at"] = df["created_at"].dt.tz_convert(TIMEZONE)
    return df


def top_products(open_df: pd.DataFrame) -> pd.DataFrame:
    counts: dict[str, int] = {}
    for text in open_df["items"]:
        for part in str(text).split(" | "):
            if not part or part == EMPTY_ITEMS:
                continue
            title = part.split(" x ", 1)[-1]
            counts[title] = counts.get(title, 0) + 1
    return pd.DataFrame(
        sorted(counts.items(), key=lambda kv: -kv[1]),
        columns=["Product", "Open checkouts containing it"],
    )


try:
    df = load_checkouts()
except Exception:
    st.info("Abandoned checkout data is not ready yet. It appears after run_checkouts.py has run once.")
else:
    if df.empty:
        st.info("No abandoned checkouts in the database yet.")
    else:
        open_df = df[df["status"] == "open"]
        recovered_count = int((df["status"] == "recovered").sum())
        currency = df["currency"].iloc[0] or ""

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Open checkouts", len(open_df))
        col2.metric(f"Open value ({currency})", f"{open_df['total'].sum():,.2f}")
        col3.metric("Recovered", recovered_count)
        col4.metric("Stored total", len(df))

        st.subheader("Products most often left in open checkouts")
        if open_df.empty:
            st.write("No open checkouts right now.")
        else:
            st.dataframe(top_products(open_df), hide_index=True)

        st.subheader("All checkouts (last 7 days)")
        st.dataframe(pd.DataFrame({
            "Time": df["created_at"].dt.strftime("%d %b %Y, %H:%M"),
            "Checkout": df["name"],
            "Total": df["total"],
            "Currency": df["currency"],
            "Items": df["items"],
            "Status": df["status"].map({"open": "OPEN", "recovered": "RECOVERED"}),
        }), hide_index=True)
