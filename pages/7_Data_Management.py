"""
ArthaLens — Data Management page.
CSV/XLSX upload, format detection, preview, validation report,
duplicate summary, import history, sample dataset loading, export.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
import pandas as pd
import io

from src.utils.database import initialize_database, get_db_path
from src.ingestion.pipeline import ingest_file, ingest_sample_dataset, ImportResult
from src.ingestion.loader import load_file, LoadError, UnsupportedFormatError
from src.ingestion.column_mapper import detect_format, build_column_mapping, validate_mapping
from src.ingestion.validator import validate_rows, validation_report
from src.categorization.categorizer import apply_categories_to_db
from src.detection.recurring import detect_recurring
from src.detection.anomaly import detect_anomalies
from src.utils.ui_helpers import (
    load_css, fmt_inr, COLORS, empty_state, render_section_header, render_page_header,
)

load_css()
render_page_header(
    "Data Management",
    "Import and validate statements, review import history, load demo data, or manage existing records.",
)

_ROOT = Path(__file__).parent.parent
_DB_PATH = get_db_path()

@st.cache_resource
def _conn():
    return initialize_database(str(_DB_PATH))

conn = _conn()
user_id = st.session_state.get("selected_user", "user_003")

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab_upload, tab_sample, tab_history, tab_delete = st.tabs([
    "Upload File",
    "Load Sample Data",
    "Import History",
    "Delete Upload Data",
])

# ==============================================================================
# TAB 1: UPLOAD FILE
# ==============================================================================
with tab_upload:
    st.subheader("Upload CSV or XLSX Bank Statement")
    st.caption(
        "Supported formats: Bank A (Date/Description/Debit/Credit/Balance), "
        "Bank B (Txn Date/Narration/Withdrawal Amt/Deposit Amt), "
        "Bank C (non-standard header + Amount/Dr/Cr), or any generic CSV."
    )

    uploaded_file = st.file_uploader(
        "Choose a CSV or XLSX file",
        type=["csv", "xlsx", "xls"],
        help="Max 50 MB. Must contain at least Date and Amount columns.",
    )

    _MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB hard limit (BUG-009 fix)

    if uploaded_file is not None:
        file_bytes = uploaded_file.read()
        file_name  = uploaded_file.name

        # ── File size enforcement (BUG-009) ────────────────────────────────
        if len(file_bytes) > _MAX_UPLOAD_BYTES:
            size_mb = len(file_bytes) / (1024 * 1024)
            st.error(
                f"File is too large ({size_mb:.1f} MB). "
                f"Maximum allowed size is 50 MB. "
                f"Please split the file into smaller batches and re-upload."
            )
            st.stop()

        # ── File extension validation ───────────────────────────────────────
        _ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
        if _ext not in {"csv", "xlsx", "xls"}:
            st.error(
                f"Unsupported file type '.{_ext}'. "
                f"Only CSV (.csv) and Excel (.xlsx, .xls) files are accepted."
            )
            st.stop()

        # ── Preview ────────────────────────────────────────────────────────
        try:
            df_preview, fmt = load_file(file_bytes, file_name=file_name)
            st.success(f"File loaded: **{file_name}** — {len(df_preview)} rows, detected format: **{fmt}**")

            # Show column mapping
            mapping = build_column_mapping(list(df_preview.columns), fmt)
            mapping_errors = validate_mapping(mapping, fmt)

            with st.expander("Column Mapping"):
                for canonical, actual in mapping.items():
                    st.write(f"**{canonical}** → `{actual}`")
                if mapping_errors:
                    for err in mapping_errors:
                        st.error(err)

            # Show preview rows
            with st.expander("Preview (first 10 rows)"):
                st.dataframe(df_preview.head(10), use_container_width=True)

            # Validation preview
            if not mapping_errors:
                valid_rows, invalid_rows = validate_rows(df_preview, mapping, user_id=user_id)
                col_v1, col_v2 = st.columns(2)
                with col_v1:
                    st.metric("Valid rows", len(valid_rows))
                with col_v2:
                    st.metric("Invalid rows", len(invalid_rows))

                if invalid_rows:
                    with st.expander("Validation issues"):
                        st.text(validation_report(invalid_rows))

        except (LoadError, UnsupportedFormatError) as e:
            st.error(f"Cannot load file: {e}")
            st.stop()
        except Exception as e:
            st.error(f"Unexpected error loading file: {e}")
            st.stop()

        # ── Import button ────────────────────────────────────────────────
        st.markdown("---")
        col_import, col_cancel = st.columns(2)
        with col_import:
            do_import = st.button("Import Transactions", type="primary")

        if do_import:
            with st.spinner("Importing…"):
                try:
                    result: ImportResult = ingest_file(
                        source=file_bytes,
                        user_id=user_id,
                        file_name=file_name,
                        db_conn=conn,
                        source_type="xlsx" if _ext in ("xlsx", "xls") else "csv",
                        is_synthetic=0,
                    )

                    if result.success:
                        # Auto-categorize and detect
                        apply_categories_to_db(conn, user_id)
                        detect_recurring(conn, user_id)
                        detect_anomalies(conn, user_id)

                        st.success(
                            f"Import complete! "
                            f"Inserted: **{result.inserted_rows}** · "
                            f"Duplicates: **{result.duplicate_rows}** · "
                            f"Invalid: **{result.invalid_rows}**"
                        )
                        st.cache_resource.clear()
                    else:
                        st.error(f"Import failed: {'; '.join(result.errors)}")
                        if result.invalid_details:
                            with st.expander("Invalid row details"):
                                st.text(validation_report(result.invalid_details))
                except Exception as e:
                    st.error(f"Import error: {e}")

# ==============================================================================
# TAB 2: LOAD SAMPLE DATA
# ==============================================================================
with tab_sample:
    st.subheader("Load Sample Datasets")
    st.info(
        "The sample datasets are **synthetic/anonymized** Indian bank transaction data "
        "from the abhiminav/personal-finance-intelligence repository. "
        "They cover Oct 2025 – Sep 2026 for 3 demo users.",
        icon=None
    )

    sample_files = {
        "bank_a_user_001.csv": ("user_001", "Bank A format — 471 transactions"),
        "bank_b_user_001.csv": ("user_002", "Bank B format — 471 transactions"),
        "synthetic_12_month_statement.csv": ("user_003", "12-month synthetic — 2,393 transactions"),
    }

    for fname, (uid, desc) in sample_files.items():
        fpath = _ROOT / "data" / "sample" / fname
        col1, col2 = st.columns([3, 1])
        with col1:
            st.markdown(f"**{fname}** — {desc}")
        with col2:
            if fpath.exists():
                btn_key = f"load_{fname}"
                if st.button(f"Load ({uid})", key=btn_key):
                    with st.spinner(f"Loading {fname}…"):
                        result = ingest_file(
                            source=fpath,
                            user_id=uid,
                            file_name=fname,
                            db_conn=conn,
                            source_type="sample",
                            is_synthetic=1,
                        )
                    if result.success:
                        apply_categories_to_db(conn, uid)
                        detect_recurring(conn, uid)
                        detect_anomalies(conn, uid)
                        st.success(
                            f"{fname}: inserted {result.inserted_rows}, "
                            f"duplicates {result.duplicate_rows}"
                        )
                        st.cache_resource.clear()
                    else:
                        st.error(f"Failed: {'; '.join(result.errors)}")
            else:
                st.warning("File not found in data/sample/")

    st.markdown("---")
    if st.button("Load ALL 3 sample datasets at once"):
        with st.spinner("Loading all sample datasets…"):
            results = ingest_sample_dataset(db_conn=conn, db_path=_DB_PATH)
            for r in results:
                if r.success:
                    apply_categories_to_db(conn, r.user_id)
                    detect_recurring(conn, r.user_id)
                    detect_anomalies(conn, r.user_id)
        for r in results:
            if r.success:
                st.success(f"{r.source_file_name}: +{r.inserted_rows} ({r.duplicate_rows} dupes)")
            else:
                st.error(f"{r.source_file_name}: {r.errors}")
        st.cache_resource.clear()

# ==============================================================================
# TAB 3: IMPORT HISTORY
# ==============================================================================
with tab_history:
    st.subheader("Import History")
    try:
        history_df = pd.read_sql_query(
            """SELECT ub.batch_id, ub.user_id, ds.name as file_name,
                      ds.format_name, ub.total_rows, ub.valid_rows,
                      ub.duplicate_rows, ub.invalid_rows, ub.imported_at
               FROM upload_batches ub
               JOIN data_sources ds ON ub.source_id=ds.source_id
               ORDER BY ub.imported_at DESC""",
            conn
        )
        if not history_df.empty:
            st.dataframe(history_df, use_container_width=True, hide_index=True)
            st.caption(f"Total import batches: {len(history_df)}")
        else:
            empty_state("No imports have been performed yet.")
    except Exception as e:
        st.error(f"Could not load history: {e}")

    # ── Database info ────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("Database Information")
    try:
        users_info = pd.read_sql_query(
            """SELECT u.user_id, u.is_synthetic,
                      COUNT(t.transaction_id) as transactions,
                      COALESCE(MIN(t.transaction_date),'—') as earliest,
                      COALESCE(MAX(t.transaction_date),'—') as latest
               FROM users u
               LEFT JOIN transactions t ON u.user_id=t.user_id
               GROUP BY u.user_id""",
            conn
        )
        if not users_info.empty:
            users_info["Type"] = users_info["is_synthetic"].map({1:"Synthetic",0:"Real"})
            st.dataframe(
                users_info[["user_id","Type","transactions","earliest","latest"]].rename(columns={
                    "user_id":"User ID","transactions":"Transactions",
                    "earliest":"First Transaction","latest":"Last Transaction"
                }),
                use_container_width=True, hide_index=True
            )
        db_size = _DB_PATH.stat().st_size / 1024
        st.caption(f"Database location: `{_DB_PATH}` | Size: {db_size:.0f} KB")
    except Exception as e:
        st.error(f"Could not load database info: {e}")

# ==============================================================================
# TAB 4: DELETE UPLOAD DATA
# ==============================================================================
with tab_delete:
    st.subheader("Delete Uploaded Data")
    st.warning(
        "This will permanently delete transactions for a user. "
        "Sample/demo data can be reloaded from the 'Load Sample Data' tab. "
        "Real uploaded data cannot be recovered.",
        icon=None
    )

    del_user = st.selectbox(
        "Select user to delete data for",
        options=[r[0] for r in conn.execute("SELECT user_id FROM users ORDER BY user_id").fetchall()],
    )

    txn_count_del = conn.execute(
        "SELECT COUNT(*) FROM transactions WHERE user_id=?", (del_user,)
    ).fetchone()[0]
    anom_count_del = conn.execute(
        "SELECT COUNT(*) FROM anomaly_results WHERE user_id=?", (del_user,)
    ).fetchone()[0]
    rec_count_del = conn.execute(
        "SELECT COUNT(*) FROM recurring_payments WHERE user_id=?", (del_user,)
    ).fetchone()[0]
    corr_count_del = conn.execute(
        "SELECT COUNT(*) FROM category_corrections WHERE user_id=?", (del_user,)
    ).fetchone()[0]
    st.info(
        f"User **{del_user}** has **{txn_count_del:,}** transactions, "
        f"**{anom_count_del}** anomaly records, "
        f"**{rec_count_del}** recurring groups and "
        f"**{corr_count_del}** manual corrections in the database."
    )

    confirm_text = st.text_input(f"Type `DELETE {del_user}` to confirm")
    if st.button("Delete All Transactions for This User", type="primary"):
        if confirm_text == f"DELETE {del_user}":
            # BUG-003 fix: delete all child-table rows atomically before transactions.
            # Order matters: anomaly_results and category_corrections reference
            # transactions(transaction_id) via FK — they must be removed first.
            # All deletes run inside a single transaction for atomicity.
            try:
                with conn:
                    conn.execute("DELETE FROM anomaly_results WHERE user_id=?", (del_user,))
                    conn.execute("DELETE FROM recurring_payments WHERE user_id=?", (del_user,))
                    conn.execute("DELETE FROM category_corrections WHERE user_id=?", (del_user,))
                    conn.execute("DELETE FROM transactions WHERE user_id=?", (del_user,))
                st.success(f"All data for **{del_user}** has been deleted.")
                st.cache_resource.clear()
                st.rerun()
            except Exception as _del_err:
                st.error(f"Deletion failed — no data was changed: {_del_err}")
        else:
            st.error("Confirmation text does not match. No data deleted.")
