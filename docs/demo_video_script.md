# Demo Video Walkthrough Script (2–3 Minutes)

Use this ready-to-record script and shot list when recording your portfolio walkthrough video (`demo_video.mp4`).

---

## Shot List & Narration

### 1. Problem & Architecture (0:00 – 0:35)
- **Screen:** Show `README.md` and `docs/star_schema_diagram.md` (or `docs/star_schema_diagram.png`).
- **Narration:**
  > "Hi, this is my **Hospital Admissions and Bed Occupancy Dashboard** project. Note upfront that all records come from a simulated hospital dataset—no real patient data is used. Hospital bed managers need accurate Average Length of Stay (ALOS), daily Bed Occupancy %, and early visibility into Peak-Load Days—but raw EHR exports have real-world edge cases like same-day discharges, missing discharge dates, and overlapping stays. To solve this cleanly, I built an end-to-end pipeline in Python, Oracle SQL, and Power BI backed by a Star Schema."

### 2. Raw Data Edge Cases & Python Cleaning Pipeline (0:35 – 1:15)
- **Screen:** Open terminal and run `python src/clean_admissions.py`, then show `reports/data_quality_report.md` and `data/processed/manual_verification_20_patients.csv`.
- **Narration:**
  > "Here is the Python cleaning pipeline. It ingests messy raw admissions, standardizes dates, detects same-day discharges, separates active in-bed patients with missing discharge dates from true stale anomalies, and resolves overlapping stays—both duplicate entries and inter-department transfers. Every calculation is cross-checked against 20 manually verified patients, passing 20 out of 20 checks."

### 3. Oracle SQL & Verification (1:15 – 1:45)
- **Screen:** Show `sql/oracle/01_ddl_star_schema.sql`, `03_views_occupancy.sql`, and `04_kpi_queries.sql`, then run `python src/run_sql_verification.py`.
- **Narration:**
  > "On the database layer, I wrote Oracle SQL DDL, SQL*Loader configs, daily census expansion views, and analytical KPI queries using window functions to rank peak-load days and detect overlapping intervals. Running the automated SQL verification confirms that Python and SQL produce identical ALOS and occupancy percentages."

### 4. Interactive Dashboard Walkthrough (1:45 – 2:30)
- **Screen:** Show Power BI (`Hospital_Admissions_Occupancy.pbix`) and/or `dashboard/index.html` in the browser.
- **Actions:**
  1. Highlight top KPI cards: Total Valid Admissions, ALOS, Overall Bed Occupancy %, Peak-Load Days, Same-Day Discharges, Active Stays.
  2. Click **Department slicer** (e.g., `Emergency` and `General Medicine`) to show occupancy rising near/above the 85% threshold.
  3. Click **Month slicer** (e.g., peak months `Nov` / `Dec`) and drill down into **Peak-Load Days** table.
  4. Switch to the **Data Quality & 20-Patient Audit** view to show full transparency.
- **Narration:**
  > "Finally, in the dashboard, executives can filter by department and month, drill down from monthly trends to daily occupancy against the 85% high-load threshold, inspect peak-load days, and audit every data-quality rule. Thanks for watching!"
