# ARTHALENS Audit and Baseline Report

## Repository and Branch

- Feature branch: `arthalens/redesign-fix`
- Repository root: `ARTHALENS/` (physical folder rename from `FINVISTA` completed)
- Streamlit entrypoint: `app.py` at the project root
- Database: `database/arthalens.db`

The workspace began dirty and was not reset. Existing uncommitted work was preserved while the feature branch was created.

## Architecture

Streamlit serves the application through `st.navigation()` in `app.py`. Seven pages are registered:

1. Executive Overview
2. Personal Analytics
3. Transaction Explorer
4. Recurring Payments
5. Anomaly Insights
6. Multi-User Insights
7. Data Management

Shared code is organized under `src/analytics`, `src/detection`, `src/ingestion`, `src/cleaning`, `src/categorization`, and `src/utils`.

## Baseline Verification

Baseline test result:

```text
324 passed, 9 failed
```

Post-fix result:

```text
333 passed
```

Database integrity check:

```text
ok
```

## Verified Issue

### Box-drawing separators break Windows CP1252 reads

- Severity: Major
- Reproduction: Open `pages/7_Data_Management.py` using Windows default CP1252 decoding.
- Actual: Unicode separator bytes, including `0x90`, cause `UnicodeDecodeError`.
- Impact: Nine test cases fail and source-file portability is broken.
- Fix: Replaced decorative box-drawing separators in the Data Management page with ASCII separators.
- Post-fix evidence: 9 focused checks passed and the full suite passed 333 tests.

## Live Smoke Check

The app was started with Streamlit and responded on `http://127.0.0.1:8501`. The Executive Overview rendered real database totals, charts, recent transactions, anomaly alerts, and recurring summaries.

## Folder Rename Verification (2026-12-04)

- The project folder is now `ARTHALENS/`; Git reports this directory as the repository root on branch `arthalens/redesign-fix`.
- Streamlit starts from the project root with `python -m streamlit run app.py`.
- All seven registered pages rendered successfully after the rename. Runtime paths are resolved relative to the project files, so no path rewrite was needed.

## Remaining Work Items

- 1440, 1280, 1024, 768, 390, and 360px screenshots
- Manual upload, duplicate import, export, correction, and delete-flow tests
- Optional automated coverage report
- GitHub PR creation if a remote is configured
