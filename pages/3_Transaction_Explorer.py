"""
ArthaLens — Transaction Explorer page.
Search, filter by date/category/merchant/payment/type.
Sort, view details, manual category correction, CSV export.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io

from src.utils.database import initialize_database, get_category_id, get_db_path
from src.categorization.manual_correction import (
    ensure_correction_schema, apply_manual_correction,
)
from src.utils.ui_helpers import (
    load_css, fmt_inr, COLORS, empty_state, render_section_header, render_page_header,
)

load_css()
render_page_header(
    "Transaction Explorer",
    "Search, filter, inspect, export, and recategorize transactions for the active profile.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    conn = initialize_database(str(_DB_PATH))
    ensure_correction_schema(conn)
    return conn

conn = _conn()
user_id = st.session_state.get("selected_user", "user_003")

# ── Filters ────────────────────────────────────────────────────────────────
with st.expander("Filters", expanded=True):
    fc1, fc2, fc3 = st.columns(3)
    with fc1:
        search_text = st.text_input("Search description", placeholder="e.g. NETFLIX, BLINKIT…")
    with fc2:
        # Date range
        try:
            dates = conn.execute(
                "SELECT MIN(transaction_date), MAX(transaction_date) FROM transactions WHERE user_id=?",
                (user_id,)
            ).fetchone()
            min_d = pd.to_datetime(dates[0]).date() if dates[0] else pd.Timestamp("2025-01-01").date()
            max_d = pd.to_datetime(dates[1]).date() if dates[1] else pd.Timestamp.today().date()
        except Exception:
            min_d = pd.Timestamp("2025-01-01").date()
            max_d = pd.Timestamp.today().date()
        date_from = st.date_input("From date", value=min_d, min_value=min_d, max_value=max_d)
        date_to   = st.date_input("To date",   value=max_d, min_value=min_d, max_value=max_d)
    with fc3:
        # Category filter
        cats = ["All"] + [r[0] for r in conn.execute(
            "SELECT DISTINCT COALESCE(c.name,'Other') FROM transactions t "
            "LEFT JOIN categories c ON t.category_id=c.category_id "
            "WHERE t.user_id=? ORDER BY 1", (user_id,)
        ).fetchall()]
        sel_cat = st.selectbox("Category", cats)

    fc4, fc5, fc6 = st.columns(3)
    with fc4:
        merch_filter = st.text_input("Merchant", placeholder="e.g. Swiggy…")
    with fc5:
        txn_type_opts = ["All", "debit", "credit"]
        sel_type = st.selectbox("Type", txn_type_opts)
    with fc6:
        pm_opts = ["All"] + [r[0] for r in conn.execute(
            "SELECT DISTINCT payment_method FROM transactions WHERE user_id=? AND payment_method IS NOT NULL ORDER BY 1",
            (user_id,)
        ).fetchall()]
        sel_pm = st.selectbox("Payment Method", pm_opts)

# ── Build query ────────────────────────────────────────────────────────────
sql = """
    SELECT t.transaction_id, t.transaction_date, t.description_raw,
           COALESCE(t.merchant_name,'') as merchant_name,
           COALESCE(c.name,'Other') as category,
           t.amount, t.transaction_type,
           COALESCE(t.payment_method,'') as payment_method,
           t.is_recurring, t.is_anomaly,
           COALESCE(t.is_manual_override,0) as is_manual_override
    FROM transactions t
    LEFT JOIN categories c ON t.category_id=c.category_id
    WHERE t.user_id=?
"""
params = [user_id]

if search_text:
    sql += " AND (t.description_raw LIKE ? OR t.merchant_name LIKE ?)"
    params += [f"%{search_text}%", f"%{search_text}%"]
if sel_cat != "All":
    sql += " AND COALESCE(c.name,'Other')=?"
    params.append(sel_cat)
if sel_type != "All":
    sql += " AND t.transaction_type=?"
    params.append(sel_type)
if sel_pm != "All":
    sql += " AND t.payment_method=?"
    params.append(sel_pm)
if merch_filter:
    sql += " AND t.merchant_name LIKE ?"
    params.append(f"%{merch_filter}%")
sql += " AND t.transaction_date BETWEEN ? AND ?"
params += [str(date_from), str(date_to)]
sql += " ORDER BY t.transaction_date DESC"

try:
    df = pd.read_sql_query(sql, conn, params=params)
except Exception as e:
    st.error(f"Query error: {e}")
    df = pd.DataFrame()

# ── Results summary ────────────────────────────────────────────────────────
if not df.empty:
    r1, r2, r3, r4 = st.columns(4)
    with r1:
        st.metric("Results", f"{len(df):,}")
    with r2:
        total_debit = df[df["transaction_type"]=="debit"]["amount"].sum()
        st.metric("Total Debits", fmt_inr(total_debit))
    with r3:
        total_credit = df[df["transaction_type"]=="credit"]["amount"].sum()
        st.metric("Total Credits", fmt_inr(total_credit))
    with r4:
        st.metric("Net", fmt_inr(total_credit - total_debit))
else:
    st.info("No transactions match your filters.")

# ── Display table ──────────────────────────────────────────────────────────
render_section_header("Transactions")
if not df.empty:
    display_df = df.copy()
    display_df["Amount"] = display_df.apply(
        lambda r: f"{'−' if r['transaction_type']=='debit' else '+'}{fmt_inr(r['amount'])}", axis=1
    )
    display_df["Flags"] = display_df.apply(
        lambda r:         ("Recurring · " if r["is_recurring"] else "") + ("Anomaly · " if r["is_anomaly"] else "") +
                  ("Edited" if r["is_manual_override"] else ""), axis=1
    )
    st.dataframe(
        display_df[[
            "transaction_date","description_raw","merchant_name",
            "category","payment_method","Amount","Flags"
        ]].rename(columns={
            "transaction_date":"Date","description_raw":"Description",
            "merchant_name":"Merchant","category":"Category",
            "payment_method":"Method","Amount":"Amount","Flags":"Flags"
        }),
        use_container_width=True, hide_index=True, height=380
    )

    # ── CSV Export ──────────────────────────────────────────────────────────
    render_section_header("Export")
    export_df = df[["transaction_date","description_raw","merchant_name",
                    "category","amount","transaction_type","payment_method"]].copy()
    csv_bytes = export_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download filtered transactions as CSV",
        data=csv_bytes,
        file_name=f"arthalens_{user_id}_transactions.csv",
        mime="text/csv",
    )

    # ── Manual Category Correction ──────────────────────────────────────────
    st.markdown("---")
    render_section_header("Manual Category Correction")
    st.caption("Change the category of a specific transaction. Corrections are saved permanently.")

    all_cats = [r[0] for r in conn.execute(
        "SELECT name FROM categories ORDER BY name"
    ).fetchall()]

    with st.form("correction_form"):
        txn_id_input = st.number_input("Transaction ID", min_value=1, step=1)
        new_cat = st.selectbox("New Category", all_cats)
        note_input = st.text_input("Note (optional)")
        submitted = st.form_submit_button("Apply Correction")

    if submitted:
        ok = apply_manual_correction(conn, int(txn_id_input), user_id, new_cat, note=note_input)
        if ok:
            st.success(f"Transaction {txn_id_input} re-categorized to '{new_cat}'.")
            st.cache_resource.clear()
            st.rerun()
        else:
            st.error("Could not apply correction. Check Transaction ID and ensure it belongs to the selected user.")
else:
    empty_state("No transactions match the current filters.")
