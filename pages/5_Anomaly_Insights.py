"""
ArthaLens — Anomaly Insights page.
Flagged transactions, detection method, statistical evidence,
explanation, review priority, acknowledge functionality.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

from src.utils.database import initialize_database, get_db_path
from src.detection.anomaly import detect_anomalies, get_anomalies_from_db
from src.utils.ui_helpers import (
    load_css, fmt_inr, COLORS, empty_state, render_section_header, plotly_layout,
    render_page_header,
)

load_css()
render_page_header(
    "Anomaly Insights",
    "Review statistically unusual transactions, understand why they were flagged, and acknowledge them.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()
user_id = st.session_state.get("selected_user", "user_003")

st.caption(
    "An anomaly is an **unusual transaction requiring review** — not proof of fraud. "
    "Detection uses IQR (primary) and Z-score (secondary) methods on expense transactions."
)

# ── Re-detect button ─────────────────────────────────────────────────────────
col_btn, col_info = st.columns([1, 4])
with col_btn:
    if st.button("Re-detect Anomalies"):
        with st.spinner("Running anomaly detection…"):
            results = detect_anomalies(conn, user_id)
        st.success(f"Detected {len(results)} anomalies.")
        st.rerun()

# ── Load from DB ─────────────────────────────────────────────────────────────
anomalies = get_anomalies_from_db(conn, user_id)

if not anomalies:
    empty_state("No anomalies detected for this user. The spending patterns look consistent.")
    st.stop()

anom_df = pd.DataFrame(anomalies)

# ── KPI summary ───────────────────────────────────────────────────────────────
high   = len(anom_df[anom_df["review_priority"]=="high"])
medium = len(anom_df[anom_df["review_priority"]=="medium"])
low    = len(anom_df[anom_df["review_priority"]=="low"])

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric("Total Flagged", len(anom_df))
with c2:
    st.metric("High Priority", high)
with c3:
    st.metric("Medium Priority", medium)
with c4:
    st.metric("Low Priority", low)

st.markdown("---")

# ── Filters ───────────────────────────────────────────────────────────────────
fl1, fl2, fl3 = st.columns(3)
with fl1:
    prio_filter = st.selectbox("Priority", ["All","high","medium","low"])
with fl2:
    method_filter = st.selectbox("Detection Method", ["All","IQR","Z-score"])
with fl3:
    if "category_name" in anom_df.columns:
        cat_opts = ["All"] + sorted(anom_df["category_name"].dropna().unique().tolist())
    else:
        cat_opts = ["All"]
    cat_filter = st.selectbox("Category", cat_opts)

filtered = anom_df.copy()
if prio_filter != "All":
    filtered = filtered[filtered["review_priority"] == prio_filter]
if method_filter != "All":
    filtered = filtered[filtered["detection_method"] == method_filter]
if cat_filter != "All" and "category_name" in filtered.columns:
    filtered = filtered[filtered["category_name"] == cat_filter]

# ── Table ─────────────────────────────────────────────────────────────────────
render_section_header(f"Flagged Transactions ({len(filtered)} shown)")
if not filtered.empty:
    display = filtered.copy()
    display["amount_fmt"] = display["amount"].apply(fmt_inr)
    display["priority_icon"] = display["review_priority"].map({
        "high":"High","medium":"Medium","low":"Low"
    }).fillna("")

    # Columns to display
    show_cols = ["transaction_date","description_raw","amount_fmt",
                 "category_name","detection_method","priority_icon"]
    col_rename = {
        "transaction_date":"Date","description_raw":"Description",
        "amount_fmt":"Amount","category_name":"Category",
        "detection_method":"Method","priority_icon":"Priority"
    }
    if "merchant_name" in display.columns:
        show_cols.insert(2, "merchant_name")
        col_rename["merchant_name"] = "Merchant"

    st.dataframe(
        display[show_cols].rename(columns=col_rename),
        use_container_width=True, hide_index=True, height=380
    )
else:
    empty_state("No anomalies match the current filters.")

# ── Detail view ───────────────────────────────────────────────────────────────
render_section_header("Transaction Detail")
if not filtered.empty:
    txn_ids = filtered["transaction_id"].tolist()
    sel_id = st.selectbox("Select Transaction ID for details", txn_ids)
    if sel_id:
        row = filtered[filtered["transaction_id"]==sel_id].iloc[0]
        st.markdown(f"""
**Date:** {row.get('transaction_date','')}  
**Description:** {row.get('description_raw','')}  
**Merchant:** {row.get('merchant_name','Unknown')}  
**Amount:** {fmt_inr(row['amount'])}  
**Category:** {row.get('category_name','')}  
**Detection Method:** `{row['detection_method']}`  
**Review Priority:** {row['review_priority'].upper()}  
**Statistical Evidence:** {row.get('detection_note','')}
        """)

        # Acknowledge button (marks is_anomaly=0 for user review)
        if st.button(f"Acknowledge — Mark as Reviewed (TXN #{sel_id})"):
            with conn:
                conn.execute(
                    "UPDATE transactions SET is_anomaly=0 WHERE transaction_id=? AND user_id=?",
                    (int(sel_id), user_id)
                )
                conn.execute(
                    "DELETE FROM anomaly_results WHERE transaction_id=? AND user_id=?",
                    (int(sel_id), user_id)
                )
            st.success("Transaction acknowledged and removed from anomaly list.")
            st.cache_resource.clear()
            st.rerun()

# ── Chart: Amount distribution of anomalies ───────────────────────────────────
render_section_header("Anomaly Amount Distribution")
if not filtered.empty:
    fig = go.Figure(go.Histogram(
        x=filtered["amount"],
        nbinsx=20,
        marker_color=COLORS["negative"],
        opacity=0.8,
    ))
    plotly_layout(fig, height=240)
    fig.update_layout(
        xaxis_title="Amount (₹)",
        yaxis_title="Count",
    )
    st.plotly_chart(fig, use_container_width=True)

# ── Anomalies by category ─────────────────────────────────────────────────────
if "category_name" in filtered.columns and not filtered.empty:
    render_section_header("Anomalies by Category")
    cat_counts = filtered.groupby("category_name").agg(
        count=("transaction_id","count"),
        total_amount=("amount","sum")
    ).reset_index().sort_values("total_amount", ascending=False)

    fig2 = go.Figure(go.Bar(
        x=cat_counts["category_name"],
        y=cat_counts["total_amount"],
        marker_color=COLORS["warning"],
        text=cat_counts["total_amount"].apply(fmt_inr),
        textposition="outside",
    ))
    plotly_layout(fig2, height=280)
    fig2.update_layout(xaxis_tickangle=-30)
    st.plotly_chart(fig2, use_container_width=True)
