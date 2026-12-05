"""
ArthaLens — Personal Analytics page.
Per-user monthly spending, income trends, category breakdown, merchant analysis,
payment methods, MoM comparisons.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd

from src.utils.database import initialize_database, get_db_path
from src.analytics.financial import (
    financial_overview, monthly_summary, category_spending,
    top_merchants, payment_method_distribution,
    income_breakdown, month_over_month_change, cash_flow_summary,
)
from src.utils.ui_helpers import (
    load_css, fmt_inr, fmt_pct, plotly_layout, monthly_bar_chart,
    category_pie_chart, line_trend_chart, COLORS, empty_state,
    render_section_header, render_page_header,
)

load_css()
render_page_header(
    "Personal Analytics",
    "Explore your cash flow, category mix, merchant activity, and month-to-month changes.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()
user_id = st.session_state.get("selected_user", "user_003")

# ── KPIs ──────────────────────────────────────────────────────────────────
ov = financial_overview(conn, user_id)
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Income", fmt_inr(ov["total_income"]))
with col2:
    st.metric("Expenses", fmt_inr(ov["total_expenses"]))
with col3:
    st.metric("Net Savings", fmt_inr(ov["net_savings"]))
with col4:
    st.metric("Savings Rate", fmt_pct(ov["savings_rate"]))

st.info(
    f"Data range: **{ov.get('date_range_start','?')}** to **{ov.get('date_range_end','?')}** · "
    f"Transfers excluded: **{fmt_inr(ov.get('transfer_total',0))}**",
    icon=None
)

st.markdown("---")

# ── Monthly Trends ─────────────────────────────────────────────────────────
render_section_header("Monthly Income vs Expenses")
ms = monthly_summary(conn, user_id)
if not ms.empty:
    fig = monthly_bar_chart(ms, "month", "income", "expenses")
    fig.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig, use_container_width=True)

    # Net savings trend
    render_section_header("Monthly Net Savings")
    fig2 = go.Figure(go.Bar(
        x=ms["month"],
        y=ms["net_savings"],
        marker_color=[COLORS["positive"] if v >= 0 else COLORS["negative"] for v in ms["net_savings"]],
        hovertemplate="<b>%{x}</b><br>Net: ₹%{y:,.0f}<extra></extra>",
    ))
    plotly_layout(fig2, height=280)
    fig2.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig2, use_container_width=True)
else:
    empty_state("No monthly data available")

# ── Category + Merchant ────────────────────────────────────────────────────
col_l, col_r = st.columns(2)

with col_l:
    render_section_header("Spending by Category")
    cat_df = category_spending(conn, user_id)
    if not cat_df.empty:
        fig3 = category_pie_chart(list(cat_df["category_name"]), list(cat_df["total_amount"]))
        st.plotly_chart(fig3, use_container_width=True)
        # Table
        cat_df["total_amount"] = cat_df["total_amount"].apply(fmt_inr)
        cat_df["pct_of_total"] = cat_df["pct_of_total"].apply(lambda x: f"{x:.1f}%")
        st.dataframe(
            cat_df[["category_name","total_amount","pct_of_total","transaction_count"]].rename(columns={
                "category_name":"Category","total_amount":"Total","pct_of_total":"Share","transaction_count":"Txns"
            }),
            use_container_width=True, hide_index=True
        )
    else:
        empty_state("No category data")

with col_r:
    render_section_header("Top Merchants")
    merch_df = top_merchants(conn, user_id, n=12)
    if not merch_df.empty:
        fig4 = go.Figure(go.Bar(
            x=merch_df["total_amount"],
            y=merch_df["merchant_name"],
            orientation="h",
            marker_color=COLORS["teal"],
            text=[fmt_inr(v) for v in merch_df["total_amount"]],
            textposition="outside",
        ))
        plotly_layout(fig4, height=400)
        fig4.update_layout(yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig4, use_container_width=True)
    else:
        empty_state("No merchant data")

# ── Payment Methods ────────────────────────────────────────────────────────
render_section_header("Payment Method Distribution")
pm_df = payment_method_distribution(conn, user_id)
if not pm_df.empty:
    fig5 = go.Figure(go.Bar(
        x=pm_df["payment_method"],
        y=pm_df["transaction_count"],
        marker_color=COLORS["accent"],
        text=pm_df["pct_count"].apply(lambda x: f"{x:.1f}%"),
        textposition="outside",
    ))
    plotly_layout(fig5, height=260)
    st.plotly_chart(fig5, use_container_width=True)

# ── MoM Change ─────────────────────────────────────────────────────────────
render_section_header("Month-over-Month Expense Change")
mom = month_over_month_change(conn, user_id)
if not mom.empty and len(mom) > 1:
    fig6 = go.Figure(go.Scatter(
        x=mom["month"],
        y=mom["mom_change_pct"],
        mode="lines+markers",
        line=dict(color=COLORS["warning"], width=2),
        marker=dict(size=6),
        fill="tozeroy",
        fillcolor="rgba(245,185,66,0.1)",
        hovertemplate="<b>%{x}</b><br>Change: %{y:.1f}%<extra></extra>",
    ))
    fig6.add_hline(y=0, line_color=COLORS["border"], line_dash="dash")
    plotly_layout(fig6, height=260)
    fig6.update_layout(xaxis_tickangle=-45)
    st.plotly_chart(fig6, use_container_width=True)
else:
    st.caption("Not enough months of data for MoM comparison.")

# ── Income Breakdown ───────────────────────────────────────────────────────
render_section_header("Income Breakdown")
inc_df = income_breakdown(conn, user_id)
if not inc_df.empty:
    for _, row in inc_df.iterrows():
        pct = row["total_amount"] / ov["total_income"] * 100 if ov["total_income"] else 0
        st.markdown(
            f"**{row['category_name']}** — {fmt_inr(row['total_amount'])} "
            f"({pct:.1f}% of total income, {row['transaction_count']} transactions)"
        )
