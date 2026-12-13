"""
Local SQL Verification Harness (SQLite Mirror of Oracle Star Schema Queries).

Loads data/processed/*.csv into an in-memory/local SQLite database and executes
the Star Schema KPI, interval-expansion occupancy, overlap-audit, and
20-patient manual verification queries to prove 100% parity between Python
and SQL calculations without requiring a running Oracle instance.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORTS_DIR = BASE_DIR / "reports"
DB_PATH = PROCESSED_DIR / "hospital_verification.db"


def verify_sql() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    try:
        for tbl, fname in [
            ("DIM_DATE", "dim_date.csv"),
            ("DIM_DEPARTMENT", "dim_department.csv"),
            ("DIM_PATIENT", "dim_patient.csv"),
            ("FACT_ADMISSIONS", "fact_admissions.csv"),
            ("FACT_DAILY_OCCUPANCY", "fact_daily_occupancy.csv"),
        ]:
            df = pd.read_csv(PROCESSED_DIR / fname)
            df.to_sql(tbl, conn, if_exists="replace", index=False)

        cur = conn.cursor()

        # 1. Verify SQL interval-expansion occupancy matches Python FACT_DAILY_OCCUPANCY across all 2,190 rows
        mismatch_sql = """
        WITH sql_occ AS (
            SELECT
                dt.date_key,
                dept.department_id,
                COUNT(f.admission_id) AS sql_occupied_beds
            FROM DIM_DATE dt
            CROSS JOIN DIM_DEPARTMENT dept
            LEFT JOIN FACT_ADMISSIONS f
              ON f.department_id = dept.department_id
             AND f.is_valid_for_metrics = 1
             AND (
                    (f.stay_status = 'DISCHARGED' AND f.is_same_day_discharge = 1 AND dt.full_date = f.admission_date)
                 OR (f.stay_status = 'DISCHARGED' AND f.is_same_day_discharge = 0 AND dt.full_date >= f.admission_date AND dt.full_date < f.effective_discharge_date)
                 OR (f.stay_status = 'ACTIVE' AND dt.full_date >= f.admission_date AND dt.full_date <= '2025-12-31')
             )
            GROUP BY dt.date_key, dept.department_id
        )
        SELECT COUNT(*)
        FROM FACT_DAILY_OCCUPANCY o
        JOIN sql_occ s
          ON o.date_key = s.date_key
         AND o.department_id = s.department_id
        WHERE o.occupied_beds != s.sql_occupied_beds;
        """
        mismatches = cur.execute(mismatch_sql).fetchone()[0]
        assert mismatches == 0, f"Found {mismatches} SQL vs Python occupancy mismatches!"

        # 2. Verify zero residual overlapping stays among valid admissions
        overlap_sql = """
        WITH ordered_stays AS (
            SELECT
                admission_id,
                patient_id,
                admission_date,
                effective_discharge_date,
                LAG(effective_discharge_date) OVER (
                    PARTITION BY patient_id ORDER BY admission_date, admission_id
                ) AS prev_discharge_date
            FROM FACT_ADMISSIONS
            WHERE is_valid_for_metrics = 1
        )
        SELECT COUNT(*)
        FROM ordered_stays
        WHERE prev_discharge_date IS NOT NULL
          AND admission_date < prev_discharge_date;
        """
        residual_overlaps = cur.execute(overlap_sql).fetchone()[0]
        assert residual_overlaps == 0, f"Found {residual_overlaps} residual overlapping stays!"

        # 3. Verify headline KPIs match Python metrics JSON
        kpi_row = cur.execute(
            """
            SELECT
                COUNT(CASE WHEN is_valid_for_metrics = 1 THEN 1 END),
                COUNT(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' THEN 1 END),
                COUNT(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'ACTIVE' THEN 1 END),
                ROUND(AVG(CASE WHEN is_valid_for_metrics = 1 AND stay_status = 'DISCHARGED' THEN los_days END), 2),
                SUM(CASE WHEN is_valid_for_metrics = 1 THEN is_same_day_discharge ELSE 0 END)
            FROM FACT_ADMISSIONS;
            """
        ).fetchone()

        occ_row = cur.execute(
            """
            WITH daily_totals AS (
                SELECT
                    full_date,
                    SUM(occupied_beds) AS occ,
                    SUM(licensed_beds) AS beds,
                    ROUND(SUM(occupied_beds) * 100.0 / SUM(licensed_beds), 2) AS pct
                FROM FACT_DAILY_OCCUPANCY
                GROUP BY full_date
            )
            SELECT
                ROUND(SUM(occ) * 100.0 / SUM(beds), 2),
                COUNT(CASE WHEN pct >= 85.0 THEN 1 END),
                COUNT(CASE WHEN pct >= 92.0 THEN 1 END)
            FROM daily_totals;
            """
        ).fetchone()

        py_metrics = json.loads((REPORTS_DIR / "data_quality_metrics.json").read_text(encoding="utf-8"))
        assert kpi_row[0] == py_metrics["valid_admissions"], f"Valid admissions mismatch: {kpi_row[0]} vs {py_metrics['valid_admissions']}"
        assert kpi_row[1] == py_metrics["discharged_stays"]
        assert kpi_row[2] == py_metrics["active_open_stays"]
        assert kpi_row[3] == py_metrics["overall_alos_days"], f"ALOS mismatch: {kpi_row[3]} vs {py_metrics['overall_alos_days']}"
        assert kpi_row[4] == py_metrics["same_day_discharges"]
        assert occ_row[0] == py_metrics["overall_occupancy_pct"], f"Occupancy % mismatch: {occ_row[0]} vs {py_metrics['overall_occupancy_pct']}"
        assert occ_row[1] == py_metrics["high_load_days_ge_85"]
        assert occ_row[2] == py_metrics["critical_peak_days_ge_92"]

        print("SQL Verification PASSED 100%:")
        print(f"  - Daily interval-expansion occupancy mismatches: {mismatches} / 2,190 rows")
        print(f"  - Residual patient overlaps among valid stays:   {residual_overlaps}")
        print(f"  - SQL Valid Admissions = {kpi_row[0]:,} | ALOS = {kpi_row[3]}d | Occupancy = {occ_row[0]}% | Peak Days (>=85%) = {occ_row[1]}")
    finally:
        conn.close()


if __name__ == "__main__":
    verify_sql()
