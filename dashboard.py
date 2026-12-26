import os
from datetime import datetime, timezone

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import select

if "DATABASE_URL" in st.secrets:
    os.environ["DATABASE_URL"] = st.secrets["DATABASE_URL"]
    if "OWN_STORE_NAME" in st.secrets:
        os.environ["OWN_STORE_NAME"] = st.secrets["OWN_STORE_NAME"]

load_dotenv()

from collector.stock_sales import LEAD_TIME_DAYS, SAFETY_DAYS, reorder_suggestion  # noqa: E402
from db.models import Competitor, PriceSnapshot, Product, Variant  # noqa: E402
from db.session import SessionLocal  # noqa: E402

TIMEZONE = "Asia/Karachi"
from config import OWN_STORE_NAME, REORDER_THRESHOLD  # noqa: E402
STOCK_TEXT = {True: "In stock", False: "Out of stock"}

STALE_HOURS = 36

st.set_page_config(page_title="RetailPilot Price Intelligence", layout="wide")


@st.cache_data(ttl=300)
def load_snapshots() -> pd.DataFrame:
    with SessionLocal() as session:
        rows = session.execute(
            select(
                Competitor.name,
                Product.title,
                Variant.title,
                Variant.id,
                PriceSnapshot.price,
                PriceSnapshot.available,
                PriceSnapshot.quantity,
                Variant.units_sold_30d,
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
            "store_name", "product", "variant", "variant_id",
            "price", "available", "quantity", "units", "captured_at",
        ],
    )
    if df.empty:
        return df
    df["price"] = df["price"].astype(float)
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["units"] = pd.to_numeric(df["units"], errors="coerce")
    df["captured_at"] = df["captured_at"].dt.tz_convert(TIMEZONE)
    df["label"] = df["product"] + " / " + df["variant"]
    df["full_label"] = df["store_name"] + " | " + df["label"]
    df["is_own"] = df["store_name"] == OWN_STORE_NAME
    return df


def find_changes(df: pd.DataFrame, label_col: str = "label") -> pd.DataFrame:
    df = df.sort_values(["variant_id", "captured_at"]).copy()
    df["prev_price"] = df.groupby("variant_id")["price"].shift()
    df["prev_available"] = df.groupby("variant_id")["available"].shift()
    changed = df[
        df["prev_price"].notna()
        & ((df["price"] != df["prev_price"]) | (df["available"] != df["prev_available"]))
    ].sort_values("captured_at", ascending=False)

    return pd.DataFrame({
        "Time": changed["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
        "Product / variant": changed[label_col],
        "Old price": changed["prev_price"],
        "New price": changed["price"],
        "Old stock": changed["prev_available"].map(STOCK_TEXT),
        "New stock": changed["available"].map(STOCK_TEXT),
    })


def fmt_int(value) -> str:
    return "-" if pd.isna(value) else str(int(value))


def suggestion_for(row) -> tuple:
    units = None if pd.isna(row["units"]) else int(row["units"])
    quantity = None if pd.isna(row["quantity"]) else int(row["quantity"])
    return reorder_suggestion(quantity, units)


def own_store_view(df: pd.DataFrame) -> None:
    if df.empty:
        st.info("No data for your store yet. Run run_own_store.py first.")
        return

    changes = find_changes(df)
    latest = df.sort_values("captured_at").groupby("variant_id").tail(1).sort_values("label").copy()
    pairs = [suggestion_for(row) for _, row in latest.iterrows()]
    latest["days_left"] = [p[0] for p in pairs]
    latest["suggested"] = [p[1] for p in pairs]
    reorder = latest[latest["quantity"].notna() & (latest["quantity"] <= REORDER_THRESHOLD)]

    last_check = df["captured_at"].max()
    hours_old = (datetime.now(timezone.utc) - last_check.to_pydatetime()).total_seconds() / 3600
    if hours_old > STALE_HOURS:
        st.warning(
            f"The last successful check was {hours_old:.0f} hours ago. "
            "The daily run may have failed. Check the Actions tab on GitHub."
        )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Variants tracked", int(df["variant_id"].nunique()))
    col2.metric("Last check (PKT)", last_check.strftime("%d %b %Y, %H:%M"))
    col3.metric("Changes found", len(changes))
    col4.metric("Reorder warnings", len(reorder))

    st.subheader(f"Reorder list ({REORDER_THRESHOLD} units or fewer)")
    st.caption(
        f"Suggested order covers {LEAD_TIME_DAYS} days of lead time plus "
        f"{SAFETY_DAYS} days of safety stock, based on the last 30 days of sales."
    )
    if reorder.empty:
        st.write("No items are at or below the reorder threshold.")
    else:
        st.dataframe(pd.DataFrame({
            "Product / variant": reorder["label"],
            "Quantity left": reorder["quantity"].astype(int),
            "Units sold (30 days)": reorder["units"].map(fmt_int),
            "Days left": reorder["days_left"].map(lambda d: "-" if pd.isna(d) else str(d)),
            "Suggested order": reorder["suggested"].map(
                lambda s: "No sales yet" if pd.isna(s) else str(int(s))
            ),
            "Last checked": reorder["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
        }), hide_index=True)

    st.subheader("Recent changes")
    if changes.empty:
        st.write("No changes detected yet.")
    else:
        st.dataframe(changes, hide_index=True)

    st.subheader("Price history")
    selected = st.selectbox("Choose a product", sorted(df["label"].unique()), key="own_history")
    history = df[df["label"] == selected].set_index("captured_at")["price"]
    st.line_chart(history)

    st.subheader("Current status")
    st.dataframe(pd.DataFrame({
        "Product / variant": latest["label"],
        "Price": latest["price"],
        "Stock": latest["available"].map(STOCK_TEXT),
        "Quantity": latest["quantity"].map(lambda q: "Not tracked" if pd.isna(q) else str(int(q))),
        "Units sold (30 days)": latest["units"].map(fmt_int),
        "Last checked": latest["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
    }), hide_index=True)


def competitor_view(df: pd.DataFrame) -> None:
    if df.empty:
        st.info(
            "No competitor data yet. Add stores to competitors.txt, "
            "then run the Competitor price check on GitHub."
        )
        return

    summary = df.groupby("store_name").agg(
        variants=("variant_id", "nunique"),
        last_check=("captured_at", "max"),
    ).reset_index()
    st.subheader("Competitors tracked")
    st.dataframe(pd.DataFrame({
        "Competitor": summary["store_name"],
        "Variants tracked": summary["variants"],
        "Last check": summary["last_check"].dt.strftime("%d %b %Y, %H:%M"),
    }), hide_index=True)

    st.subheader("Recent competitor changes")
    changes = find_changes(df, label_col="full_label")
    if changes.empty:
        st.write("No competitor price or stock changes yet.")
    else:
        st.dataframe(changes, hide_index=True)

    st.subheader("Competitor price history")
    selected = st.selectbox(
        "Choose a competitor product", sorted(df["full_label"].unique()), key="comp_history"
    )
    history = df[df["full_label"] == selected].set_index("captured_at")["price"]
    st.line_chart(history)

    st.subheader("Competitor current status")
    latest = df.sort_values("captured_at").groupby("variant_id").tail(1).sort_values("full_label")
    st.dataframe(pd.DataFrame({
        "Competitor / product / variant": latest["full_label"],
        "Price": latest["price"],
        "Stock": latest["available"].map(STOCK_TEXT),
        "Last checked": latest["captured_at"].dt.strftime("%d %b %Y, %H:%M"),
    }), hide_index=True)


def main() -> None:
    st.title("RetailPilot: Price Intelligence")
    df = load_snapshots()
    if df.empty:
        st.info("No data yet. Run run_own_store.py first.")
        return

    own_tab, competitor_tab = st.tabs(["My store", "Competitors"])
    with own_tab:
        own_store_view(df[df["is_own"]])
    with competitor_tab:
        competitor_view(df[~df["is_own"]])


main()
