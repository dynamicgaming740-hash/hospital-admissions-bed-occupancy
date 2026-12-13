# Hospital Admissions & Bed Occupancy Dashboard

Data pipeline and bed-capacity dashboard for **Metro General Hospital** (165 staffed beds across General Medicine, Cardiology, Orthopedics, Neurology, Emergency, and Pediatrics). Built with **Python**, **Oracle SQL**, and **Power BI**, plus a standalone browser dashboard.

> **Data Note:** All records in this project come from a **simulated hospital dataset** generated for analytical demonstration—no real patient or Protected Health Information (PHI) data is used.

The pipeline starts from messy EHR admission exports—including **same-day discharges**, **missing discharge dates**, and **overlapping stays**—cleans them into a Star Schema, cross-checks calculations against SQL and 20 hand-verified patient records, and surfaces **ALOS**, **Bed Occupancy %**, and **Peak-Load Days**.

## Key Metrics (FY 2025)

| Metric | Value | Notes |
| :--- | :---: | :--- |
| Valid Admissions | **11,744** | 11,596 discharged + 148 active on 2025-12-31 (24 invalid/duplicate excluded) |
| Average Length of Stay (ALOS) | **3.76 days** | 3.95 days when excluding same-day discharges |
| Bed Occupancy % | **74.10%** | 165 staffed beds across 6 departments |
| Peak-Load Days (>=85%) | **44 days** | Includes 11 days >=92% occupancy |
| Same-Day Discharges | **560** (4.83%) | `los_days = 0`, `bed_days_consumed = 1` |
| Manual Patient Audit | **24 / 24 passed** | Matches hand-calculated expectations |

## Data Model

![Star Schema Diagram](docs/star_schema_diagram.png)

- `FACT_ADMISSIONS`: one row per admission with standardized dates, `los_days`, `bed_days_consumed`, and DQ flags (`CLEAN`, `SAME_DAY_DISCHARGE`, `ACTIVE_OPEN_STAY`, `TRANSFER_OVERLAP_ADJUSTED`, `DUPLICATE_OVERLAP`, `MISSING_DISCHARGE_ANOMALY`).
- `FACT_DAILY_OCCUPANCY`: one row per `(date_key, department_id)` (2,190 rows) for daily occupancy % and peak-load ranking without double-counting multi-day intervals.
- Dimensions: `DIM_DATE`, `DIM_DEPARTMENT`, `DIM_PATIENT`.

## Project Layout

```text
hospital-admissions-bed-occupancy/
├── dashboard/
│   ├── index.html                        # Interactive standalone dashboard (works offline)
│   └── dashboard_data.js                 # Auto-generated JSON payload from Python pipeline
├── data/
│   ├── raw/
│   │   ├── hospital_admissions_raw.csv   # Messy synthetic EHR export (11,772 rows)
│   │   ├── departments_beds.csv          # Licensed bed capacity by department
│   │   └── manual_verification_expected_20.csv
│   └── processed/
│       ├── dim_date.csv                  # Star Schema calendar dimension (365 days)
│       ├── dim_department.csv            # Department master (6 units, 165 beds)
│       ├── dim_patient.csv               # Patient dimension
│       ├── fact_admissions.csv           # Cleaned admission episodes + DQ flags
│       ├── fact_daily_occupancy.csv      # Daily bed census (2,190 rows)
│       ├── admissions_cleaned.csv        # Flat denormalized export
│       └── manual_verification_20_patients.csv
├── docs/
│   ├── problem_statement_and_kpis.md     # Business problem & formal KPI definitions
│   ├── star_schema_diagram.md            # Mermaid ERD & grain documentation
│   ├── star_schema_diagram.png           # High-res Star Schema diagram
│   └── demo_video_script.md              # 2-3 minute portfolio walkthrough script
├── notebooks/
│   └── 01_admissions_cleaning_and_eda.ipynb
├── powerbi/
│   ├── dax_measures.dax                  # Complete DAX KPI & peak-load measure library
│   ├── power_query_m.pq                  # Typed Power Query M import scripts
│   ├── hospital_theme.json               # Healthcare Command Center Power BI theme
│   └── POWER_BI_BUILD_GUIDE.md           # Step-by-step .pbix assembly guide
├── reports/
│   ├── data_quality_report.md            # Edge-case audit & 20-patient reconciliation
│   ├── data_quality_metrics.json         # Machine-readable audit metrics
│   ├── insights_summary.md               # Executive capacity findings & recommendations
│   └── figures/                          # High-res matplotlib/seaborn charts
├── sql/
│   └── oracle/
│       ├── 01_ddl_star_schema.sql        # Oracle 19c/21c DDL, constraints & indexes
│       ├── 02_load_data.sql              # Dimension seeding & SQL*Loader guide
│       ├── 03_views_occupancy.sql        # Daily census expansion & KPI views
│       ├── 04_kpi_queries.sql            # ALOS, occupancy %, peak-load & overlap queries
│       └── sqlldr_controls/*.ctl         # SQL*Loader control files
├── src/
│   ├── generate_dataset.py               # Deterministic raw EHR data generator
│   ├── clean_admissions.py               # Cleaning pipeline, Star Schema & reports
│   ├── generate_diagrams.py              # Star Schema PNG generator
│   └── run_sql_verification.py           # Automated SQL parity & overlap test harness
├── run_all.py                            # One-command full pipeline runner
└── requirements.txt
```

## Running Locally

### 1. Open the Browser Dashboard
Open `dashboard/index.html` directly in your browser, or serve it locally:
```bash
python -m http.server 8080 --directory dashboard
```
Filter by **Department**, **Month**, **Year**, **Admission Type**, or **Gender** in the left sidebar, click any month bar to drill down to daily occupancy, or switch to **Data & Audit** to review the 20-patient check.

### 2. Re-run the Python & SQL Pipeline
```bash
pip install -r requirements.txt
python run_all.py
```
This regenerates the raw CSVs, runs the cleaning logic and Star Schema exports, updates the charts, reports, and `dashboard/dashboard_data.js`, and verifies SQL parity against SQLite.

### 3. Update Admissions & Discharges Regularly
Edit `data/raw/hospital_admissions_raw.csv` directly or use `src/update_patient_record.py`:

```bash
# Admit a patient
python src/update_patient_record.py admit --patient PAT-20001 --dept "Cardiology" --adm-date 2026-01-02 --type Emergency --diagnosis "Atrial Fibrillation" --age 64 --gender M

# Discharge an active patient
python src/update_patient_record.py discharge --admission ADM-10001 --dis-date 2026-01-05

# Recompute all dates and outputs through today
python src/update_patient_record.py refresh --snapshot-date today
```

### 4. Oracle Database, Power BI & Submission Checklist
1. **Oracle SQL:** Follow [`sql/oracle/ORACLE_EXECUTION_GUIDE.md`](sql/oracle/ORACLE_EXECUTION_GUIDE.md) to run `01_ddl_star_schema.sql`, `02_load_data.sql`, SQL*Loader `.ctl` imports, `03_views_occupancy.sql`, `04_kpi_queries.sql`, and parity checks.
2. **Power BI (`.pbix`):** Follow [`powerbi/POWER_BI_BUILD_GUIDE.md`](powerbi/POWER_BI_BUILD_GUIDE.md) using `powerbi/power_query_m.pq`, `powerbi/dax_measures.dax`, and `powerbi/hospital_theme.json`.
3. **Final Verification:** Review [`docs/SUBMISSION_CHECKLIST.md`](docs/SUBMISSION_CHECKLIST.md) before submitting.

## Findings

![Daily Occupancy Trend](reports/figures/01_daily_occupancy_trend.png)

- **Emergency** ran highest at **80.81%** occupancy (`173` high-load days, `92.4x` annual bed turnover).
- **November 2025** was the busiest month at **84.67%** occupancy, peaking on **2025-11-13** at **97.58%** (`161 / 165` beds).
- **Pediatrics** averaged **63.67%** occupancy (`ALOS = 2.75 days`), leaving step-down buffer during adult surges.
- Cleaning caught `2,623` non-ISO dates, `560` same-day discharges, `148` active stays, `23` transfer overlaps, and `24` invalid/duplicate rows.

Full notes are in [`reports/insights_summary.md`](reports/insights_summary.md) and [`reports/data_quality_report.md`](reports/data_quality_report.md).
