"""
ArthaLens — Multi-User Insights page.
Per-user financial summaries, spending comparisons, category comparisons,
recurring/anomaly comparisons. Enforces user-level data isolation.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

from src.utils.database import initialize_database, get_db_path
from src.analytics.financial import financial_overview, monthly_summary
from src.analytics.multiuser import (
    all_users_overview, aggregate_category_spending,
    aggregate_monthly_spending, user_category_comparison,
)
from src.utils.ui_helpers import (
    load_css, fmt_inr, fmt_pct, plotly_layout, monthly_bar_chart,
    COLORS, CATEGORY_COLORS, empty_state, render_section_header, render_page_header,
)

load_css()
render_page_header(
    "Multi-User Insights",
    "Compare anonymized financial summaries and spending patterns across available profiles.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()

st.info(
<<<<<<< HEAD
    "Synthetic demo profiles and real account profiles are labeled and aggregated separately. "
    "Personal transaction descriptions are not shown in aggregate views.",
=======
    "All users shown are **synthetic demo profiles**. "
    "Personal transaction descriptions are not shown in aggregate views to protect privacy.",
>>>>>>> origin/main
    icon=None
)

# ── All-users summary table ───────────────────────────────────────────────────
render_section_header("User Financial Summaries")
users_df = all_users_overview(conn)
if not users_df.empty:
    display_users = users_df.copy()
    display_users["total_income"]   = display_users["total_income"].apply(fmt_inr)
    display_users["total_expenses"] = display_users["total_expenses"].apply(fmt_inr)
    display_users["net_savings"]    = display_users["net_savings"].apply(fmt_inr)
<<<<<<< HEAD
    display_users["data_type"] = display_users["is_synthetic"].map(
        {True: "Synthetic demo", False: "Real account"}
    )
    st.dataframe(
        display_users[["user_label","data_type","total_income","total_expenses","net_savings","tx_count"]].rename(columns={
            "user_label":"Profile","data_type":"Data Type","total_income":"Total Income",
=======
    st.dataframe(
        display_users[["user_label","total_income","total_expenses","net_savings","tx_count"]].rename(columns={
            "user_label":"Profile","total_income":"Total Income",
>>>>>>> origin/main
            "total_expenses":"Total Expenses","net_savings":"Net Savings","tx_count":"Transactions"
        }),
        use_container_width=True, hide_index=True
    )
else:
    empty_state("No user data")

# ── KPI Comparison bar charts ─────────────────────────────────────────────────
render_section_header("Income vs Expenses Comparison")
raw_users = all_users_overview(conn)
if not raw_users.empty:
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Income",
        x=raw_users["user_label"],
        y=raw_users["total_income"],
        marker_color=COLORS["positive"],
        text=raw_users["total_income"].apply(fmt_inr),
        textposition="outside",
    ))
    fig.add_trace(go.Bar(
        name="Expenses",
        x=raw_users["user_label"],
        y=raw_users["total_expenses"],
        marker_color=COLORS["negative"],
        text=raw_users["total_expenses"].apply(fmt_inr),
        textposition="outside",
    ))
    fig.update_layout(barmode="group")
    plotly_layout(fig, height=320)
    st.plotly_chart(fig, use_container_width=True)

st.markdown("---")

# ── Aggregate monthly spending ────────────────────────────────────────────────
<<<<<<< HEAD
render_section_header("Aggregate Monthly Spending (Synthetic and Real Kept Separate)")
agg_monthly = aggregate_monthly_spending(conn)
if not agg_monthly.empty:
    fig2 = go.Figure()
    for is_synthetic, group in agg_monthly.groupby("is_synthetic"):
        label = "Synthetic demo" if is_synthetic else "Real account"
        dash = "dot" if is_synthetic else "solid"
        fig2.add_trace(go.Scatter(
            x=group["month"], y=group["total_expenses"],
            name=f"{label} expenses", mode="lines+markers",
            line=dict(color=COLORS["negative"], width=2, dash=dash),
        ))
        fig2.add_trace(go.Scatter(
            x=group["month"], y=group["total_income"],
            name=f"{label} income", mode="lines+markers",
            line=dict(color=COLORS["positive"], width=2, dash=dash),
        ))
=======
render_section_header("Aggregate Monthly Spending (All Users)")
agg_monthly = aggregate_monthly_spending(conn)
if not agg_monthly.empty:
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=agg_monthly["month"],
        y=agg_monthly["total_expenses"],
        name="Total Expenses",
        mode="lines+markers",
        line=dict(color=COLORS["negative"], width=2),
        fill="tozeroy",
        fillcolor="rgba(240,100,100,0.1)",
    ))
    fig2.add_trace(go.Scatter(
        x=agg_monthly["month"],
        y=agg_monthly["total_income"],
        name="Total Income",
        mode="lines+markers",
        line=dict(color=COLORS["positive"], width=2),
    ))
>>>>>>> origin/main
    plotly_layout(fig2, height=320)
    fig2.update_layout(xaxis_tickangle=-30)
    st.plotly_chart(fig2, use_container_width=True)

# ── Category comparison ───────────────────────────────────────────────────────
render_section_header("Category Spending Comparison by User")
cat_comp = user_category_comparison(conn)
if not cat_comp.empty:
    # Stacked bar chart: category on x-axis, user columns stacked
    user_cols = [c for c in cat_comp.columns if c != "category_name"]
    # Only top 10 categories by total
    cat_comp["_total"] = cat_comp[user_cols].sum(axis=1)
    top_cats = cat_comp.nlargest(10, "_total")

    fig3 = go.Figure()
    user_colors = [COLORS["accent"], COLORS["teal"], COLORS["warning"]]
    for i, ucol in enumerate(user_cols):
        fig3.add_trace(go.Bar(
            name=ucol,
            x=top_cats["category_name"],
            y=top_cats[ucol],
            marker_color=user_colors[i % len(user_colors)],
        ))
    fig3.update_layout(barmode="group")
    plotly_layout(fig3, height=360)
    fig3.update_layout(xaxis_tickangle=-30)
    st.plotly_chart(fig3, use_container_width=True)
else:
    empty_state("Not enough data for category comparison")

# ── Aggregate category spending ───────────────────────────────────────────────
<<<<<<< HEAD
render_section_header("Aggregate Category Totals (Synthetic and Real Kept Separate)")
=======
render_section_header("Aggregate Category Totals (All Users Combined)")
>>>>>>> origin/main
agg_cat = aggregate_category_spending(conn)
if not agg_cat.empty:
    agg_cat = agg_cat.sort_values("total_amount", ascending=False)
    agg_cat["total_amount_fmt"] = agg_cat["total_amount"].apply(fmt_inr)
<<<<<<< HEAD
    agg_cat["data_type"] = agg_cat["is_synthetic"].map(
        {1: "Synthetic demo", 0: "Real account"}
    )
    st.dataframe(
        agg_cat[["data_type","category_name","total_amount_fmt","transaction_count","user_count"]].rename(columns={
            "data_type":"Data Type","category_name":"Category","total_amount_fmt":"Total Amount",
=======
    st.dataframe(
        agg_cat[["category_name","total_amount_fmt","transaction_count","user_count"]].rename(columns={
            "category_name":"Category","total_amount_fmt":"Total Amount",
>>>>>>> origin/main
            "transaction_count":"Transactions","user_count":"Users"
        }),
        use_container_width=True, hide_index=True
    )

# ── Recurring + Anomaly summaries ─────────────────────────────────────────────
st.markdown("---")
render_section_header("Recurring & Anomaly Summary per User")
try:
<<<<<<< HEAD
    users = conn.execute("SELECT user_id, is_synthetic FROM users ORDER BY user_id").fetchall()
    summary_rows = []
    label_counts = {0: 0, 1: 0}
    for user in users:
        uid = user["user_id"]
        is_synthetic = int(user["is_synthetic"])
        label_counts[is_synthetic] += 1
        label_prefix = "Synthetic" if is_synthetic else "Real"
        label = f"{label_prefix} User {chr(65 + label_counts[is_synthetic] - 1)}"
=======
    users = [r[0] for r in conn.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()]
    summary_rows = []
    for i, uid in enumerate(users):
        label = f"User {chr(65+i)}"
>>>>>>> origin/main
        rec_count = conn.execute(
            "SELECT COUNT(*) FROM recurring_payments WHERE user_id=?", (uid,)
        ).fetchone()[0]
        anom_count = conn.execute(
            "SELECT COUNT(*) FROM anomaly_results WHERE user_id=?", (uid,)
        ).fetchone()[0]
        txn_count = conn.execute(
            "SELECT COUNT(*) FROM transactions WHERE user_id=?", (uid,)
        ).fetchone()[0]
        summary_rows.append({
            "Profile": label,
<<<<<<< HEAD
            "Data Type": "Synthetic demo" if is_synthetic else "Real account",
=======
>>>>>>> origin/main
            "Transactions": txn_count,
            "Recurring Groups": rec_count,
            "Anomalies Flagged": anom_count,
            "Anomaly Rate": f"{anom_count/txn_count*100:.1f}%" if txn_count else "0%",
        })
    if summary_rows:
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)
except Exception as e:
    st.error(f"Could not load summary: {e}")
