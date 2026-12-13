# Star Schema & Data Model Architecture

## 1. Dimensional Star Schema (Oracle SQL & Power BI)

The warehouse model separates **admission episode grain** (`FACT_ADMISSIONS`) from **daily bed-census grain** (`FACT_DAILY_OCCUPANCY`) so Power BI and Oracle SQL compute both **Average Length of Stay (ALOS)** and **Daily Bed Occupancy %** accurately without fan-trap double counting.

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_ADMISSIONS : "admission_date_key"
    DIM_DATE ||--o{ FACT_DAILY_OCCUPANCY : "date_key"
    DIM_DEPARTMENT ||--o{ FACT_ADMISSIONS : "department_id"
    DIM_DEPARTMENT ||--o{ FACT_DAILY_OCCUPANCY : "department_id"
    DIM_PATIENT ||--o{ FACT_ADMISSIONS : "patient_id"

    DIM_DATE {
        NUMBER date_key PK "YYYYMMDD"
        DATE full_date
        NUMBER year_num
        NUMBER quarter_num
        NUMBER month_num
        VARCHAR2 month_name
        VARCHAR2 year_month "YYYY-MM"
        NUMBER day_of_month
        VARCHAR2 day_name
        NUMBER is_weekend "0 or 1"
    }

    DIM_DEPARTMENT {
        VARCHAR2 department_id PK "DEPT-01..DEPT-06"
        VARCHAR2 department_name
        NUMBER licensed_beds
        NUMBER high_load_threshold_pct
        VARCHAR2 clinical_service_line
    }

    DIM_PATIENT {
        VARCHAR2 patient_id PK
        NUMBER age
        VARCHAR2 age_group
        VARCHAR2 gender
        VARCHAR2 insurance_type
    }

    FACT_ADMISSIONS {
        VARCHAR2 admission_id PK
        VARCHAR2 patient_id FK
        VARCHAR2 department_id FK
        NUMBER admission_date_key FK
        NUMBER discharge_date_key FK
        DATE admission_date
        DATE discharge_date
        DATE effective_discharge_date
        VARCHAR2 admission_type "Emergency/Elective/Transfer"
        VARCHAR2 primary_diagnosis
        VARCHAR2 stay_status "DISCHARGED/ACTIVE/EXCLUDED"
        NUMBER los_days
        NUMBER bed_days_consumed
        NUMBER is_same_day_discharge
        NUMBER is_missing_discharge
        NUMBER is_overlap_adjusted
        NUMBER is_valid_for_metrics
        VARCHAR2 dq_flag
    }

    FACT_DAILY_OCCUPANCY {
        NUMBER date_key PK,FK
        VARCHAR2 department_id PK,FK
        NUMBER occupied_beds
        NUMBER licensed_beds
        NUMBER occupancy_pct
        NUMBER admissions_count
        NUMBER discharges_count
        NUMBER same_day_count
        NUMBER is_high_load_day
        NUMBER is_critical_peak_day
    }
```

## 2. Grain & Relationship Summary

| Table | Role | Grain | Primary Key |
| :--- | :--- | :--- | :--- |
| `DIM_DATE` | Conformed Calendar Dimension | 1 row per calendar day (`2025-01-01` to `2025-12-31`) | `date_key` |
| `DIM_DEPARTMENT` | Department & Bed Capacity | 1 row per clinical department (6 rows) | `department_id` |
| `DIM_PATIENT` | Patient Demographics | 1 row per unique patient | `patient_id` |
| `FACT_ADMISSIONS` | Admission Episode Fact | 1 row per admission record (with DQ flags) | `admission_id` |
| `FACT_DAILY_OCCUPANCY` | Daily Bed Census Snapshot | 1 row per `(date_key, department_id)` | `(date_key, department_id)` |

## 3. Why Two Fact Tables?
1. `FACT_ADMISSIONS` answers episode questions: **ALOS**, **Same-Day Discharge Rate**, **Readmission/Diagnosis Mix**, and **Data Quality Audit** (which exact stays were excluded or overlap-adjusted).
2. `FACT_DAILY_OCCUPANCY` answers time-series capacity questions: **Daily Occupancy %**, **Peak-Load Days**, and **Monthly Bed Utilization** without requiring Power BI DAX to iterate `GENERATE` over every admission interval on every filter click.
3. Both tables share `DIM_DATE` and `DIM_DEPARTMENT`, so **Department** and **Month** slicers cross-filter every KPI card and chart simultaneously.
