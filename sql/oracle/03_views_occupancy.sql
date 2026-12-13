-- ============================================================================
-- Oracle SQL Views: Admissions Enrichment, Daily Bed Census & Peak-Load Views
-- ============================================================================

-- 1. Enriched Admissions View (joins Department, Patient, Calendar attributes)
CREATE OR REPLACE VIEW VW_ADMISSIONS_ENRICHED AS
SELECT
    f.admission_id,
    f.patient_id,
    p.age,
    p.age_group,
    p.gender,
    p.insurance_type,
    f.department_id,
    dept.department_name,
    dept.clinical_service_line,
    dept.licensed_beds,
    f.admission_date,
    f.discharge_date,
    f.effective_discharge_date,
    dt.year_month,
    dt.month_num,
    dt.month_name,
    dt.quarter_num,
    f.admission_type,
    f.primary_diagnosis,
    f.stay_status,
    f.los_days,
    f.censored_los_days,
    f.bed_days_consumed,
    f.is_same_day_discharge,
    f.is_missing_discharge,
    f.is_overlap_adjusted,
    f.is_valid_for_metrics,
    f.dq_flag
FROM FACT_ADMISSIONS f
JOIN DIM_DEPARTMENT dept ON f.department_id = dept.department_id
JOIN DIM_PATIENT p ON f.patient_id = p.patient_id
JOIN DIM_DATE dt ON f.admission_date_key = dt.date_key;

-- 2. SQL-Computed Daily Bed Census View (Recomputes occupancy directly from FACT_ADMISSIONS)
--    Demonstrates interval expansion in Oracle SQL against DIM_DATE without pre-aggregation.
CREATE OR REPLACE VIEW VW_DAILY_OCCUPANCY_FROM_ADMISSIONS AS
SELECT
    dt.date_key,
    dt.full_date,
    dt.year_month,
    dt.month_name,
    dt.day_name,
    dept.department_id,
    dept.department_name,
    dept.licensed_beds,
    NVL(occ.occupied_beds, 0) AS occupied_beds,
    ROUND(NVL(occ.occupied_beds, 0) * 100.0 / dept.licensed_beds, 2) AS occupancy_pct,
    CASE
        WHEN ROUND(NVL(occ.occupied_beds, 0) * 100.0 / dept.licensed_beds, 2) >= dept.high_load_threshold_pct
        THEN 1 ELSE 0
    END AS is_high_load_day
FROM DIM_DATE dt
CROSS JOIN DIM_DEPARTMENT dept
LEFT JOIN (
    SELECT
        d.date_key,
        f.department_id,
        COUNT(*) AS occupied_beds
    FROM DIM_DATE d
    JOIN FACT_ADMISSIONS f
      ON f.is_valid_for_metrics = 1
     AND (
            (f.stay_status = 'DISCHARGED' AND f.is_same_day_discharge = 1 AND d.full_date = f.admission_date)
         OR (f.stay_status = 'DISCHARGED' AND f.is_same_day_discharge = 0 AND d.full_date >= f.admission_date AND d.full_date < f.effective_discharge_date)
         OR (f.stay_status = 'ACTIVE' AND d.full_date >= f.admission_date AND d.full_date <= DATE '2025-12-31')
     )
    GROUP BY d.date_key, f.department_id
) occ
  ON occ.date_key = dt.date_key
 AND occ.department_id = dept.department_id;

-- 3. Department x Month KPI Summary View (ALOS + Occupancy % + Turnover)
CREATE OR REPLACE VIEW VW_DEPARTMENT_MONTHLY_KPIS AS
WITH occ_agg AS (
    SELECT
        dt.year_month,
        dt.month_num,
        dt.month_name,
        o.department_id,
        SUM(o.occupied_beds) AS occupied_bed_days,
        SUM(o.licensed_beds) AS available_bed_days,
        SUM(o.admissions_count) AS total_admissions,
        SUM(o.discharges_count) AS total_discharges,
        SUM(o.is_high_load_day) AS high_load_days
    FROM FACT_DAILY_OCCUPANCY o
    JOIN DIM_DATE dt ON o.date_key = dt.date_key
    GROUP BY dt.year_month, dt.month_num, dt.month_name, o.department_id
),
los_agg AS (
    SELECT
        dt.year_month,
        f.department_id,
        ROUND(AVG(f.los_days), 2) AS alos_days,
        SUM(f.is_same_day_discharge) AS same_day_discharges
    FROM FACT_ADMISSIONS f
    JOIN DIM_DATE dt ON f.admission_date_key = dt.date_key
    WHERE f.is_valid_for_metrics = 1
      AND f.stay_status = 'DISCHARGED'
    GROUP BY dt.year_month, f.department_id
)
SELECT
    o.year_month,
    o.month_num,
    o.month_name,
    d.department_id,
    d.department_name,
    d.licensed_beds,
    o.total_admissions,
    o.total_discharges,
    NVL(l.same_day_discharges, 0) AS same_day_discharges,
    l.alos_days,
    ROUND(o.occupied_bed_days * 100.0 / o.available_bed_days, 2) AS occupancy_pct,
    o.high_load_days,
    ROUND(o.total_discharges / d.licensed_beds, 2) AS monthly_bed_turnover
FROM occ_agg o
JOIN DIM_DEPARTMENT d ON o.department_id = d.department_id
LEFT JOIN los_agg l ON l.year_month = o.year_month AND l.department_id = o.department_id;

-- 4. Hospital-Wide Peak-Load Days View
CREATE OR REPLACE VIEW VW_PEAK_LOAD_DAYS AS
SELECT
    dt.full_date,
    dt.year_month,
    dt.month_name,
    dt.day_name,
    SUM(o.occupied_beds) AS occupied_beds,
    SUM(o.licensed_beds) AS licensed_beds,
    ROUND(SUM(o.occupied_beds) * 100.0 / SUM(o.licensed_beds), 2) AS occupancy_pct,
    SUM(o.admissions_count) AS admissions_count,
    SUM(o.discharges_count) AS discharges_count,
    DENSE_RANK() OVER (
        ORDER BY ROUND(SUM(o.occupied_beds) * 100.0 / SUM(o.licensed_beds), 2) DESC,
                 SUM(o.occupied_beds) DESC
    ) AS peak_rank
FROM FACT_DAILY_OCCUPANCY o
JOIN DIM_DATE dt ON o.date_key = dt.date_key
GROUP BY dt.full_date, dt.year_month, dt.month_name, dt.day_name
HAVING ROUND(SUM(o.occupied_beds) * 100.0 / SUM(o.licensed_beds), 2) >= 85.00;
