# Hospital Admissions & Bed Occupancy Dashboard

An end-to-end **Healthcare Analytics & Bed Capacity Management** project built with **Python**, **Oracle SQL**, and **Power BI** (plus a zero-dependency interactive web dashboard) for a single fictional multi-department hospital (**CareFlow General Hospital**: General Medicine, Cardiology, Orthopedics, Neurology, Emergency, and Pediatrics—structured cleanly for future multi-hospital expansion). Designed to handle real-world EHR admission anomalies—**same-day discharges**, **missing discharge dates**, and **overlapping stays**—while delivering accurate **Average Length of Stay (ALOS)**, **Daily Bed Occupancy %**, and **Peak-Load Day** intelligence.

---

## Executive Snapshot (FY 2025)

| KPI | Verified Result | Notes |
| :--- | :---: | :--- |
| **Valid Admissions** | **11,744** | `11,596` discharged + `148` active open stays (`24` anomalies excluded) |
| **Average Length of Stay (ALOS)** | **3.76 days** | `3.95 days` excluding same-day discharges |
| **Overall Bed Occupancy %** | **74.10%** | Across `165` licensed beds in `6` clinical departments |
| **Peak-Load Days (>=85%)** | **44 days** | Includes `11` critical surge days (`>=92%` occupancy) |
| **Same-Day Discharges** | **560** (`4.83%`) | `los_days = 0`, `bed_days_consumed = 1` |
| **20-Patient Manual Audit** | **24 / 24 PASS** | 100% match across manual, Python, and SQL checks |

---

## Architecture & Star Schema

![Star Schema Diagram](docs/star_schema_diagram.png)

- **Episode Fact (`FACT_ADMISSIONS`):** 1 row per admission with standardized dates, `los_days`, `bed_days_consumed`, and audit flags (`CLEAN`, `SAME_DAY_DISCHARGE`, `ACTIVE_OPEN_STAY`, `TRANSFER_OVERLAP_ADJUSTED`, `DUPLICATE_OVERLAP`, `MISSING_DISCHARGE_ANOMALY`).
- **Daily Census Fact (`FACT_DAILY_OCCUPANCY`):** 1 row per `(date_key, department_id)` (`2,190` rows) for exact daily occupancy % and peak-load ranking without double-counting.
- **Conformed Dimensions:** `DIM_DATE`, `DIM_DEPARTMENT`, `DIM_PATIENT`.

---

## Repository Structure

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

---

## Quickstart (Zero Setup Headaches)

### 1. View the Interactive Dashboard Immediately
Open `dashboard/index.html` directly in Chrome, Edge, or Firefox (no server required), or serve locally:
```bash
python -m http.server 8080 --directory dashboard
```
Use the **Department**, **Month**, and **Admission Type** slicers, click any month bar to drill down into daily occupancy, and switch to the **Data Quality & 20-Patient Audit** tab to inspect every edge-case rule.

### 2. Re-run the Full Python & SQL Verification Pipeline
```bash
pip install -r requirements.txt
python run_all.py
```
This deterministically regenerates the raw data, cleans all edge cases, exports the Star Schema CSVs, updates the dashboard data and reports, and asserts `0` mismatches between Python and SQL across all `(date, department)` cells and all `20` manually verified patients (`24/24` rows).

### 3. Update Dates Regularly (Daily Patient Entry & Discharge Workflow)
Whenever new patients are admitted, active patients are discharged, or you want to advance the reporting snapshot date:

- **Source of truth:** `data/raw/hospital_admissions_raw.csv` (edit directly or via CLI helper `src/update_patient_record.py`).
- **Admit a new patient:**
  ```bash
  python src/update_patient_record.py admit --patient PAT-20001 --dept "Cardiology" --adm-date 2026-01-02 --type Emergency --diagnosis "Atrial Fibrillation" --age 64 --gender M
  ```
- **Discharge an active patient:**
  ```bash
  python src/update_patient_record.py discharge --admission ADM-10001 --dis-date 2026-01-05
  ```
- **Refresh all dates, Star Schema tables, reports & dashboard as of any date (or `today`):**
  ```bash
  python src/update_patient_record.py refresh --snapshot-date today
  ```
`clean_admissions.py` automatically expands `DIM_DATE` and `FACT_DAILY_OCCUPANCY` from the earliest admission date through the latest date (or `--snapshot-date`), recalculates `ALOS`, `Occupancy %`, active stays, and `dashboard/dashboard_data.js`, and dynamically populates new years/months in `dashboard/index.html`.

### 3. Deploy to Oracle Database & Power BI Desktop
1. **Oracle SQL:** Run `sql/oracle/01_ddl_star_schema.sql`, `02_load_data.sql` (plus `sqlldr` with `sql/oracle/sqlldr_controls/*.ctl`), `03_views_occupancy.sql`, and `04_kpi_queries.sql`.
2. **Power BI (`.pbix`):** Follow `powerbi/POWER_BI_BUILD_GUIDE.md` using `powerbi/power_query_m.pq`, `powerbi/dax_measures.dax`, and `powerbi/hospital_theme.json` to save `Hospital_Admissions_Occupancy.pbix`.

---

## Key Analytical Insights

![Daily Occupancy Trend](reports/figures/01_daily_occupancy_trend.png)

- **Highest Utilization Unit:** **Emergency** averaged **80.81%** occupancy (`173` high-load days, `92.4x` annual bed turnover).
- **Peak Surge Window:** **November 2025** peaked at **84.67%** monthly occupancy, with **2025-11-13 (Thu)** reaching **97.58%** (`161 / 165` beds).
- **Overflow Buffer:** **Pediatrics** averaged **63.67%** occupancy (`ALOS = 2.75 days`), offering step-down capacity flexibility during adult medical surges.
- **Data Integrity Impact:** Standardizing `2,623` non-ISO dates, isolating `560` same-day discharges, censoring `148` active stays, truncating `23` transfer overlaps, and excluding `24` duplicate/stale anomalies prevented artificial bed double-counting.

See full details in [`reports/insights_summary.md`](reports/insights_summary.md) and [`reports/data_quality_report.md`](reports/data_quality_report.md).
