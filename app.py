"""
ArthaLens — Multi-User Financial Transaction Intelligence & Spending Analytics Platform

Entry point for the Streamlit application.
Run with: streamlit run app.py

Architecture
------------
app.py               — Entry point, page config, navigation
pages/               — Individual page modules (Streamlit multi-page)
src/analytics/       — Financial calculations (pure Python, no Streamlit)
src/detection/       — Recurring + anomaly detection
src/ingestion/       — CSV/XLSX loading + validation
src/cleaning/        — Merchant normalization + deduplication
src/categorization/  — Rule-based categorizer
src/utils/           — Database helpers + UI helpers
database/arthalens.db — Production SQLite database

Data Notice
-----------
Current data: synthetic/pseudonymous demo users (user_001, user_002, user_003).
No real personal financial data is included in this repository.
Users may upload their own CSV/XLSX statements via the Data Management page.
"""

import sys
import os
from pathlib import Path

import streamlit as st

# Ensure src/ is on the path regardless of working directory
_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.utils.database import initialize_database, get_connection, get_db_path
from src.utils.ui_helpers import render_sidebar_brand

# ---------------------------------------------------------------------------
# Page configuration — MUST be first Streamlit call
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ArthaLens",
    page_icon=str(_ROOT / "assets" / "arthalens.svg"),
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "Get Help": None,
        "Report a bug": None,
        "About": "ArthaLens — Financial Intelligence & Spending Analytics Platform",
    },
)

# ---------------------------------------------------------------------------
# Explicit navigation — required for Streamlit 1.36+ to show sidebar pages
# expanded=True ensures the page list is visible immediately without clicking
# ---------------------------------------------------------------------------
_PAGES_DIR = _ROOT / "pages"
pg = st.navigation(
    [
        st.Page(str(_PAGES_DIR / "1_Executive_Overview.py"),   title="Executive Overview"),
        st.Page(str(_PAGES_DIR / "2_Personal_Analytics.py"),   title="Personal Analytics"),
        st.Page(str(_PAGES_DIR / "3_Transaction_Explorer.py"), title="Transaction Explorer"),
        st.Page(str(_PAGES_DIR / "4_Recurring_Payments.py"),   title="Recurring Payments"),
        st.Page(str(_PAGES_DIR / "5_Anomaly_Insights.py"),     title="Anomaly Insights"),
        st.Page(str(_PAGES_DIR / "6_MultiUser_Insights.py"),   title="Multi-User Insights"),
        st.Page(str(_PAGES_DIR / "7_Data_Management.py"),      title="Data Management"),
    ],
    position="sidebar",
    expanded=True,
)

# ---------------------------------------------------------------------------
# Load CSS theme
# ---------------------------------------------------------------------------
_CSS_PATH = _ROOT / "assets" / "style.css"
if _CSS_PATH.exists():
    st.markdown(f"<style>{_CSS_PATH.read_text()}</style>", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Database initialization — ensure DB exists on startup
# ---------------------------------------------------------------------------
_DB_PATH = get_db_path()
_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

@st.cache_resource
def _get_db_connection():
    """Return a persistent SQLite connection (cached per session)."""
<<<<<<< HEAD
    conn = initialize_database(str(_DB_PATH), seed_from_demo=True)
    return conn

# Initialize connection early so all pages can import it
try:
    _conn = _get_db_connection()
except FileNotFoundError as exc:
    st.error(
        f"**ArthaLens database initialization error**\n\n{exc}\n\n"
        "If you cloned this repository, verify that `database/arthalens_demo.db` is present."
    )
    st.stop()
=======
    conn = initialize_database(str(_DB_PATH))
    return conn

# Initialize connection early so all pages can import it
_conn = _get_db_connection()
>>>>>>> origin/main

# ---------------------------------------------------------------------------
# Session state defaults
# ---------------------------------------------------------------------------
if "selected_user" not in st.session_state:
    st.session_state["selected_user"] = "user_003"  # Primary analytics user

if "db_path" not in st.session_state:
    st.session_state["db_path"] = str(_DB_PATH)

# ---------------------------------------------------------------------------
# Sidebar — Brand + Navigation
# ---------------------------------------------------------------------------
with st.sidebar:
    render_sidebar_brand()
    st.markdown("---")

    # Quick user selector in sidebar (affects Personal Analytics page)
    st.markdown(
        '<p style="font-size:11px;color:#9AA9BF;text-transform:uppercase;letter-spacing:0.1em;margin-bottom:4px;">Active Profile</p>',
        unsafe_allow_html=True,
    )

    # Get available users from DB
    try:
        users = [r[0] for r in _conn.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()]
    except Exception:
        users = ["user_001", "user_002", "user_003"]

    selected = st.selectbox(
        "Select user",
        options=users,
        index=users.index(st.session_state["selected_user"]) if st.session_state["selected_user"] in users else 0,
        key="active_profile_selector",
        label_visibility="collapsed",
    )
    st.session_state["selected_user"] = selected

    st.markdown(
        """
        <div style="
            background:rgba(79,140,255,0.08);
            border:1px solid rgba(79,140,255,0.2);
            border-radius:8px;
            padding:8px 12px;
            font-size:11px;
            color:#9AA9BF;
            text-align:center;
            margin-top:8px;
        ">
            Synthetic demo data only.<br>
            Upload your own data on<br><strong>Data Management</strong>.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("---")

    # DB status
    try:
        txn_count = _conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        st.markdown(
            f'<p style="font-size:11px;color:#9AA9BF;text-align:center;">{txn_count:,} transactions in DB</p>',
            unsafe_allow_html=True,
        )
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Run the selected page (required when using st.navigation)
# ---------------------------------------------------------------------------
pg.run()

# pg.run() above renders the selected page from st.navigation().
# No additional content is needed here — the first page (Executive Overview)
# is shown by default when the app loads.
