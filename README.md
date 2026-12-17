<div align="center">

# ArthaLens

**Personal Finance Intelligence & Transaction Analytics Platform**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![SQLite](https://img.shields.io/badge/SQLite-Local%20Storage-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Pandas](https://img.shields.io/badge/Pandas-Data%20Engine-150458?style=for-the-badge&logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![NumPy](https://img.shields.io/badge/NumPy-Statistics-013243?style=for-the-badge&logo=numpy&logoColor=white)](https://numpy.org/)

</div>

---

<<<<<<< HEAD
## v2: REST API (new)

ArthaLens now ships a FastAPI backend around the analytics engine, with JWT auth and
strict per-user data isolation.

```bash
pip install -r requirements.txt
export ARTHALENS_SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
uvicorn backend.main:app --reload        # interactive docs: http://localhost:8000/docs
pytest -q                                # engine + API tests
```

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| POST | `/api/auth/register`, `/api/auth/login` | Create account / get bearer token |
| GET | `/api/me`, `/api/overview` | Profile, KPI summary |
| GET | `/api/analytics/{categories,merchants,monthly,payment-methods,cashflow}` | Charts data |
| GET | `/api/transactions` | Search, filter, paginate |
| PATCH | `/api/transactions/{id}/category` | Manual recategorization |
| POST | `/api/uploads` | Import CSV/XLSX, auto-categorize, detect recurring + anomalies |
| GET | `/api/recurring`, `/api/anomalies` | Detection results |
| GET | `/api/ml/review-queue`, `/api/ml/transactions/{id}/suggestions`, `/api/ml/model` | ML category suggestions (human-in-the-loop) |

ML design and honest benchmark: [docs/ml_evaluation.md](docs/ml_evaluation.md). Retrain with `python -m scripts.train_ml`.

See [CREDITS.md](CREDITS.md) for project provenance.

---

=======
>>>>>>> origin/main
## Table of Contents

- [Project Overview](#project-overview)
- [Problem vs. Solution](#problem-vs-solution)
- [Key Capabilities & Features](#key-capabilities--features)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [System Architecture](#system-architecture)
- [Application Modules](#application-modules)
- [Data Processing & Synchronization Flow](#data-processing--synchronization-flow)
- [Algorithms & Formulas](#algorithms--formulas)
- [Dashboard Walkthrough & Screenshots](#dashboard-walkthrough--screenshots)
- [Demo Dataset & Test Suite](#demo-dataset--test-suite)
- [Setup, Execution & Testing](#setup-execution--testing)
- [Release History & Project Status](#release-history--project-status)

---

## Project Overview

**ArthaLens** is a multi-page personal finance intelligence application built with Python and Streamlit. It ingests bank statements from CSV and Excel files, normalizes messy merchant descriptions, categorizes transactions into 18 predefined categories, deduplicates overlapping imports using SHA-256 hashing, detects recurring payments and statistical spending anomalies, and visualizes cash flow and savings across single-user and multi-user profiles.

---

## Problem vs. Solution

| Challenge | Traditional Spreadsheets / Manual Tracking | ArthaLens Solution |
| :--- | :--- | :--- |
| **Bank Statement Formats** | Different banks use inconsistent headers (`Date`/`Narration`/`Withdrawal Amt` vs. `Txn Date`/`Dr`/`Cr`). | Multi-format ingestion supporting Bank A, Bank B, Bank C, and generic CSV/XLSX layouts (up to 50 MB). |
| **Duplicate Imports** | Re-uploading overlapping statement periods creates double-counted income or expenses. | Source-aware **SHA-256** deduplication before database persistence. |
| **Messy Merchant Strings** | Raw UPI/POS strings obscure recurring merchants and spending patterns. | **90+ merchant normalization regex rules** mapped to **18 predefined categories**. |
| **Subscription & Bill Tracking** | Recurring charges and micro-payments get lost in monthly statements. | Two-tier recurring payment detection estimating frequency, typical amount, and next expected date. |
| **Unusual Spending Spikes** | Outliers require manual scanning across hundreds or thousands of rows. | Automated **IQR (primary)** and **Z-score (secondary)** anomaly detection with priority tiers. |

---

## Key Capabilities & Features

| Feature | Status | Summary |
| :--- | :---: | :--- |
| **CSV / XLSX Statement Ingestion** | Supported | Validates and imports statement files up to 50 MB with import history and upload deletion controls. |
| **SHA-256 Deduplication** | Supported | Source-aware hashing prevents duplicate transaction rows across statement uploads. |
| **Merchant Normalization & Categorization** | Supported | 90+ regex normalization rules and 18 predefined spending/income/transfer categories. |
| **Two-Tier Recurring Payment Detection** | Supported | Identifies recurring merchants (weekly/monthly patterns), typical amounts, occurrence counts, and next estimated dates. |
| **IQR & Z-Score Anomaly Detection** | Supported | Flags statistically unusual expense transactions with High, Medium, and Low priority levels. |
| **Multi-Profile & Multi-User Analytics** | Supported | Switch active profiles (`user_003`, etc.) and compare income, expenses, and aggregate monthly trends across users. |
| **Interactive Explorer & Recategorization** | Supported | Filter by keyword, date range, category, merchant, type, and payment method; inspect and recategorize records. |

---

## Technology Stack

| Layer / Component | Technology | Version / Spec | Purpose |
| :--- | :--- | :--- | :--- |
| **Language** | Python | 3.10+ | Core application, ingestion, and statistical logic |
| **Web UI Framework** | Streamlit | Latest compatible (`requirements.txt`) | Multi-page interactive dashboard and controls |
| **Data Manipulation** | Pandas | Latest compatible (`requirements.txt`) | Statement parsing, filtering, grouping, and time-series aggregation |
| **Numerical Computing** | NumPy | Latest compatible (`requirements.txt`) | Quartiles, IQR bounds, and Z-score calculations |
| **Database** | SQLite | Built-in / 9 tables | Local relational storage for profiles, transactions, imports, recurring rules, and anomalies |
| **Visualizations** | Streamlit / Charting library | Configured in app | Income vs. expense bars/trends, category breakdowns, and multi-user comparisons |

---

## Project Structure

```text
ARTHALENS/
├── app.py                      # Main Streamlit application entry point & navigation
├── requirements.txt            # Python package dependencies
├── README.md                   # Project documentation
├── docs/
│   └── screenshots/            # Dashboard page screenshots
│       ├── 01-executive-overview.png
│       ├── 02-personal-analytics.png
│       ├── 03-transaction-explorer.png
│       ├── 04-recurring-payments.png
│       ├── 05-anomaly-insights.png
│       ├── 06-multi-user-insights.png
│       └── 07-data-management.png
└── [modules / data / tests]    # 7 core modules, SQLite database layer, and test suite