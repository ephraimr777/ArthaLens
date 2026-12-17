"""
ArthaLens — Executive Overview page.
Displays: income, expenses, net savings, savings rate, monthly trends,
category breakdown, top merchants, recent transactions, recurring summary,
anomaly alerts.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd

from src.utils.database import initialize_database, get_db_path
from src.analytics.financial import (
    financial_overview, monthly_summary, category_spending,
    top_merchants, payment_method_distribution,
)
from src.utils.ui_helpers import (
    load_css, fmt_inr, fmt_pct, plotly_layout, monthly_bar_chart,
    category_pie_chart, COLORS, CATEGORY_COLORS, empty_state, render_section_header,
    render_page_header,
)

load_css()
render_page_header(
    "Executive Overview",
    "A clear view of income, spending, savings, and the activity that needs your attention.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()

# User from session state
user_id = st.session_state.get("selected_user", "user_003")

# ── KPI Row ────────────────────────────────────────────────────────────────
ov = financial_overview(conn, user_id)

anomaly_count = conn.execute(
    "SELECT COUNT(*) FROM anomaly_results WHERE user_id=?", (user_id,)
).fetchone()[0]

col1, col2, col3, col4, col5, col6 = st.columns(6)
with col1:
    st.metric("Total Income", fmt_inr(ov["total_income"]))
with col2:
    st.metric("Total Expenses", fmt_inr(ov["total_expenses"]))
with col3:
    delta_color = "normal" if ov["net_savings"] >= 0 else "inverse"
    st.metric("Net Savings", fmt_inr(ov["net_savings"]))
with col4:
    st.metric("Savings Rate", fmt_pct(ov["savings_rate"]))
with col5:
    st.metric("Transactions", f"{ov['transaction_count']:,}")
with col6:
    st.metric("Anomalies", f"{anomaly_count:,}")

st.markdown("---")

# ── Monthly Trend + Category Breakdown ────────────────────────────────────
col_left, col_right = st.columns([3, 2])

with col_left:
    render_section_header("Monthly Income vs Expenses")
    ms = monthly_summary(conn, user_id)
    if not ms.empty:
        fig = monthly_bar_chart(ms, "month", "income", "expenses")
        fig.update_layout(xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)
    else:
        empty_state("No monthly data available")

with col_right:
    render_section_header("Spending by Category")
    cat_df = category_spending(conn, user_id)
    if not cat_df.empty:
        fig2 = category_pie_chart(
            list(cat_df["category_name"]),
            list(cat_df["total_amount"]),
        )
        st.plotly_chart(fig2, use_container_width=True)
    else:
        empty_state("No category data")

# ── Top Merchants + Payment Methods ───────────────────────────────────────
col_m, col_p = st.columns(2)

with col_m:
    render_section_header("Top 10 Merchants")
    merchants_df = top_merchants(conn, user_id, n=10)
    if not merchants_df.empty:
        fig3 = go.Figure(go.Bar(
            x=merchants_df["total_amount"],
            y=merchants_df["merchant_name"],
            orientation="h",
            marker_color=COLORS["accent"],
            text=[fmt_inr(v) for v in merchants_df["total_amount"]],
            textposition="outside",
        ))
        plotly_layout(fig3, height=320)
        fig3.update_layout(yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig3, use_container_width=True)
    else:
        empty_state("No merchant data")

with col_p:
    render_section_header("Payment Method Distribution")
    pm_df = payment_method_distribution(conn, user_id)
    if not pm_df.empty:
        fig4 = go.Figure(go.Pie(
            labels=pm_df["payment_method"],
            values=pm_df["transaction_count"],
            hole=0.4,
            marker=dict(colors=[COLORS["accent"], COLORS["teal"], COLORS["warning"],
                                 COLORS["positive"], COLORS["negative"], "#9B72CF"]),
        ))
        plotly_layout(fig4, height=320)
        st.plotly_chart(fig4, use_container_width=True)
    else:
        empty_state("No payment data")

# ── Recent Transactions ────────────────────────────────────────────────────
render_section_header("Recent Transactions")
try:
    recent = pd.read_sql_query(
        """SELECT t.transaction_date, t.description_raw, t.merchant_name,
                  COALESCE(c.name,'?') as category, t.amount, t.transaction_type
           FROM transactions t
           LEFT JOIN categories c ON t.category_id=c.category_id
           WHERE t.user_id=?
           ORDER BY t.transaction_date DESC LIMIT 10""",
        conn, params=(user_id,)
    )
    if not recent.empty:
        recent["amount_display"] = recent.apply(
            lambda r: f"{'−' if r['transaction_type']=='debit' else '+'}{fmt_inr(r['amount'])}", axis=1
        )
        st.dataframe(
            recent[["transaction_date", "description_raw", "merchant_name", "category", "amount_display"]].rename(columns={
                "transaction_date": "Date", "description_raw": "Description",
                "merchant_name": "Merchant", "category": "Category",
                "amount_display": "Amount"
            }),
            use_container_width=True, hide_index=True
        )
    else:
        empty_state("No transactions")
except Exception as e:
    st.error(f"Could not load transactions: {e}")

# ── Anomaly Alerts ────────────────────────────────────────────────────────
render_section_header("Anomaly Alerts (High Priority)")
try:
    anom_df = pd.read_sql_query(
        """SELECT t.transaction_date, t.description_raw, t.amount,
                  COALESCE(c.name,'?') as category,
                  ar.detection_method, ar.review_priority, ar.detection_note
           FROM anomaly_results ar
           JOIN transactions t ON ar.transaction_id=t.transaction_id
           LEFT JOIN categories c ON t.category_id=c.category_id
           WHERE ar.user_id=? AND ar.review_priority='high'
           ORDER BY t.amount DESC LIMIT 5""",
        conn, params=(user_id,)
    )
    if not anom_df.empty:
        for _, row in anom_df.iterrows():
            st.warning(
                f"**{row['transaction_date']}** — {row['description_raw']} | "
                f"{fmt_inr(row['amount'])} | {row['category']} | "
                f"{row['detection_method']}"
            )
    else:
        st.success("No high-priority anomalies detected.")
except Exception as e:
    st.error(f"Could not load anomalies: {e}")

# ── Recurring Summary ─────────────────────────────────────────────────────
render_section_header("Recurring Payments Summary")
try:
    rec_df = pd.read_sql_query(
        "SELECT merchant_name, median_amount, frequency, occurrence_count, last_date "
        "FROM recurring_payments WHERE user_id=? ORDER BY median_amount DESC LIMIT 6",
        conn, params=(user_id,)
    )
    if not rec_df.empty:
        cols = st.columns(3)
        for i, (_, row) in enumerate(rec_df.iterrows()):
            with cols[i % 3]:
                st.markdown(
                    f"""<div class="kpi-card">
<div class="kpi-label">{row['merchant_name']}</div>
<div class="kpi-value kpi-warning">{fmt_inr(row['median_amount'])}</div>
<div class="kpi-sub">{row['frequency']} · {row['occurrence_count']}x</div>
</div>""", unsafe_allow_html=True
                )
    else:
        empty_state("No recurring payments detected")
except Exception as e:
    st.error(f"Could not load recurring payments: {e}")
