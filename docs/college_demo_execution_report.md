# ARTHALENS v1.1.1 — College Demonstration Execution Report

**Execution date:** 2026-12-03  
**Mode:** Local demonstration against a disposable SQLite database  
**Console / Browser Errors:** 0

The execution results below are historical. The Windows PowerShell instructions have been made portable and are not a claim that the recorded 2026-12-03 run took place on Windows.

---

## 1. Environment & Startup Instructions

### Prepare a Disposable Demo Database (Windows PowerShell)

Run this from the `ARTHALENS/` project root in PowerShell. The unique database path avoids overwriting an existing file:

```powershell
$env:ARTHALENS_DB_PATH = Join-Path $env:TEMP ("arthalens_demo_" + [guid]::NewGuid().ToString("N") + ".db")
@'
import os
from src.utils.database import initialize_database
from src.ingestion.pipeline import ingest_sample_dataset
from src.categorization.categorizer import apply_categories_to_db
from src.detection.recurring import detect_recurring
from src.detection.anomaly import detect_anomalies

conn = initialize_database(os.environ["ARTHALENS_DB_PATH"])
for result in ingest_sample_dataset(db_conn=conn):
    apply_categories_to_db(conn, result.user_id)
    detect_recurring(conn, result.user_id)
    detect_anomalies(conn, result.user_id)
conn.close()
'@ | python -
if ($LASTEXITCODE -ne 0) { throw "Demo database preparation failed" }
```

### Start the Application

In the same PowerShell session, with the project root as the current directory:

```powershell
python -m streamlit run app.py --server.port 8506
```

- **Local Application URL:** `http://localhost:8506` (default port `8501` if `--server.port` is omitted)
- **Demo Database Location:** the unique path stored in `$env:ARTHALENS_DB_PATH` under `$env:TEMP`

### Shutdown Instructions

Press `Ctrl+C` in the terminal running Streamlit. The app uses the disposable database selected by `ARTHALENS_DB_PATH`, not `database/arthalens.db`.

---

## 2. Sample Data Used

All data is synthetic/pseudonymous (sourced from `data/sample/`):
- `bank_a_user_001.csv` → `user_001` (471 rows, Oct 2025 – Sep 2026)
- `bank_b_user_001.csv` → `user_002` (471 rows, Oct 2025 – Sep 2026)
- `synthetic_12_month_statement.csv` → `user_003` (2,393 rows, Oct 2025 – Sep 2026)
- `bank_c_user_001.csv` → uploaded live during Step 11 (12 raw rows: 10 valid imported, 2 summary rows rejected by validator)

---

## 3. Demonstrated 12-Step Workflow Results

| Step | Page / Action | Observed Output | Status |
|---|---|---|---|
| 1 | Launch ArthaLens (`http://localhost:8506`) | Application loads cleanly in the responsive light theme | PASS |
| 2 | Executive Overview (`user_003`) | Income `₹35.64L`, Expenses `₹29.19L`, Net Savings `₹6.45L`, Savings Rate `18.1%`, Transactions `2,393`; 4 Plotly charts + Recent Transactions + Anomaly Alerts + Recurring Summary | PASS |
| 3 | Personal Analytics (`user_003`) | 6 Plotly charts rendered (Monthly bar, Net Savings, Category donut + table, Top Merchants, Payment Methods, MoM Change, Income Breakdown) | PASS |
| 4 | Transaction Explorer | 2,393 rows rendered; Show/Hide columns menu tested (`Method` & `Flags` toggled); Manual correction tested | PASS |
| 5 | Transaction filtering & search | Filtered `Merchant = Swiggy` → `137` results, Total Debits `₹76,122`, Total Credits `₹0`, Net `₹-76,122` | PASS |
| 6 | CSV browser download | Clicked download button → saved `arthalens_user_003_transactions.csv` (137 data rows + header, exact match to active filter) | PASS |
| 7 | Recurring Payments | `17` recurring groups, `₹13,978` monthly commitment, `₹4,803` weekly × 4, `Next Expected (est.)` column and bar chart rendered | PASS |
| 8 | Anomaly Insights | `269` flagged transactions on fresh BUG-004 detection (`25` high, `77` medium, `167` low) with statistical IQR/Z-score evidence | PASS |
| 9 | Multi-User Insights | User A / B / C summary table, 3 aggregate charts, and sidebar switch from `user_003` to `user_001` | PASS |
| 10 | Data Management | All 4 tabs inspected (`Upload File`, `Load Sample Data`, `Import History`, `Delete Upload Data`) | PASS |
| 11 | Sample file import (`bank_c_user_001.csv`) | Uploaded via browser file input for `user_001` → `✅ Import complete! Inserted: 10 · Duplicates: 0 · Invalid: 2` | PASS |
| 12 | Validation & Import History | Pre-import validation showed `Valid rows: 10`, `Invalid rows: 2`; Import History showed `Total import batches: 4` including `batch_id=4` (`bank_c`, 12 total / 10 valid / 2 invalid) | PASS |

---

## 4. Browser Evidence References

Captured headless Chromium screenshots (stored in conversation artifact scratch `demo_evidence/` and `evidence/`):
- `demo_01_exec_overview.png` — Executive Overview KPIs & charts
- `demo_02_personal_analytics.png` — Personal Analytics charts
- `demo_03_tx_explorer_filtered.png` — Transaction Explorer filtered to Swiggy (`137` rows)
- `demo_04_recurring.png` — Recurring Payments table & KPIs
- `demo_05_anomalies.png` — Anomaly Insights flagged list & statistical evidence
- `demo_06_multiuser.png` — Multi-User Insights comparison
- `demo_07_validation.png` — Bank C upload validation (`10` valid, `2` invalid)
- `demo_08_import_history.png` — Import History showing batch #4 and DB summary

---

## 5. Production Database Safety Confirmation

- Production database `database/arthalens.db` was **never connected** during the demonstration execution.
- SHA-256 verified unchanged before and after all demo runs:
  `7166f63b90c9a2f815ecc969c07b83fc9ecb82a9d43c43079d2993243e0a92ef`
