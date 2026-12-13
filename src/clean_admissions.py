"""
Hospital Admissions Cleaning, Star Schema Builder, Data Quality Auditor & Analytics Pipeline.

Reads raw EHR admission exports and department capacity tables, applies deterministic
date parsing and edge-case rules (same-day discharges, missing discharge dates,
overlapping stays), validates all 20 manually verified patient cases, builds
Star Schema CSVs + daily bed census snapshot, creates static PNG figures, exports
dashboard_data.js, and writes data_quality_report.md & insights_summary.md.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
import seaborn as sns

DEFAULT_SNAPSHOT_DATE = date(2025, 12, 31)
ACTIVE_LOOKBACK_DAYS = 45  # Missing discharge within 45d of snapshot with Active status = open stay

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REPORTS_DIR = BASE_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
DASHBOARD_DIR = BASE_DIR / "dashboard"


def parse_mixed_date(val: object) -> date | None:
    """Parse mixed EHR date strings ('YYYY-MM-DD', 'MM/DD/YYYY', 'DD-Mon-YYYY') cleanly."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "nat", "none", "null"}:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized date format: {s!r}")


def age_to_group(age: int) -> str:
    if age < 18:
        return "0-17"
    if age < 40:
        return "18-39"
    if age < 65:
        return "40-64"
    return "65+"


def build_dim_date(start_date: date, snapshot_date: date) -> pd.DataFrame:
    rows = []
    cur = start_date
    while cur <= snapshot_date:
        rows.append(
            {
                "date_key": int(cur.strftime("%Y%m%d")),
                "full_date": cur.strftime("%Y-%m-%d"),
                "year_num": cur.year,
                "quarter_num": (cur.month - 1) // 3 + 1,
                "month_num": cur.month,
                "month_name": cur.strftime("%b"),
                "year_month": cur.strftime("%Y-%m"),
                "day_of_month": cur.day,
                "day_name": cur.strftime("%a"),
                "is_weekend": 1 if cur.weekday() >= 5 else 0,
            }
        )
        cur += timedelta(days=1)
    return pd.DataFrame(rows)


def run_pipeline(snapshot_override: date | None = None) -> dict:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)

    raw_df = pd.read_csv(RAW_DIR / "hospital_admissions_raw.csv", dtype=str, keep_default_na=False)
    dept_df = pd.read_csv(RAW_DIR / "departments_beds.csv")
    expected_20_df = pd.read_csv(RAW_DIR / "manual_verification_expected_20.csv", dtype=str, keep_default_na=False)

    raw_row_count = len(raw_df)

    # 1. Exact duplicate admission_id removal
    raw_df["admission_id"] = raw_df["admission_id"].str.strip()
    exact_dup_count = int(raw_df.duplicated(subset=["admission_id"], keep="first").sum())
    df = raw_df.drop_duplicates(subset=["admission_id"], keep="first").copy()

    # 2. Standardize strings & join department master
    df["patient_id"] = df["patient_id"].str.strip()
    df["department_name_clean"] = df["department_name"].str.strip().str.title()
    dept_lookup = {d.lower(): d for d in dept_df["department_name"]}
    df["department_name"] = df["department_name"].str.strip().str.lower().map(dept_lookup)
    if df["department_name"].isna().any():
        bad = df[df["department_name"].isna()]["department_name_clean"].unique().tolist()
        raise ValueError(f"Unmapped departments found: {bad}")

    df = df.merge(
        dept_df[["department_id", "department_name", "licensed_beds", "high_load_threshold_pct", "clinical_service_line"]],
        on="department_name",
        how="left",
    )

    df["patient_age"] = df["patient_age"].astype(int)
    df["patient_gender"] = df["patient_gender"].str.strip().str.upper()
    df["admission_type"] = df["admission_type"].str.strip().str.title()
    df["primary_diagnosis"] = df["primary_diagnosis"].str.strip()
    df["discharge_status_raw"] = df["discharge_status"].str.strip()
    df["insurance_type"] = df["insurance_type"].str.strip()

    # 3. Parse mixed dates & compute dynamic date window
    df["adm_date_obj"] = df["admission_date"].apply(parse_mixed_date)
    df["dis_date_obj"] = df["discharge_date"].apply(parse_mixed_date)

    start_date: date = min(df["adm_date_obj"])
    valid_dis_dates = [d for d in df["dis_date_obj"] if d is not None]
    max_data_date: date = max(list(df["adm_date_obj"]) + valid_dis_dates)
    snapshot_date: date = snapshot_override if snapshot_override is not None else max(DEFAULT_SNAPSHOT_DATE, max_data_date)

    # Track mixed-format date count for audit report
    iso_adm = df["admission_date"].str.match(r"^\d{4}-\d{2}-\d{2}$").sum()
    non_iso_dates_standardized = int(len(df) - iso_adm)

    # 4. Initial status & missing discharge classification
    records = df.to_dict("records")
    for r in records:
        adm_d: date = r["adm_date_obj"]
        dis_d: date | None = r["dis_date_obj"]
        status_raw: str = r["discharge_status_raw"]

        r["is_missing_discharge"] = 1 if dis_d is None else 0
        r["is_same_day_discharge"] = 0
        r["is_overlap_adjusted"] = 0
        r["is_valid_for_metrics"] = 1

        if dis_d is None:
            days_open = (snapshot_date - adm_d).days
            if status_raw.lower() == "active" or days_open <= ACTIVE_LOOKBACK_DAYS:
                r["stay_status"] = "ACTIVE"
                r["eff_dis_obj"] = snapshot_date
                r["los_days"] = None
                r["censored_los_days"] = max(0, days_open)
                r["bed_days_consumed"] = max(1, days_open + 1)  # Occupies bed through snapshot inclusive
                r["dq_flag"] = "ACTIVE_OPEN_STAY"
            else:
                r["stay_status"] = "EXCLUDED"
                r["eff_dis_obj"] = None
                r["los_days"] = None
                r["censored_los_days"] = None
                r["bed_days_consumed"] = 0
                r["is_valid_for_metrics"] = 0
                r["dq_flag"] = "MISSING_DISCHARGE_ANOMALY"
        elif dis_d < adm_d:
            r["stay_status"] = "EXCLUDED"
            r["eff_dis_obj"] = None
            r["los_days"] = None
            r["censored_los_days"] = None
            r["bed_days_consumed"] = 0
            r["is_valid_for_metrics"] = 0
            r["dq_flag"] = "NEGATIVE_LOS_ANOMALY"
        elif dis_d == adm_d:
            r["stay_status"] = "DISCHARGED"
            r["eff_dis_obj"] = dis_d
            r["los_days"] = 0
            r["censored_los_days"] = 0
            r["bed_days_consumed"] = 1
            r["is_same_day_discharge"] = 1
            r["dq_flag"] = "SAME_DAY_DISCHARGE"
        else:
            los = (dis_d - adm_d).days
            r["stay_status"] = "DISCHARGED"
            r["eff_dis_obj"] = dis_d
            r["los_days"] = los
            r["censored_los_days"] = los
            r["bed_days_consumed"] = los
            r["dq_flag"] = "CLEAN"

    # 5. Resolve overlapping stays per patient
    by_patient: dict[str, list[dict]] = {}
    for r in records:
        if r["is_valid_for_metrics"] == 1:
            by_patient.setdefault(r["patient_id"], []).append(r)

    dup_overlap_count = 0
    xfer_overlap_count = 0

    for pat_id, stays in by_patient.items():
        if len(stays) <= 1:
            continue
        stays.sort(key=lambda x: (x["adm_date_obj"], -(x["eff_dis_obj"] - x["adm_date_obj"]).days, x["admission_id"]))
        active_prev = stays[0]
        for cur in stays[1:]:
            prev_adm = active_prev["adm_date_obj"]
            prev_end = active_prev["eff_dis_obj"]
            cur_adm = cur["adm_date_obj"]

            # Overlap occurs if next stay starts strictly before previous ends,
            # or starts on the exact same date when previous is same-day/multi-day
            overlaps = (cur_adm < prev_end) or (cur_adm == prev_adm)
            if not overlaps:
                active_prev = cur
                continue

            if cur["department_id"] == active_prev["department_id"]:
                # Same-department duplicate overlap -> exclude the duplicate stay
                cur["stay_status"] = "EXCLUDED"
                cur["eff_dis_obj"] = None
                cur["los_days"] = None
                cur["censored_los_days"] = None
                cur["bed_days_consumed"] = 0
                cur["is_valid_for_metrics"] = 0
                cur["is_same_day_discharge"] = 0
                cur["dq_flag"] = "DUPLICATE_OVERLAP"
                dup_overlap_count += 1
            else:
                # Cross-department transfer overlap -> truncate prior stay discharge to transfer date
                if cur_adm > prev_adm:
                    active_prev["eff_dis_obj"] = cur_adm
                    active_prev["is_overlap_adjusted"] = 1
                    active_prev["dq_flag"] = "TRANSFER_OVERLAP_ADJUSTED"
                    if active_prev["stay_status"] == "DISCHARGED":
                        new_los = (cur_adm - prev_adm).days
                        active_prev["los_days"] = new_los
                        active_prev["censored_los_days"] = new_los
                        active_prev["bed_days_consumed"] = max(1, new_los)
                    xfer_overlap_count += 1
                    active_prev = cur
                else:
                    # Same start day across departments: keep longer/later stay, exclude duplicate
                    cur["stay_status"] = "EXCLUDED"
                    cur["eff_dis_obj"] = None
                    cur["los_days"] = None
                    cur["bed_days_consumed"] = 0
                    cur["is_valid_for_metrics"] = 0
                    cur["dq_flag"] = "DUPLICATE_OVERLAP"
                    dup_overlap_count += 1

    clean_df = pd.DataFrame(records)
    clean_df = clean_df.sort_values(["adm_date_obj", "admission_id"]).reset_index(drop=True)

    # 6. Build Star Schema tables
    dim_date_df = build_dim_date(start_date, snapshot_date)

    dim_dept_df = dept_df.copy()

    dim_patient_df = (
        clean_df.sort_values("admission_id")
        .drop_duplicates(subset=["patient_id"], keep="first")[["patient_id", "patient_age", "patient_gender", "insurance_type"]]
        .rename(columns={"patient_age": "age", "patient_gender": "gender"})
        .copy()
    )
    dim_patient_df["age_group"] = dim_patient_df["age"].apply(age_to_group)
    dim_patient_df = dim_patient_df[["patient_id", "age", "age_group", "gender", "insurance_type"]].sort_values("patient_id").reset_index(drop=True)

    fact_adm_df = pd.DataFrame(
        {
            "admission_id": clean_df["admission_id"],
            "patient_id": clean_df["patient_id"],
            "department_id": clean_df["department_id"],
            "admission_date_key": clean_df["adm_date_obj"].apply(lambda d: int(d.strftime("%Y%m%d"))),
            "discharge_date_key": clean_df["eff_dis_obj"].apply(lambda d: int(d.strftime("%Y%m%d")) if d is not None else pd.NA),
            "admission_date": clean_df["adm_date_obj"].apply(lambda d: d.strftime("%Y-%m-%d")),
            "discharge_date": clean_df["dis_date_obj"].apply(lambda d: d.strftime("%Y-%m-%d") if d is not None else ""),
            "effective_discharge_date": clean_df["eff_dis_obj"].apply(lambda d: d.strftime("%Y-%m-%d") if d is not None else ""),
            "admission_type": clean_df["admission_type"],
            "primary_diagnosis": clean_df["primary_diagnosis"],
            "stay_status": clean_df["stay_status"],
            "los_days": clean_df["los_days"],
            "censored_los_days": clean_df["censored_los_days"],
            "bed_days_consumed": clean_df["bed_days_consumed"],
            "is_same_day_discharge": clean_df["is_same_day_discharge"],
            "is_missing_discharge": clean_df["is_missing_discharge"],
            "is_overlap_adjusted": clean_df["is_overlap_adjusted"],
            "is_valid_for_metrics": clean_df["is_valid_for_metrics"],
            "dq_flag": clean_df["dq_flag"],
        }
    )

    # 7. Build Daily Bed Census (FACT_DAILY_OCCUPANCY)
    num_days = (snapshot_date - start_date).days + 1
    all_dates = [start_date + timedelta(days=i) for i in range(num_days)]
    dept_ids = dept_df["department_id"].tolist()
    dept_beds_map = dict(zip(dept_df["department_id"], dept_df["licensed_beds"]))
    dept_thresh_map = dict(zip(dept_df["department_id"], dept_df["high_load_threshold_pct"]))

    occ_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    occ_f_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    occ_m_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    adm_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    adm_f_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    adm_m_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    dis_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    dis_f_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    dis_m_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}
    sameday_counts: dict[tuple[date, str], int] = {(d, did): 0 for d in all_dates for did in dept_ids}

    for r in records:
        if r["is_valid_for_metrics"] != 1:
            continue
        did = r["department_id"]
        gender = r["patient_gender"]
        adm_d: date = r["adm_date_obj"]
        eff_dis: date = r["eff_dis_obj"]
        if start_date <= adm_d <= snapshot_date:
            adm_counts[(adm_d, did)] += 1
            if gender == "F":
                adm_f_counts[(adm_d, did)] += 1
            elif gender == "M":
                adm_m_counts[(adm_d, did)] += 1

        if r["stay_status"] == "DISCHARGED":
            if start_date <= eff_dis <= snapshot_date:
                dis_counts[(eff_dis, did)] += 1
                if gender == "F":
                    dis_f_counts[(eff_dis, did)] += 1
                elif gender == "M":
                    dis_m_counts[(eff_dis, did)] += 1
            if r["is_same_day_discharge"] == 1:
                if start_date <= adm_d <= snapshot_date:
                    sameday_counts[(adm_d, did)] += 1
                    occ_counts[(adm_d, did)] += 1
                    if gender == "F":
                        occ_f_counts[(adm_d, did)] += 1
                    elif gender == "M":
                        occ_m_counts[(adm_d, did)] += 1
            else:
                cur = adm_d
                while cur < eff_dis:
                    if start_date <= cur <= snapshot_date:
                        occ_counts[(cur, did)] += 1
                        if gender == "F":
                            occ_f_counts[(cur, did)] += 1
                        elif gender == "M":
                            occ_m_counts[(cur, did)] += 1
                    cur += timedelta(days=1)
        elif r["stay_status"] == "ACTIVE":
            cur = adm_d
            while cur <= snapshot_date:
                if start_date <= cur <= snapshot_date:
                    occ_counts[(cur, did)] += 1
                    if gender == "F":
                        occ_f_counts[(cur, did)] += 1
                    elif gender == "M":
                        occ_m_counts[(cur, did)] += 1
                cur += timedelta(days=1)

    daily_rows = []
    for d in all_dates:
        d_key = int(d.strftime("%Y%m%d"))
        for did in dept_ids:
            occ = occ_counts[(d, did)]
            beds = int(dept_beds_map[did])
            pct = round((occ / beds) * 100.0, 2)
            thresh = float(dept_thresh_map[did])
            daily_rows.append(
                {
                    "date_key": d_key,
                    "full_date": d.strftime("%Y-%m-%d"),
                    "department_id": did,
                    "occupied_beds": occ,
                    "licensed_beds": beds,
                    "occupancy_pct": pct,
                    "admissions_count": adm_counts[(d, did)],
                    "discharges_count": dis_counts[(d, did)],
                    "same_day_count": sameday_counts[(d, did)],
                    "is_high_load_day": 1 if pct >= thresh else 0,
                    "is_critical_peak_day": 1 if pct >= 92.0 else 0,
                }
            )
    fact_daily_df = pd.DataFrame(daily_rows)
    gender_daily_extra = {
        (d.strftime("%Y-%m-%d"), did): {
            "occf": occ_f_counts[(d, did)],
            "occm": occ_m_counts[(d, did)],
            "admf": adm_f_counts[(d, did)],
            "admm": adm_m_counts[(d, did)],
            "disf": dis_f_counts[(d, did)],
            "dism": dis_m_counts[(d, did)],
        }
        for d in all_dates
        for did in dept_ids
    }

    # Save Star Schema & flat cleaned CSVs
    dim_date_df.to_csv(PROCESSED_DIR / "dim_date.csv", index=False)
    dim_dept_df.to_csv(PROCESSED_DIR / "dim_department.csv", index=False)
    dim_patient_df.to_csv(PROCESSED_DIR / "dim_patient.csv", index=False)
    fact_adm_df.to_csv(PROCESSED_DIR / "fact_admissions.csv", index=False)
    fact_daily_df.to_csv(PROCESSED_DIR / "fact_daily_occupancy.csv", index=False)

    admissions_cleaned_flat = fact_adm_df.merge(
        dim_dept_df[["department_id", "department_name", "licensed_beds", "clinical_service_line"]],
        on="department_id",
        how="left",
    ).merge(dim_patient_df, on="patient_id", how="left")
    admissions_cleaned_flat.to_csv(PROCESSED_DIR / "admissions_cleaned.csv", index=False)

    # 8. Verify 20 manually checked patients
    actual_v = fact_adm_df.merge(dim_dept_df[["department_id", "department_name"]], on="department_id", how="left")
    merged_v = expected_20_df.merge(
        actual_v[
            [
                "admission_id",
                "patient_id",
                "stay_status",
                "los_days",
                "bed_days_consumed",
                "dq_flag",
                "effective_discharge_date",
            ]
        ],
        on=["admission_id", "patient_id"],
        how="left",
    )

    def fmt_num(v: object) -> str:
        if pd.isna(v) or v == "":
            return ""
        return str(int(float(v)))

    # If snapshot_date advances beyond 2025-12-31, active open verification stays accumulate days up to snapshot_date
    def dynamic_expected_bed_days(row: pd.Series) -> str:
        if row["expected_stay_status"] == "ACTIVE" and row["stay_status"] == "ACTIVE":
            adm_d = parse_mixed_date(row["admission_date"])
            if adm_d is not None:
                return str(max(1, (snapshot_date - adm_d).days + 1))
        return str(row["expected_bed_days_consumed"])

    merged_v["expected_bed_days_dynamic"] = merged_v.apply(dynamic_expected_bed_days, axis=1)
    merged_v["actual_los_str"] = merged_v["los_days"].apply(fmt_num)
    merged_v["actual_bed_days_str"] = merged_v["bed_days_consumed"].apply(fmt_num)
    merged_v["verification_passed"] = (
        (merged_v["expected_stay_status"] == merged_v["stay_status"])
        & (merged_v["expected_los_days"] == merged_v["actual_los_str"])
        & (merged_v["expected_bed_days_dynamic"] == merged_v["actual_bed_days_str"])
        & (merged_v["expected_dq_flag"] == merged_v["dq_flag"])
    )
    merged_v.to_csv(PROCESSED_DIR / "manual_verification_20_patients.csv", index=False)
    failed_v = merged_v[~merged_v["verification_passed"]]
    if not failed_v.empty:
        raise AssertionError(f"Manual verification failed for rows:\n{failed_v}")

    # 9. Compute summary KPIs
    valid_adm = fact_adm_df[fact_adm_df["is_valid_for_metrics"] == 1]
    discharged_adm = valid_adm[valid_adm["stay_status"] == "DISCHARGED"]
    active_adm = valid_adm[valid_adm["stay_status"] == "ACTIVE"]

    total_occupied_bed_days = int(fact_daily_df["occupied_beds"].sum())
    total_available_bed_days = int(fact_daily_df["licensed_beds"].sum())
    overall_occupancy_pct = round(total_occupied_bed_days / total_available_bed_days * 100.0, 2)
    overall_alos = round(float(discharged_adm["los_days"].mean()), 2)
    inpatient_only_alos = round(float(discharged_adm[discharged_adm["los_days"] >= 1]["los_days"].mean()), 2)
    same_day_count = int((discharged_adm["is_same_day_discharge"] == 1).sum())
    same_day_rate_pct = round(same_day_count / len(discharged_adm) * 100.0, 2)

    # Hospital-wide daily summary for Peak-Load Days
    hosp_daily = (
        fact_daily_df.groupby(["date_key", "full_date"], as_index=False)
        .agg(
            occupied_beds=("occupied_beds", "sum"),
            licensed_beds=("licensed_beds", "sum"),
            admissions_count=("admissions_count", "sum"),
            discharges_count=("discharges_count", "sum"),
            same_day_count=("same_day_count", "sum"),
        )
        .merge(dim_date_df[["date_key", "year_month", "month_name", "month_num", "day_name"]], on="date_key", how="left")
    )
    hosp_daily["occupancy_pct"] = (hosp_daily["occupied_beds"] / hosp_daily["licensed_beds"] * 100.0).round(2)
    hosp_daily["is_high_load_day"] = (hosp_daily["occupancy_pct"] >= 85.0).astype(int)
    hosp_daily["is_critical_peak_day"] = (hosp_daily["occupancy_pct"] >= 92.0).astype(int)

    high_load_days_count = int(hosp_daily["is_high_load_day"].sum())
    critical_peak_days_count = int(hosp_daily["is_critical_peak_day"].sum())
    top_peak_days = hosp_daily.sort_values(["occupancy_pct", "occupied_beds"], ascending=[False, False]).head(15)

    # Department KPI summary
    dept_occ = (
        fact_daily_df.groupby("department_id", as_index=False)
        .agg(occupied_bed_days=("occupied_beds", "sum"), available_bed_days=("licensed_beds", "sum"), dept_high_load_days=("is_high_load_day", "sum"))
        .merge(dim_dept_df, on="department_id", how="left")
    )
    dept_occ["occupancy_pct"] = (dept_occ["occupied_bed_days"] / dept_occ["available_bed_days"] * 100.0).round(2)

    dept_los = (
        discharged_adm.groupby("department_id", as_index=False)
        .agg(
            discharged_stays=("admission_id", "count"),
            alos_days=("los_days", "mean"),
            same_day_discharges=("is_same_day_discharge", "sum"),
        )
    )
    dept_valid = valid_adm.groupby("department_id", as_index=False).agg(valid_admissions=("admission_id", "count"))
    dept_summary = dept_occ.merge(dept_los, on="department_id").merge(dept_valid, on="department_id")
    dept_summary["alos_days"] = dept_summary["alos_days"].round(2)
    dept_summary["bed_turnover_rate"] = (dept_summary["discharged_stays"] / dept_summary["licensed_beds"]).round(1)
    dept_summary = dept_summary.sort_values("occupancy_pct", ascending=False)

    # Monthly KPI summary
    monthly_occ = (
        fact_daily_df.merge(dim_date_df[["date_key", "year_month", "month_num", "month_name"]], on="date_key", how="left")
        .groupby(["year_month", "month_num", "month_name"], as_index=False)
        .agg(
            occupied_bed_days=("occupied_beds", "sum"),
            available_bed_days=("licensed_beds", "sum"),
            admissions=("admissions_count", "sum"),
            discharges=("discharges_count", "sum"),
        )
    )
    monthly_occ["occupancy_pct"] = (monthly_occ["occupied_bed_days"] / monthly_occ["available_bed_days"] * 100.0).round(2)
    dis_with_month = discharged_adm.merge(dim_date_df[["date_key", "year_month"]], left_on="admission_date_key", right_on="date_key", how="left")
    monthly_los = dis_with_month.groupby("year_month", as_index=False).agg(alos_days=("los_days", "mean"))
    monthly_summary = monthly_occ.merge(monthly_los, on="year_month", how="left").sort_values("month_num")
    monthly_summary["alos_days"] = monthly_summary["alos_days"].round(2)

    # 10. Generate static charts
    generate_charts(hosp_daily, dept_summary, monthly_summary, fact_adm_df)

    # 11. Write Data Quality Report & Insights Summary
    dq_counts = fact_adm_df["dq_flag"].value_counts().to_dict()
    metrics = {
        "start_date": start_date.strftime("%Y-%m-%d"),
        "snapshot_date": snapshot_date.strftime("%Y-%m-%d"),
        "total_calendar_days": num_days,
        "raw_records": raw_row_count,
        "exact_duplicates_removed": exact_dup_count,
        "deduplicated_records": len(fact_adm_df),
        "non_iso_dates_standardized": non_iso_dates_standardized,
        "valid_admissions": int(len(valid_adm)),
        "discharged_stays": int(len(discharged_adm)),
        "active_open_stays": int(len(active_adm)),
        "excluded_records": int((fact_adm_df["is_valid_for_metrics"] == 0).sum()),
        "same_day_discharges": same_day_count,
        "same_day_rate_pct": same_day_rate_pct,
        "missing_discharge_anomalies": int(dq_counts.get("MISSING_DISCHARGE_ANOMALY", 0)),
        "duplicate_overlaps_excluded": dup_overlap_count,
        "transfer_overlaps_adjusted": xfer_overlap_count,
        "overall_alos_days": overall_alos,
        "inpatient_only_alos_days": inpatient_only_alos,
        "overall_occupancy_pct": overall_occupancy_pct,
        "high_load_days_ge_85": high_load_days_count,
        "critical_peak_days_ge_92": critical_peak_days_count,
        "manual_verification_cases_passed": int(merged_v["verification_passed"].sum()),
        "manual_verification_cases_total": int(len(merged_v)),
        "dq_breakdown": dq_counts,
    }
    (REPORTS_DIR / "data_quality_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    write_data_quality_report(metrics, merged_v)
    write_insights_summary(metrics, dept_summary, monthly_summary, top_peak_days)

    # 12. Export dashboard_data.js for zero-CORS offline HTML dashboard
    export_dashboard_js(metrics, hosp_daily, fact_daily_df, dim_dept_df, dim_date_df, dim_patient_df, valid_adm, merged_v, dq_counts, gender_daily_extra)

    print(f"Pipeline completed cleanly: {len(valid_adm)} valid admissions | ALOS={overall_alos}d | Occupancy={overall_occupancy_pct}% | Peak-load days (>=85%)={high_load_days_count}")
    print(f"Manual 20-patient verification: {metrics['manual_verification_cases_passed']}/{metrics['manual_verification_cases_total']} rows PASSED")
    return metrics


def generate_charts(
    hosp_daily: pd.DataFrame,
    dept_summary: pd.DataFrame,
    monthly_summary: pd.DataFrame,
    fact_adm_df: pd.DataFrame,
) -> None:
    sns.set_theme(style="whitegrid", palette="deep")
    plt.rcParams["figure.dpi"] = 150

    # Chart 1: Daily Occupancy Trend + Peak-Load Thresholds
    fig, ax = plt.subplots(figsize=(12, 4.8))
    dates = pd.to_datetime(hosp_daily["full_date"])
    ax.plot(dates, hosp_daily["occupancy_pct"], color="#0f4c81", linewidth=1.4, label="Daily Occupancy %")
    ax.axhline(85.0, color="#d97706", linestyle="--", linewidth=1.3, label="High-Load Threshold (85%)")
    ax.axhline(92.0, color="#dc2626", linestyle=":", linewidth=1.4, label="Critical Peak Threshold (92%)")

    peaks = hosp_daily[hosp_daily["occupancy_pct"] >= 85.0]
    ax.scatter(pd.to_datetime(peaks["full_date"]), peaks["occupancy_pct"], color="#dc2626", s=24, zorder=5, label="Peak-Load Days (>=85%)")

    ax.set_title("Hospital-Wide Daily Bed Occupancy % (2025) & Peak-Load Days", fontsize=13, fontweight="bold", pad=12)
    ax.set_ylabel("Bed Occupancy (%)")
    ax.set_ylim(50, max(102, float(hosp_daily["occupancy_pct"].max()) + 4))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.legend(loc="lower right", frameon=True)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "01_daily_occupancy_trend.png")
    plt.close(fig)

    # Chart 2: Department Occupancy % and ALOS
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    ds = dept_summary.sort_values("occupancy_pct", ascending=True)
    colors = ["#dc2626" if v >= 85 else "#0f4c81" if v >= 75 else "#0d9488" for v in ds["occupancy_pct"]]
    ax1.barh(ds["department_name"], ds["occupancy_pct"], color=colors)
    ax1.axvline(85.0, color="#d97706", linestyle="--", linewidth=1.2)
    ax1.set_title("Annual Bed Occupancy % by Department", fontsize=11.5, fontweight="bold")
    ax1.set_xlabel("Bed Occupancy (%)")
    ax1.set_xlim(0, 105)
    for i, v in enumerate(ds["occupancy_pct"]):
        ax1.text(v + 1.2, i, f"{v:.1f}%", va="center", fontsize=9.5, fontweight="bold")

    ds_los = dept_summary.sort_values("alos_days", ascending=True)
    ax2.barh(ds_los["department_name"], ds_los["alos_days"], color="#2563eb")
    ax2.set_title("Average Length of Stay (ALOS) by Department", fontsize=11.5, fontweight="bold")
    ax2.set_xlabel("Average Length of Stay (Days)")
    ax2.set_xlim(0, float(ds_los["alos_days"].max()) + 1.2)
    for i, v in enumerate(ds_los["alos_days"]):
        ax2.text(v + 0.1, i, f"{v:.2f}d", va="center", fontsize=9.5, fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "02_department_occupancy_alos.png")
    plt.close(fig)

    # Chart 3: Monthly Admissions Volume & Occupancy %
    fig, ax1 = plt.subplots(figsize=(11, 4.6))
    bars = ax1.bar(monthly_summary["month_name"], monthly_summary["admissions"], color="#93c5fd", edgecolor="#2563eb", label="Monthly Admissions")
    ax1.set_ylabel("Admissions Count", color="#1e40af")
    ax1.tick_params(axis="y", labelcolor="#1e40af")
    ax1.set_title("Monthly Hospital Admissions Volume vs. Bed Occupancy % (2025)", fontsize=12.5, fontweight="bold", pad=12)

    ax2 = ax1.twinx()
    ax2.plot(monthly_summary["month_name"], monthly_summary["occupancy_pct"], color="#dc2626", marker="o", linewidth=2.2, label="Occupancy %")
    ax2.set_ylabel("Bed Occupancy (%)", color="#dc2626")
    ax2.tick_params(axis="y", labelcolor="#dc2626")
    ax2.set_ylim(55, 100)
    ax2.grid(False)

    for b in bars:
        h = b.get_height()
        ax1.text(b.get_x() + b.get_width() / 2, h + 18, f"{int(h):,}", ha="center", va="bottom", fontsize=8.5, color="#1e3a8a")

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "03_monthly_admissions_occupancy.png")
    plt.close(fig)

    # Chart 4: Data Quality Audit Breakdown
    dq = fact_adm_df["dq_flag"].value_counts()
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    palette = {
        "CLEAN": "#0d9488",
        "SAME_DAY_DISCHARGE": "#2563eb",
        "ACTIVE_OPEN_STAY": "#f59e0b",
        "TRANSFER_OVERLAP_ADJUSTED": "#7c3aed",
        "DUPLICATE_OVERLAP": "#dc2626",
        "MISSING_DISCHARGE_ANOMALY": "#991b1b",
    }
    bar_colors = [palette.get(k, "#64748b") for k in dq.index]
    ax.barh(dq.index, dq.values, color=bar_colors)
    ax.invert_yaxis()
    ax.set_title("Data Quality Audit Classification (Deduplicated Admissions)", fontsize=12, fontweight="bold")
    ax.set_xlabel("Record Count")
    for i, v in enumerate(dq.values):
        ax.text(v + max(dq.values) * 0.012, i, f"{v:,}", va="center", fontsize=9.5, fontweight="bold")
    ax.set_xlim(0, max(dq.values) * 1.15)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "04_data_quality_audit.png")
    plt.close(fig)


def write_data_quality_report(metrics: dict, merged_v: pd.DataFrame) -> None:
    lines = [
        "# Data Quality Report",
        "",
        "Generated automatically by `src/clean_admissions.py`.",
        "",
        "## 1. Pipeline Volume & Reconciliation",
        "",
        "| Stage / Check | Record Count | Action Taken |",
        "| :--- | :---: | :--- |",
        f"| Raw EHR CSV rows ingested | {metrics['raw_records']:,} | Loaded from `data/raw/hospital_admissions_raw.csv` |",
        f"| Exact `admission_id` duplicates removed | {metrics['exact_duplicates_removed']:,} | Dropped exact duplicate rows (`keep='first'`) |",
        f"| Non-ISO date strings standardized | {metrics['non_iso_dates_standardized']:,} | Parsed `MM/DD/YYYY` & `DD-Mon-YYYY` to `YYYY-MM-DD` |",
        f"| Deduplicated admission records | {metrics['deduplicated_records']:,} | Loaded into `FACT_ADMISSIONS` with DQ flags |",
        f"| Valid admissions for KPIs | {metrics['valid_admissions']:,} | `DISCHARGED` + `ACTIVE` stays |",
        f"| Excluded anomaly records | {metrics['excluded_records']:,} | Quarantined from occupancy & ALOS metrics |",
        "",
        "## 2. Edge-Case Audit Summary",
        "",
        "| DQ Flag | Count | Business Rule Applied |",
        "| :--- | :---: | :--- |",
        f"| `CLEAN` | {metrics['dq_breakdown'].get('CLEAN', 0):,} | Standard multi-day discharged stays (`los_days >= 1`) |",
        f"| `SAME_DAY_DISCHARGE` | {metrics['dq_breakdown'].get('SAME_DAY_DISCHARGE', 0):,} | `admission_date == discharge_date` -> `los_days = 0`, `bed_days_consumed = 1` |",
        f"| `ACTIVE_OPEN_STAY` | {metrics['dq_breakdown'].get('ACTIVE_OPEN_STAY', 0):,} | Missing discharge in late Dec 2025 (`Active`) -> censored through `2025-12-31`, `los_days = NULL` |",
        f"| `TRANSFER_OVERLAP_ADJUSTED` | {metrics['dq_breakdown'].get('TRANSFER_OVERLAP_ADJUSTED', 0):,} | Cross-department overlapping stay -> prior stay truncated to transfer admission date |",
        f"| `DUPLICATE_OVERLAP` | {metrics['dq_breakdown'].get('DUPLICATE_OVERLAP', 0):,} | Same-patient same-department overlapping entry -> excluded (`is_valid_for_metrics = 0`) |",
        f"| `MISSING_DISCHARGE_ANOMALY` | {metrics['dq_breakdown'].get('MISSING_DISCHARGE_ANOMALY', 0):,} | Stale missing discharge >45 days without `Active` status -> excluded |",
        "",
        "## 3. Manual Verification (20 Patient Audit)",
        "",
        f"- **Result:** **{metrics['manual_verification_cases_passed']} / {metrics['manual_verification_cases_total']}** patient verification rows matched manual hand calculations (`100% PASS`).",
        "- Full audit log saved to `data/processed/manual_verification_20_patients.csv`.",
        "",
        "| Patient ID | Admission ID | Department | Expected Status | Actual Status | Expected LOS | Actual LOS | DQ Flag | Pass |",
        "| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: |",
    ]
    for _, row in merged_v.iterrows():
        exp_los = row["expected_los_days"] if row["expected_los_days"] != "" else "NULL"
        act_los = row["actual_los_str"] if row["actual_los_str"] != "" else "NULL"
        status_icon = "PASS" if row["verification_passed"] else "FAIL"
        lines.append(
            f"| `{row['patient_id']}` | `{row['admission_id']}` | {row['department_name']} | "
            f"{row['expected_stay_status']} | {row['stay_status']} | {exp_los} | {act_los} | `{row['dq_flag']}` | **{status_icon}** |"
        )
    lines.append("")
    (REPORTS_DIR / "data_quality_report.md").write_text("\n".join(lines), encoding="utf-8")


def write_insights_summary(
    metrics: dict,
    dept_summary: pd.DataFrame,
    monthly_summary: pd.DataFrame,
    top_peak_days: pd.DataFrame,
) -> None:
    busiest_dept = dept_summary.iloc[0]
    lowest_dept = dept_summary.iloc[-1]
    peak_month = monthly_summary.sort_values("occupancy_pct", ascending=False).iloc[0]
    quiet_month = monthly_summary.sort_values("occupancy_pct", ascending=True).iloc[0]
    worst_day = top_peak_days.iloc[0]

    lines = [
        "# Executive Insights Summary",
        "",
        "## 1. Headline Hospital Performance (FY 2025)",
        "",
        f"- **Total Valid Admissions:** `{metrics['valid_admissions']:,}` (`{metrics['discharged_stays']:,}` discharged, `{metrics['active_open_stays']:,}` active as of `2025-12-31`)",
        f"- **Hospital-Wide Bed Occupancy %:** `{metrics['overall_occupancy_pct']:.2f}%` across `165` licensed beds",
        f"- **Average Length of Stay (ALOS):** `{metrics['overall_alos_days']:.2f}` days (`{metrics['inpatient_only_alos_days']:.2f}` days excluding same-day discharges)",
        f"- **Same-Day Discharge Rate:** `{metrics['same_day_rate_pct']:.2f}%` (`{metrics['same_day_discharges']:,}` stays)",
        f"- **Peak-Load Days (>=85% Occupancy):** `{metrics['high_load_days_ge_85']}` days (including `{metrics['critical_peak_days_ge_92']}` critical surge days >=92%)",
        "",
        "## 2. Department Capacity Breakdown",
        "",
        "| Department | Licensed Beds | Valid Admissions | ALOS (Days) | Occupancy % | High-Load Days | Bed Turnover |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for _, r in dept_summary.iterrows():
        lines.append(
            f"| {r['department_name']} | {int(r['licensed_beds'])} | {int(r['valid_admissions']):,} | "
            f"{r['alos_days']:.2f} | **{r['occupancy_pct']:.2f}%** | {int(r['dept_high_load_days'])} | {r['bed_turnover_rate']:.1f}x |"
        )

    lines.extend(
        [
            "",
            f"- **Highest Utilization:** **{busiest_dept['department_name']}** ran at **{busiest_dept['occupancy_pct']:.2f}%** annual occupancy with `{int(busiest_dept['dept_high_load_days'])}` high-load days.",
            f"- **Lowest Utilization:** **{lowest_dept['department_name']}** averaged **{lowest_dept['occupancy_pct']:.2f}%** occupancy, creating buffer capacity for cross-trained step-down overflow.",
            "",
            "## 3. Seasonality & Top Peak-Load Days",
            "",
            f"- **Peak Month:** **{peak_month['month_name']} 2025** reached **{peak_month['occupancy_pct']:.2f}%** occupancy (`{int(peak_month['admissions']):,}` admissions, ALOS `{peak_month['alos_days']:.2f}` days).",
            f"- **Lowest Month:** **{quiet_month['month_name']} 2025** averaged **{quiet_month['occupancy_pct']:.2f}%** occupancy (`{int(quiet_month['admissions']):,}` admissions).",
            f"- **Single Highest Peak Day:** **{worst_day['full_date']} ({worst_day['day_name']})** hit **{worst_day['occupancy_pct']:.2f}%** occupancy (`{int(worst_day['occupied_beds'])} / {int(worst_day['licensed_beds'])}` beds).",
            "",
            "### Top 10 Peak-Load Days",
            "",
            "| Rank | Date | Day | Occupied Beds | Licensed Beds | Occupancy % | Admissions | Discharges |",
            "| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for idx, (_, r) in enumerate(top_peak_days.head(10).iterrows(), start=1):
        lines.append(
            f"| {idx} | `{r['full_date']}` | {r['day_name']} | {int(r['occupied_beds'])} | {int(r['licensed_beds'])} | **{r['occupancy_pct']:.2f}%** | {int(r['admissions_count'])} | {int(r['discharges_count'])} |"
        )

    lines.extend(
        [
            "",
            "## 4. Operational Recommendations",
            "",
            "1. **Pre-position Winter Surge Staffing (Jan, Feb, Nov, Dec):** Schedule float nurses and discharge coordinators during mid-January, mid-November, and mid-December surge windows when occupancy repeatedly crosses 85–92%.",
            "2. **Accelerate Morning Discharges in High-Load Units:** Shifting even 15% of General Medicine and Cardiology discharges before 11:00 AM reduces Emergency boarding during peak days.",
            "3. **Automate EHR Transfer Reconciliation:** Enforce automated discharge-timestamp closure upon inter-department transfer to eliminate the transfer-overlap distortion caught during data cleaning.",
            "",
        ]
    )
    (REPORTS_DIR / "insights_summary.md").write_text("\n".join(lines), encoding="utf-8")


def export_dashboard_js(
    metrics: dict,
    hosp_daily: pd.DataFrame,
    fact_daily_df: pd.DataFrame,
    dim_dept_df: pd.DataFrame,
    dim_date_df: pd.DataFrame,
    dim_patient_df: pd.DataFrame,
    valid_adm: pd.DataFrame,
    merged_v: pd.DataFrame,
    dq_counts: dict,
    gender_daily_extra: dict,
) -> None:
    """Export compact pre-aggregated + filterable dataset for dashboard/index.html."""
    # Daily occupancy by department + date (compact tuples with gender splits for instant cross-filtering!)
    daily_merged = fact_daily_df.merge(
        dim_date_df[["date_key", "year_month", "month_num", "month_name", "day_name"]],
        on="date_key",
        how="left",
    ).merge(dim_dept_df[["department_id", "department_name"]], on="department_id", how="left")

    daily_records = []
    for r in daily_merged.itertuples(index=False):
        gx = gender_daily_extra[(r.full_date, r.department_id)]
        daily_records.append(
            {
                "d": r.full_date,
                "ym": r.year_month,
                "m": int(r.month_num),
                "mn": r.month_name,
                "dn": r.day_name,
                "did": r.department_id,
                "dept": r.department_name,
                "occ": int(r.occupied_beds),
                "occf": int(gx["occf"]),
                "occm": int(gx["occm"]),
                "beds": int(r.licensed_beds),
                "adm": int(r.admissions_count),
                "admf": int(gx["admf"]),
                "admm": int(gx["admm"]),
                "dis": int(r.discharges_count),
                "disf": int(gx["disf"]),
                "dism": int(gx["dism"]),
                "sd": int(r.same_day_count),
            }
        )

    # Department x Month x AdmissionType x Gender aggregate for exact ALOS & admission slicing!
    adm_enriched = (
        valid_adm.merge(
            dim_date_df[["date_key", "year_month", "month_num", "month_name"]],
            left_on="admission_date_key",
            right_on="date_key",
            how="left",
        )
        .merge(dim_dept_df[["department_id", "department_name"]], on="department_id", how="left")
        .merge(dim_patient_df[["patient_id", "gender"]], on="patient_id", how="left")
    )

    adm_grouped = (
        adm_enriched.groupby(["year_month", "month_num", "month_name", "department_id", "department_name", "admission_type", "gender", "stay_status"], as_index=False)
        .agg(
            stays=("admission_id", "count"),
            los_sum=("los_days", lambda s: float(s.dropna().sum())),
            discharged_cnt=("los_days", lambda s: int(s.notna().sum())),
            same_day_cnt=("is_same_day_discharge", "sum"),
        )
    )
    adm_cubes = [
        {
            "ym": r.year_month,
            "m": int(r.month_num),
            "mn": r.month_name,
            "did": r.department_id,
            "dept": r.department_name,
            "at": r.admission_type,
            "g": r.gender,
            "st": r.stay_status,
            "n": int(r.stays),
            "los": round(float(r.los_sum), 2),
            "dc": int(r.discharged_cnt),
            "sd": int(r.same_day_cnt),
        }
        for r in adm_grouped.itertuples(index=False)
    ]

    # Top diagnoses by department
    diag_grouped = (
        adm_enriched.groupby(["department_name", "primary_diagnosis"], as_index=False)
        .agg(stays=("admission_id", "count"), alos=("los_days", "mean"))
        .sort_values(["department_name", "stays"], ascending=[True, False])
    )
    diagnoses = [
        {
            "dept": r.department_name,
            "diag": r.primary_diagnosis,
            "n": int(r.stays),
            "alos": round(float(r.alos), 2) if pd.notna(r.alos) else 0.0,
        }
        for r in diag_grouped.itertuples(index=False)
    ]

    # Verification 20-patient audit rows
    verif_rows = [
        {
            "pat": r.patient_id,
            "adm": r.admission_id,
            "dept": r.department_name,
            "adm_d": r.admission_date,
            "dis_d": r.raw_discharge_date or "NULL",
            "status": r.stay_status,
            "exp_los": r.expected_los_days if r.expected_los_days != "" else "NULL",
            "act_los": r.actual_los_str if r.actual_los_str != "" else "NULL",
            "bed_days": r.actual_bed_days_str,
            "flag": r.dq_flag,
            "pass": bool(r.verification_passed),
            "note": r.manual_calculation_notes,
        }
        for r in merged_v.itertuples(index=False)
    ]

    payload = {
        "start_date": metrics["start_date"],
        "snapshot_date": metrics["snapshot_date"],
        "departments": dim_dept_df.to_dict("records"),
        "dq_summary": {
            "raw_records": metrics["raw_records"],
            "exact_duplicates_removed": metrics["exact_duplicates_removed"],
            "non_iso_dates_standardized": metrics["non_iso_dates_standardized"],
            "deduplicated_records": metrics["deduplicated_records"],
            "valid_admissions": metrics["valid_admissions"],
            "excluded_records": metrics["excluded_records"],
            "breakdown": dq_counts,
        },
        "daily": daily_records,
        "adm_cubes": adm_cubes,
        "diagnoses": diagnoses,
        "verification_20": verif_rows,
    }

    js_text = "window.HOSPITAL_DATA = " + json.dumps(payload, separators=(",", ":")) + ";\n"
    (DASHBOARD_DIR / "dashboard_data.js").write_text(js_text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean hospital admissions and build Star Schema & dashboard data.")
    parser.add_argument(
        "--snapshot-date",
        default=None,
        help="Optional reporting snapshot date (YYYY-MM-DD or 'today'). Defaults to max(2025-12-31, latest date in CSV).",
    )
    args = parser.parse_args()
    snap_arg: date | None = None
    if args.snapshot_date:
        snap_arg = date.today() if args.snapshot_date.lower() == "today" else date.fromisoformat(args.snapshot_date)
    run_pipeline(snapshot_override=snap_arg)
