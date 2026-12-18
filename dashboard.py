import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select

if "DATABASE_URL" in st.secrets:
    os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]

load_dotenv()

from db.models import Competitor, PriceSnapshot, Product, Variant  # noqa: E402
from db.session import SessionLocal  # noqa: E402

TIMEZONE = "Asia/Karachi"
STOCK_TEXT = {True: "In stock", False: "Out of stock"}
REORDER_THRESHOLD = int(os.environ.get("REORDER_THRESHOLD", "5"))

st.set_page_config(page_title="RetailPilot Price Intelligence", layout="wide")


@st.cache_data(ttl=300)
def load_snapshots() -> pd.DataFrame:
    with SessionLocal() as session:
        rows = session.execute(
            select(
                Competitor.base_url,
                Product.title,
                Variant.title,
                Variant.id,
                PriceSnapshot.price,
                PriceSnapshot.available,
                PriceSnapshot.quantity,
                PriceSnapshot.captured_at,
            )
            .select_from(Competitor)
            .join(Product, Product.competitor_id == Competitor.id)
            .join(Variant, Variant.product_id == Product.id)
            .join(PriceSnapshot, PriceSnapshot.variant_id == Variant.id)
            .order_by(PriceSnapshot.captured_at)
        ).all()

    df = pd.DataFrame(
        rows,
        columns=[
            "store", "product", "variant", "variant_id",
            "price", "available", "quantity", "captured_at",
        ],
    )
    if df.empty:
        return df
    df["price"] = df["price"].astype(float)
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["captured_at"] = df["captured_at"].dt.tz_convert(TIMEZONE)
    df["label"] = df["product"] + " / " + df["variant"]
    return df


def find_changes(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["variant_id", "captured_at"]).copy()
    df["prev_price"] = df.groupby("variant_id")["price"].shift()
    df["prev_available"] = df.groupby("variant_id")["available"].shift()
    changed = df[
        df["prev_price"].notna()
        & ((df["price"] != df["prev_price"]) | (df["available"] != df["prev_available"]))
    ].sort_values("captured_at", ascending=False)

    return pd.DataFrame({
        "Time": changed["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
        "Product / variant": changed["label"],
        "Old price": changed["prev_price"],
        "New price": changed["price"],
        "Old stock": changed["prev_available"].map(STOCK_TEXT),
        "New stock": changed["available"].map(STOCK_TEXT),
    })


def main() -> None:
    st.title("RetailPilot: Price Intelligence")
    df = load_snapshots()
    if df.empty:
        st.info("Abhi koi data nahi hai. Pehle run_own_store.py chalayein.")
        return

    changes = find_changes(df)
    latest = df.sort_values("captured_at").groupby("variant_id").tail(1).sort_values("label")
    reorder = latest[latest["quantity"].notna() & (latest["quantity"] <= REORDER_THRESHOLD)]
    last_check = df["captured_at"].max().strftime("%d %b %Y, %H:%M")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Variants tracked", int(df["variant_id"].nunique()))
    col2.metric("Last check (PKT)", last_check)
    col3.metric("Changes found", len(changes))
    col4.metric("Reorder warnings", len(reorder))

    st.subheader(f"Reorder list ({REORDER_THRESHOLD} ya us se kam stock)")
    if reorder.empty:
        st.write("Abhi koi item reorder ki list mein nahi hai.")
    else:
        st.dataframe(pd.DataFrame({
            "Product / variant": reorder["label"],
            "Quantity left": reorder["quantity"].astype(int),
            "Last checked": reorder["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
        }), hide_index=True)

    st.subheader("Recent changes")
    if changes.empty:
        st.write("Abhi tak koi change nahi mila.")
    else:
        st.dataframe(changes, hide_index=True)

    st.subheader("Price history")
    selected = st.selectbox("Product choose karein", sorted(df["label"].unique()))
    history = df[df["label"] == selected].set_index("captured_at")["price"]
    st.line_chart(history)

    st.subheader("Current status")
    status = pd.DataFrame({
        "Product / variant": latest["label"],
        "Price": latest["price"],
        "Stock": latest["available"].map(STOCK_TEXT),
        "Quantity": latest["quantity"].map(lambda q: "Not tracked" if pd.isna(q) else str(int(q))),
        "Last checked": latest["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
    })
    st.dataframe(status, hide_index=True)


main()
