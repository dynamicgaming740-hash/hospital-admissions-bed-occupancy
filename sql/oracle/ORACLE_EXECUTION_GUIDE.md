# Oracle SQL Execution & Verification Guide

Run these scripts in order against **Oracle Database 19c / 21c / 23ai (or Oracle XE / Free)** using **SQL*Plus**, **SQLcl**, or **Oracle SQL Developer**.

> [!NOTE]
> If you do not have a local Oracle instance running, `python src/run_sql_verification.py` executes the identical Star Schema logic locally via SQLite and verifies 100% parity with Python.

---

## 1. Prerequisites
- Oracle schema user with `CREATE TABLE`, `CREATE VIEW`, `CREATE INDEX`, and quota on default tablespace.
- Cleaned Star Schema CSVs already generated in `data/processed/` (run `python run_all.py` first if not present).

---

## 2. Step-by-Step Execution Order

Run all commands from the repository root (`hospital-admissions-bed-occupancy/`):

### Step 1: Create Star Schema Tables, Constraints & Indexes
```sql
@sql/oracle/01_ddl_star_schema.sql
```
Creates `DIM_DATE`, `DIM_DEPARTMENT`, `DIM_PATIENT`, `FACT_ADMISSIONS`, and `FACT_DAILY_OCCUPANCY` (safely dropping prior copies if they exist).

### Step 2: Seed `DIM_DEPARTMENT` (6 units) & `DIM_DATE` (365 days)
```sql
@sql/oracle/02_load_data.sql
```
Populates `DIM_DEPARTMENT` (`General Medicine`, `Cardiology`, `Orthopedics`, `Neurology`, `Emergency`, `Pediatrics`) and generates `2025-01-01`..`2025-12-31` in `DIM_DATE`.

### Step 3: Bulk-Load `DIM_PATIENT`, `FACT_ADMISSIONS`, and `FACT_DAILY_OCCUPANCY`
Load **`DIM_PATIENT` first** so foreign keys on `FACT_ADMISSIONS` succeed (`ORA-02291` prevention):

**Option A — SQL*Loader (Command Line):**
```bash
sqlldr userid=hospital_bi/password@localhost:1521/ORCLPDB1 control=sql/oracle/sqlldr_controls/load_dim_patient.ctl log=load_dim_patient.log
sqlldr userid=hospital_bi/password@localhost:1521/ORCLPDB1 control=sql/oracle/sqlldr_controls/load_fact_admissions.ctl log=load_fact_admissions.log
sqlldr userid=hospital_bi/password@localhost:1521/ORCLPDB1 control=sql/oracle/sqlldr_controls/load_fact_daily_occupancy.ctl log=load_fact_daily_occupancy.log
```
Check each `.log` file and confirm `0 Rows not loaded due to data errors` and `0 Rows not loaded because all WHEN clauses were failed`.

**Option B — Oracle SQL Developer GUI:**
1. Right-click `DIM_PATIENT` → **Import Data** → select `data/processed/dim_patient.csv`.
2. Right-click `FACT_ADMISSIONS` → **Import Data** → select `data/processed/fact_admissions.csv` (set Date Format to `YYYY-MM-DD`).
3. Right-click `FACT_DAILY_OCCUPANCY` → **Import Data** → select `data/processed/fact_daily_occupancy.csv` (set Date Format to `YYYY-MM-DD`).

### Step 4: Create Analytical Views
```sql
@sql/oracle/03_views_occupancy.sql
```
Creates:
- `VW_ADMISSIONS_ENRICHED`
- `VW_DAILY_OCCUPANCY_FROM_ADMISSIONS` (recomputes bed census via SQL interval join)
- `VW_DEPARTMENT_MONTHLY_KPIS`
- `VW_PEAK_LOAD_DAYS`

### Step 5: Run Analytical KPI & Audit Queries
```sql
@sql/oracle/04_kpi_queries.sql
```

---

## 3. Verification Checklist (Expected Oracle Output)

Run these verification checks in SQL*Plus / SQL Developer after Step 5:

### Check 1: Row Counts
```sql
SELECT 'DIM_DATE' AS table_name, COUNT(*) AS row_count FROM DIM_DATE UNION ALL
SELECT 'DIM_DEPARTMENT', COUNT(*) FROM DIM_DEPARTMENT UNION ALL
SELECT 'DIM_PATIENT', COUNT(*) FROM DIM_PATIENT UNION ALL
SELECT 'FACT_ADMISSIONS', COUNT(*) FROM FACT_ADMISSIONS UNION ALL
SELECT 'FACT_DAILY_OCCUPANCY', COUNT(*) FROM FACT_DAILY_OCCUPANCY;
```
**Expected baseline counts:**
- `DIM_DATE`: `365`
- `DIM_DEPARTMENT`: `6`
- `DIM_PATIENT`: `10,472`
- `FACT_ADMISSIONS`: `11,768`
- `FACT_DAILY_OCCUPANCY`: `2,190`

### Check 2: Headline KPI Parity (`Q1` & `Q2` in `04_kpi_queries.sql`)
- `total_valid_admissions`: **`11,744`**
- `discharged_stays`: **`11,596`**
- `active_open_stays`: **`148`**
- `alos_days`: **`3.76`** (`inpatient_only_alos_days`: **`3.95`**)
- `same_day_discharges`: **`560`** (`same_day_rate_pct`: **`4.83`**)
- `overall_occupancy_pct`: **`74.10`**
- `high_load_days_ge_85`: **`44`** (`critical_peak_days_ge_92`: **`11`**)

### Check 3: Interval-Expansion View vs. Pre-Aggregated Table Parity
```sql
SELECT COUNT(*) AS mismatch_count
FROM FACT_DAILY_OCCUPANCY f
JOIN VW_DAILY_OCCUPANCY_FROM_ADMISSIONS v
  ON f.date_key = v.date_key
 AND f.department_id = v.department_id
WHERE f.occupied_beds <> v.occupied_beds;
```
**Expected result:** `mismatch_count = 0`.

### Check 4: Zero Residual Patient Overlaps (`Q6` in `04_kpi_queries.sql`)
Running `Q6` (`LAG` window check over `WHERE is_valid_for_metrics = 1`) must return **`0` rows**.
