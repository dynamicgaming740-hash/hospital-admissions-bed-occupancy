# Problem Statement & KPI Definitions

## 1. Business Problem Statement

Hospital operations teams face persistent tension between **bed capacity bottlenecks** (emergency department boarding, delayed surgical transfers, ward overcrowding) and **underutilized staffed beds** in lower-demand units. Without standardized tracking of **Average Length of Stay (ALOS)**, **Daily Bed Occupancy %**, and **Peak-Load Days**, bed managers cannot anticipate capacity surges or rebalance staffed beds across departments.

Raw Electronic Health Record (EHR) admission exports also introduce data anomalies that distort capacity metrics if left uncleaned:
1. **Same-day discharges** (`admission_date = discharge_date`) produce `0` calendar-day stays, which skew ALOS downward if conflated with multi-day inpatient stays or undercount daytime bed utilization.
2. **Missing discharge dates** represent either currently hospitalized (active/open) patients at the reporting snapshot or unclosed administrative records, causing null arithmetic failures or infinite occupancy if unhandled.
3. **Overlapping stays** for the same patient (duplicate entries or overlapping ward transfers) double-count occupied beds and can push department occupancy artificially above 100%.

### Objective
Build an end-to-end **Healthcare Analytics Pipeline & Bed Occupancy Dashboard** using **Python**, **Oracle SQL**, and **Power BI** (plus an interactive standalone web dashboard) that:
- Cleans and audits raw admission records with deterministic rules for same-day discharges, missing discharge dates, and overlapping stays.
- Models admissions in an analytics-ready **Star Schema** (`FACT_ADMISSIONS`, `DIM_DATE`, `DIM_DEPARTMENT`, `DIM_PATIENT`) plus a daily bed census grain (`FACT_DAILY_OCCUPANCY`).
- Delivers accurate **ALOS**, **Bed Occupancy %**, and **Peak-Load Day** insights filterable by **Department** and **Month**.

---

## 2. Reporting Period & Reference Bed Capacity

- **Scope:** Single fictional hospital (**Metro General Hospital**, `165` staffed beds across 6 departments), structured so a `DIM_HOSPITAL` table can be added later for multi-site reporting.
- **Dataset Disclaimer:** All patient, admission, and diagnosis records are **simulated synthetic data** (no real patient records or PHI).
- **Analysis Window:** `2025-01-01` through `2025-12-31` (365 days, automatically expandable via `run_pipeline`)
- **Snapshot Cutoff Date:** `2025-12-31` (default; dynamically updates with new entries)
- **Total Licensed Staffed Beds:** `165` beds across 6 clinical departments:

| Department ID | Department Name | Licensed Beds | Target Occupancy Band |
| :--- | :--- | :---: | :---: |
| `DEPT-01` | General Medicine | 45 | 75% – 85% |
| `DEPT-02` | Cardiology | 25 | 75% – 85% |
| `DEPT-03` | Orthopedics | 20 | 70% – 85% |
| `DEPT-04` | Neurology | 35 | 75% – 85% |
| `DEPT-05` | Emergency | 20 | 70% – 85% |
| `DEPT-06` | Pediatrics | 20 | 65% – 80% |
| **Total** | **All Departments** | **165** | **75% – 85%** |

---

## 3. Formal KPI Definitions & Edge-Case Rules

### 3.1 Length of Stay (`los_days`)
- **Formula (Discharged Inpatient Stays):**
  $$\text{LOS}_{\text{days}} = \text{discharge\_date} - \text{admission\_date}$$
- **Edge-Case Rules:**
  - **Same-day discharge (`admission_date == discharge_date`):** `los_days = 0`, flagged with `is_same_day_discharge = 1`, and assigned `bed_days_consumed = 1` for daily bed utilization so same-day turnaround is visible without inflating multi-day ALOS.
  - **Missing discharge date (`discharge_date IS NULL`):**
    - Records admitted within 45 days of snapshot (`2025-11-16` to `2025-12-31`) with status `Active` are treated as **Open/Active Stays** (`stay_status = 'ACTIVE'`). Their censored length to snapshot is `censored_los_days = (2025-12-31 - admission_date)`, while `los_days` remains `NULL` so incomplete stays do not bias completed ALOS.
    - Records older than 45 days without a discharge date and without `Active` status are quarantined as **`MISSING_DISCHARGE_ANOMALY`** and excluded from occupancy calculations.
  - **Overlapping stays:**
    - **Duplicate overlap** (same patient, overlapping interval in the same department): later duplicate is flagged `DUPLICATE_OVERLAP` and excluded (`is_valid_for_metrics = 0`).
    - **Transfer overlap** (same patient, overlapping interval in a *different* department): prior stay's `effective_discharge_date` is truncated to the next stay's `admission_date` and flagged `TRANSFER_OVERLAP_ADJUSTED`, preventing a single patient from occupying two beds simultaneously.

### 3.2 Average Length of Stay (`ALOS`)
- **Primary KPI (Completed Stays):**
  $$\text{ALOS (Days)} = \frac{\sum \text{los\_days}}{\text{Count of Valid Discharged Stays}}$$
- **Inpatient-Only ALOS (Excluding Same-Day):** Reported as a secondary diagnostic metric (`ALOS_INPATIENT_ONLY`) where `los_days >= 1`.

### 3.3 Daily Bed Occupancy Percentage (`Occupancy %`)
- **Daily Bed Census Rule:** A valid stay occupies 1 bed on calendar date $d$ if:
  - Multi-day stay: `admission_date <= d < effective_discharge_date` (midnight census convention; discharge day frees the bed).
  - Same-day stay: `admission_date == d == effective_discharge_date` (1 daytime bed slot used on date $d$).
  - Active stay (no discharge date as of snapshot): `admission_date <= d <= 2025-12-31`.
- **Formula:**
  $$\text{Bed Occupancy \%} = \frac{\sum \text{Occupied Bed-Days}}{\sum \text{Available Bed-Days}} \times 100$$
  where $\text{Available Bed-Days} = \text{Licensed Beds} \times \text{Number of Days in Slice}$.

### 3.4 Peak-Load Days
- **High-Load Day:** Any calendar date where hospital-wide `Occupancy % >= 85.0%` (industry threshold where ED boarding and transfer delays escalate).
- **Critical Peak-Load Day:** Any calendar date where hospital-wide `Occupancy % >= 92.0%` (or any department exceeds `95.0%`).
- **Peak-Load Identification:** Ranked list of dates ordered by `Occupancy % DESC, Occupied Beds DESC`.

### 3.5 Bed Turnover Rate & Same-Day Discharge Rate
- **Bed Turnover Rate (per period):**
  $$\text{Bed Turnover Rate} = \frac{\text{Total Valid Discharges}}{\text{Licensed Beds}}$$
- **Same-Day Discharge Rate (%):**
  $$\text{Same-Day Rate \%} = \frac{\text{Count of Same-Day Discharges}}{\text{Total Valid Discharges}} \times 100$$
