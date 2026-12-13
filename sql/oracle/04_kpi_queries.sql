-- ============================================================================
-- Oracle SQL Analytical KPI & Data-Quality Audit Queries
-- ============================================================================

-- Q1. Executive Hospital-Wide KPIs (FY 2025)
SELECT
    COUNT(CASE WHEN is_valid_for_metrics = 1 THEN 1 END) AS total_valid_admissions,
    COUNT(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' THEN 1 END) AS discharged_stays,
    COUNT(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'ACTIVE' THEN 1 END) AS active_open_stays,
    ROUND(AVG(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' THEN los_days END), 2) AS alos_days,
    ROUND(AVG(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' AND los_days >= 1 THEN los_days END), 2) AS inpatient_only_alos_days,
    SUM(CASE WHEN is_valid_for_metrics = 1 THEN is_same_day_discharge ELSE 0 END) AS same_day_discharges,
    ROUND(
        SUM(CASE WHEN is_valid_for_metrics = 1 THEN is_same_day_discharge ELSE 0 END) * 100.0 /
        NULLIF(COUNT(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' THEN 1 END), 0),
        2
    ) AS same_day_rate_pct
FROM FACT_ADMISSIONS;

-- Q2. Hospital-Wide Annual Bed Occupancy % & Peak-Load Day Counts
WITH daily_totals AS (
    SELECT
        full_date,
        SUM(occupied_beds) AS occupied_beds,
        SUM(licensed_beds) AS licensed_beds,
        ROUND(SUM(occupied_beds) * 100.0 / SUM(licensed_beds), 2) AS occupancy_pct
    FROM FACT_DAILY_OCCUPANCY
    GROUP BY full_date
)
SELECT
    ROUND(SUM(occupied_beds) * 100.0 / SUM(licensed_beds), 2) AS overall_occupancy_pct,
    COUNT(CASE WHEN occupancy_pct >= 85.00 THEN 1 END) AS high_load_days_ge_85,
    COUNT(CASE WHEN occupancy_pct >= 92.00 THEN 1 END) AS critical_peak_days_ge_92
FROM daily_totals;

-- Q3. Department-Level ALOS, Occupancy %, High-Load Days & Bed Turnover
SELECT
    d.department_id,
    d.department_name,
    d.licensed_beds,
    COUNT(CASE WHEN f.is_valid_for_metrics = 1 THEN 1 END) AS valid_admissions,
    ROUND(AVG(CASE WHEN f.is_valid_for_metrics = 1 AND f.stay_status = 'DISCHARGED' THEN f.los_days END), 2) AS alos_days,
    occ.occupancy_pct,
    occ.high_load_days,
    ROUND(COUNT(CASE WHEN f.is_valid_for_metrics = 1 AND f.stay_status = 'DISCHARGED' THEN 1 END) / d.licensed_beds, 1) AS bed_turnover_rate
FROM DIM_DEPARTMENT d
LEFT JOIN FACT_ADMISSIONS f ON d.department_id = f.department_id
LEFT JOIN (
    SELECT
        department_id,
        ROUND(SUM(occupied_beds) * 100.0 / SUM(licensed_beds), 2) AS occupancy_pct,
        SUM(is_high_load_day) AS high_load_days
    FROM FACT_DAILY_OCCUPANCY
    GROUP BY department_id
) occ ON occ.department_id = d.department_id
GROUP BY d.department_id, d.department_name, d.licensed_beds, occ.occupancy_pct, occ.high_load_days
ORDER BY occ.occupancy_pct DESC;

-- Q4. Monthly Admissions, ALOS & Bed Occupancy % Trend
SELECT
    year_month,
    month_name,
    SUM(total_admissions) AS total_admissions,
    SUM(total_discharges) AS total_discharges,
    ROUND(SUM(occupied_bed_days) * 100.0 / SUM(available_bed_days), 2) AS occupancy_pct
FROM (
    SELECT
        dt.year_month,
        dt.month_num,
        dt.month_name,
        o.occupied_beds AS occupied_bed_days,
        o.licensed_beds AS available_bed_days,
        o.admissions_count AS total_admissions,
        o.discharges_count AS total_discharges
    FROM FACT_DAILY_OCCUPANCY o
    JOIN DIM_DATE dt ON o.date_key = dt.date_key
)
GROUP BY year_month, month_num, month_name
ORDER BY month_num;

-- Q5. Top 15 Peak-Load Days
SELECT *
FROM VW_PEAK_LOAD_DAYS
WHERE peak_rank <= 15
ORDER BY peak_rank, full_date;

-- Q6. Overlapping Stay Detection Audit Query (Using Window Function LAG)
WITH ordered_stays AS (
    SELECT
        admission_id,
        patient_id,
        department_id,
        admission_date,
        effective_discharge_date,
        dq_flag,
        LAG(admission_id) OVER (PARTITION BY patient_id ORDER BY admission_date, admission_id) AS prev_admission_id,
        LAG(effective_discharge_date) OVER (PARTITION BY patient_id ORDER BY admission_date, admission_id) AS prev_discharge_date
    FROM FACT_ADMISSIONS
    WHERE is_valid_for_metrics = 1
)
SELECT *
FROM ordered_stays
WHERE prev_discharge_date IS NOT NULL
  AND admission_date < prev_discharge_date;

-- Q7. Data Quality Flag Breakdown
SELECT
    dq_flag,
    stay_status,
    is_valid_for_metrics,
    COUNT(*) AS record_count
FROM FACT_ADMISSIONS
GROUP BY dq_flag, stay_status, is_valid_for_metrics
ORDER BY record_count DESC;
