# Python Project Portfolio

A collection of business-relevant Python projects, each a self-contained,
production-grade package with its own README and setup instructions.

## Projects

### Part 1 — Data Processing, ETL & File Handling

| # | Project | Directory | Description |
|---|---------|-----------|-------------|
| 1.1 | Invoice/Receipt Data Extractor | `1.1_Invoice_Data_Extractor/` | Parse PDFs/images of invoices into structured CSV (vendor, amount, date, line items) with OCR fallback for scans. |
| 1.2 | Directory Diff/Sync Tool | `1.2_Directory_Diff_Tool/` | Compare two directory trees by content (SHA-256) and reconcile them — new/modified/deleted with dry-run and opt-in delete. |
| 1.3 | Bulk File Renamer/Organizer | `1.3_Bulk_File_Renamer/` | Organize files into folders by metadata rules (EXIF date, type) and bulk-rename with patterns — dry-run, collision-safe, rollback. |
| 1.4 | Duplicate File Finder | `1.4_Duplicate_File_Finder/` | Detect identical files by content (SHA-256) and reclaim storage with safe, confirm-gated, dry-runnable removal. |
| 1.5 | CSV/Excel Merger & Cleaner | `1.5_CSV_Merger_And_Excel_Cleaner/` | Merge CSV/Excel files with differing schemas into one normalized dataset — column mapping, type coercion, dedupe, and formula-injection-safe output. |
| 1.6 | Automated Changelog Generator | `1.6_Automated_Changelog_Generator/` | Parse git Conventional Commits since the last tag into a categorized Markdown changelog (features, fixes, breaking), with optional GitHub Releases publishing. |

### Part 2 — Python Automation

| # | Project | Directory | Description |
|---|---------|-----------|-------------|
| 2.1 | Automated Report Generator | `2.1_Automated_Report_Generator/` | Pull metrics from a DB/CSV, render summary Excel + PDF reports, email them on demand or on an APScheduler cron. |
| 2.2 | RSS Feed Aggregator & Digest | `2.2_RSS_Feed_Aggregator_And_Digest_Emailer/` | Fetch RSS/Atom feeds, dedupe (in-run + persisted), categorize by keyword, email an XSS-safe plain/HTML digest on a schedule. |
| 2.3 | Automated Meeting Scheduler Bot | `2.3_Automated_Meeting_Scheduler_Bot/` | Find timezone-aware common free slots across participants and email an injection-safe `.ics` invitation. |
| 2.4 | Automated Invoicing System | `2.4_Automated_Invoicing_System/` | Generate PDF invoices (reportlab), email them, track payments and dues in an atomic JSON store with idempotency-keyed payments, optional Stripe payment links. |
| 2.5 | Social Media Scheduler + Analytics | `2.5_Social_Media_Scheduler_And_Analytics/` | Queue posts; publish due posts (mock/http); engagement analytics (text/JSON/CSV) |
| 2.6 | Automated Backup & Cloud Sync | `2.6_Automated_Backup_And_Cloud_Sync/` | *(pending)* |
| 2.7 | Job Application Tracker | `2.7_Job_Application_Tracker/` | *(pending)* |

### Part 3 — Python Web Development & Data Analytics

| # | Project | Directory | Description |
|---|---------|-----------|-------------|
| 3.3.1 | Sales Performance Dashboard | `3.3.1_Sales_Performance_Dashboard/` | Revenue KPIs, category/region/product breakdowns and MoM growth as a Streamlit dashboard + headless Plotly HTML/CSV/JSON report (CSV / DB / sample). |
| 3.3.2 | Customer Churn Analysis Dashboard | `3.3.2_Customer_Churn_Analysis_Dashboard/` | Predict churn with a deterministic RuleScorer or optional scikit-learn model; at-risk lists, risk bands, churn-by-segment as Streamlit + Plotly HTML/CSV/JSON. |
| 3.3.3 | Marketing Campaign ROI Tracker | `3.3.3_Marketing_Campaign_ROI_Tracker/` | Compute spend, attributed revenue, ROAS/ROI%/CPA/CTR across campaigns; Streamlit + Dash dashboards, headless Plotly HTML/CSV/JSON report, dry-run Google/Meta Ads API seam (CSV / DB / sample). |

### Part 4 — Data Science / Machine Learning / OpenCV

| # | Project | Directory | Description |
|---|---------|-----------|-------------|
| 4.8 | Face Detection / Attendance System | `4.8_Face_Detection_Attendance_System/` | Webcam face recognition (dlib/face_recognition) with register/run/report/test CLI, cached encodings, and dedup'd per-day CSV attendance logging. |
| 4.9 | Defect Detection in Manufacturing Images | `4.9_Defect_Detection_Manufacturing/` | Classical-CV surface inspection (scratch/crack/stain/spec) with annotate, batch CSV reports, and a synthetic demo — no ML training required. |

## Conventions

- **Python:** 3.9+ source compatibility, tested on 3.14 with graceful
  degradation to supported versions.
- **Dependencies:** official / highly-rated, security-maintained packages
  only; each dependency is justified.
- **Security:** code follows OWASP Top 10 best practices (see each
  project's `SECURITY.md` where present).
- **Quality:** PEP8, type hints, docstrings on public API, explicit error
  handling — no silent exceptions.

## Building a project

Each project is a self-contained directory that runs as a path-runnable
script (folder names match the reference spec and are not Python module
identifiers, so ran by path rather than `-m`):

```bash
cd <project_directory>
pip install -r requirements.txt
python __main__.py --help
```

or from the repository root:

```bash
python <project_directory>/__main__.py --help
```
