"""
ArthaLens — Recurring Payments page.
Detected subscriptions, monthly commitments, weekly payments.
Merchant name, typical amount, frequency, last/estimated next payment.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from datetime import date, timedelta

from src.utils.database import initialize_database, get_db_path
from src.detection.recurring import detect_recurring, get_recurring_from_db
from src.utils.ui_helpers import (
    load_css, fmt_inr, COLORS, empty_state, render_section_header, plotly_layout,
    render_page_header,
)

load_css()
render_page_header(
    "Recurring Payments",
    "Review detected subscriptions and regular bills, with typical amounts and estimated next dates.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()
user_id = st.session_state.get("selected_user", "user_003")

# ── Load from DB ────────────────────────────────────────────────────────────
recurring = get_recurring_from_db(conn, user_id)

# Option to re-run detection
col_btn, col_info = st.columns([1, 4])
with col_btn:
    if st.button("Re-detect Recurring"):
        with st.spinner("Detecting recurring payments…"):
            recurring = detect_recurring(conn, user_id)
        st.success(f"Detected {len(recurring)} recurring payment groups.")
        st.rerun()
with col_info:
    st.caption(
        "Recurring payments are detected using monthly-bucket analysis "
        "(≥3 distinct months with consistent amounts, CV ≤ 0.3) and "
        "weekly interval analysis (median interval 7–10 days)."
    )

if not recurring:
    empty_state("No recurring payments detected for this user.")
    st.stop()

# ── Summary KPIs ────────────────────────────────────────────────────────────
monthly_total = sum(r["median_amount"] for r in recurring if r.get("frequency") == "monthly")
weekly_total  = sum(r["median_amount"] * 4 for r in recurring if r.get("frequency") == "weekly")

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Recurring Groups", len(recurring))
with col2:
    st.metric("Est. Monthly Commitment", fmt_inr(monthly_total))
with col3:
    st.metric("Est. Weekly × 4", fmt_inr(weekly_total))

st.markdown("---")

# ── Recurring table ─────────────────────────────────────────────────────────
render_section_header("Detected Recurring Payments")

rec_df = pd.DataFrame(recurring)

def _estimate_next(last_date_str: str, freq: str) -> str:
    """Estimate next payment date — clearly labelled as estimate."""
    if not last_date_str:
        return "Unknown"
    try:
        last = pd.to_datetime(last_date_str).date()
        if freq == "monthly":
            # Add ~30 days
            nxt = last + timedelta(days=30)
        elif freq == "weekly":
            nxt = last + timedelta(days=7)
        else:
            return "Irregular"
        today = date.today()
        if nxt < today:
            # Advance until future
            while nxt < today:
                nxt += timedelta(days=30 if freq == "monthly" else 7)
        return f"~{nxt.strftime('%Y-%m-%d')} (est.)"
    except Exception:
        return "Unknown"

rec_df["next_expected"] = rec_df.apply(
    lambda r: _estimate_next(r.get("last_date",""), r.get("frequency","")), axis=1
)
rec_df["median_amount_fmt"] = rec_df["median_amount"].apply(fmt_inr)
rec_df["confidence"] = rec_df.apply(
    lambda r: "Confirmed" if r.get("occurrence_count", 0) >= 6 else "Likely",
    axis=1
)

display = rec_df[[
    "merchant_name","median_amount_fmt","frequency",
    "occurrence_count","last_date","next_expected","confidence"
]].rename(columns={
    "merchant_name":"Merchant","median_amount_fmt":"Typical Amount",
    "frequency":"Frequency","occurrence_count":"Occurrences",
    "last_date":"Last Payment","next_expected":"Next Expected (est.)",
    "confidence":"Status"
})

st.dataframe(display, use_container_width=True, hide_index=True)

st.caption(
    "**Next Expected dates are estimates only** based on median interval. "
    "Confirmed = ≥6 occurrences. Likely = 3–5 occurrences."
)

# ── Bar chart ────────────────────────────────────────────────────────────────
render_section_header("Recurring Amount by Merchant")
top_rec = rec_df.nlargest(12, "median_amount")
fig = go.Figure(go.Bar(
    x=top_rec["median_amount"],
    y=top_rec["merchant_name"],
    orientation="h",
    marker_color=[COLORS["teal"] if f == "monthly" else COLORS["warning"]
                  for f in top_rec["frequency"]],
    text=top_rec["median_amount_fmt"],
    textposition="outside",
))
plotly_layout(fig, height=360)
fig.update_layout(yaxis=dict(autorange="reversed"))
# Legend
fig.add_trace(go.Bar(x=[None], y=[None], name="Monthly", marker_color=COLORS["teal"]))
fig.add_trace(go.Bar(x=[None], y=[None], name="Weekly",  marker_color=COLORS["warning"]))
st.plotly_chart(fig, use_container_width=True)

# ── Detection notes ──────────────────────────────────────────────────────────
render_section_header("Detection Details")
with st.expander("View detection notes for each merchant"):
    for r in recurring:
        st.markdown(f"**{r['merchant_name']}** — {r.get('detection_note','')}")
