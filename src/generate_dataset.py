"""
Synthetic Hospital Admissions & Bed Capacity Dataset Generator.

Generates realistic 2025 raw EHR admission exports with deliberate, documented
data quality edge cases:
  1. Same-day discharges (admission_date == discharge_date)
  2. Missing discharge dates (valid active Dec-2025 stays + stale anomalies)
  3. Overlapping stays (same-department duplicates + cross-department transfers)
  4. Mixed date formats, whitespace/casing inconsistencies, exact duplicate rows
  5. 20 hand-designed verification patients (PAT-V001..PAT-V020) with exact
     manually calculated expected Length of Stay (LOS) and status.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SNAPSHOT_DATE = date(2025, 12, 31)
START_DATE = date(2025, 1, 1)

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

DEPARTMENTS = [
    {
        "department_id": "DEPT-01",
        "department_name": "General Medicine",
        "licensed_beds": 45,
        "high_load_threshold_pct": 85.0,
        "clinical_service_line": "Medical",
        "mean_los": 4.6,
        "daily_rate": 7.6,
    },
    {
        "department_id": "DEPT-02",
        "department_name": "Cardiology",
        "licensed_beds": 25,
        "high_load_threshold_pct": 85.0,
        "clinical_service_line": "Cardiac",
        "mean_los": 4.3,
        "daily_rate": 4.5,
    },
    {
        "department_id": "DEPT-03",
        "department_name": "Orthopedics",
        "licensed_beds": 20,
        "high_load_threshold_pct": 85.0,
        "clinical_service_line": "Surgical",
        "mean_los": 3.9,
        "daily_rate": 3.8,
    },
    {
        "department_id": "DEPT-04",
        "department_name": "Neurology",
        "licensed_beds": 35,
        "high_load_threshold_pct": 85.0,
        "clinical_service_line": "Neurosciences",
        "mean_los": 4.1,
        "daily_rate": 6.5,
    },
    {
        "department_id": "DEPT-05",
        "department_name": "Emergency",
        "licensed_beds": 20,
        "high_load_threshold_pct": 85.0,
        "clinical_service_line": "Emergency Care",
        "mean_los": 3.3,
        "daily_rate": 4.9,
    },
    {
        "department_id": "DEPT-06",
        "department_name": "Pediatrics",
        "licensed_beds": 20,
        "high_load_threshold_pct": 80.0,
        "clinical_service_line": "Pediatric",
        "mean_los": 2.8,
        "daily_rate": 4.6,
    },
]

DIAGNOSES_BY_DEPT = {
    "General Medicine": [
        "Community-Acquired Pneumonia",
        "Acute Gastroenteritis",
        "Uncontrolled Diabetes Mellitus",
        "Sepsis Observation",
        "COPD Exacerbation",
    ],
    "Cardiology": [
        "Acute Coronary Syndrome",
        "Congestive Heart Failure",
        "Atrial Fibrillation",
        "Hypertensive Crisis",
        "Syncope Evaluation",
    ],
    "Orthopedics": [
        "Femoral Neck Fracture",
        "Total Knee Arthroplasty",
        "Lumbar Disc Herniation",
        "Ankle ORIF",
        "Shoulder Rotator Cuff Repair",
    ],
    "Neurology": [
        "Acute Ischemic Stroke",
        "Status Epilepticus",
        "Multiple Sclerosis Flare",
        "Severe Migraine Observation",
        "Guillain-Barre Monitoring",
    ],
    "Emergency": [
        "Acute Respiratory Failure",
        "Septic Shock",
        "Polytrauma Stabilization",
        "Acute Chest Pain Evaluation",
        "Severe Diabetic Ketoacidosis",
    ],
    "Pediatrics": [
        "Pediatric Bronchiolitis",
        "Febrile Seizure",
        "Acute Asthma Exacerbation",
        "Pediatric Dehydration",
        "Viral Croup",
    ],
}

ADMISSION_TYPES = ["Emergency", "Elective", "Urgent"]
INSURANCE_TYPES = ["Medicare", "Medicaid", "Private PPO", "Self-Pay"]
GENDERS = ["F", "M"]


def format_messy_date(d: date | None, rng: random.Random) -> str:
    """Format a date with realistic mixed EHR date formats."""
    if d is None:
        return ""
    roll = rng.random()
    if roll < 0.78:
        return d.strftime("%Y-%m-%d")
    if roll < 0.90:
        return d.strftime("%m/%d/%Y")
    return d.strftime("%d-%b-%Y")


def format_messy_dept(name: str, rng: random.Random) -> str:
    """Introduce occasional whitespace or casing variations."""
    roll = rng.random()
    if roll < 0.86:
        return name
    if roll < 0.92:
        return f"  {name.lower()} "
    if roll < 0.96:
        return name.upper()
    return f"{name}  "


def seasonal_multiplier(d: date) -> float:
    """Seasonal admission demand curve with winter peaks & mid-Jan/Nov/Dec surge days."""
    month_factor = {
        1: 1.12,
        2: 1.09,
        3: 1.01,
        4: 0.96,
        5: 0.94,
        6: 0.92,
        7: 0.93,
        8: 0.95,
        9: 0.99,
        10: 1.03,
        11: 1.09,
        12: 1.11,
    }[d.month]
    # Deliberate multi-day surge windows to produce clear, realistic Peak-Load Days (85% - 99%)
    surge_windows = [
        (date(2025, 1, 14), date(2025, 1, 20), 1.16),
        (date(2025, 2, 10), date(2025, 2, 15), 1.15),
        (date(2025, 11, 17), date(2025, 11, 23), 1.15),
        (date(2025, 12, 12), date(2025, 12, 20), 1.16),
    ]
    for start, end, mult in surge_windows:
        if start <= d <= end:
            return month_factor * mult
    # Slight weekday bump (Mon-Thu higher elective admissions)
    if d.weekday() < 4:
        return month_factor * 1.03
    return month_factor * 0.94


def build_verification_patients() -> tuple[list[dict], list[dict]]:
    """
    Create 20 hand-crafted verification patients (PAT-V001..PAT-V020) covering
    every business rule and edge case, along with their exact expected outputs.
    """
    raw_rows: list[dict] = []
    expected_rows: list[dict] = []

    def add_case(
        adm_id: str,
        pat_id: str,
        dept: str,
        adm_d: date,
        dis_d: date | None,
        adm_type: str,
        diag: str,
        dis_status: str,
        age: int,
        gender: str,
        insurance: str,
        exp_status: str,
        exp_los: int | None,
        exp_bed_days: int,
        exp_dq_flag: str,
        notes: str,
    ) -> None:
        raw_rows.append(
            {
                "admission_id": adm_id,
                "patient_id": pat_id,
                "department_name": dept,
                "admission_date": adm_d.strftime("%Y-%m-%d"),
                "discharge_date": dis_d.strftime("%Y-%m-%d") if dis_d else "",
                "admission_type": adm_type,
                "primary_diagnosis": diag,
                "discharge_status": dis_status,
                "patient_age": age,
                "patient_gender": gender,
                "insurance_type": insurance,
            }
        )
        expected_rows.append(
            {
                "patient_id": pat_id,
                "admission_id": adm_id,
                "department_name": dept,
                "admission_date": adm_d.strftime("%Y-%m-%d"),
                "raw_discharge_date": dis_d.strftime("%Y-%m-%d") if dis_d else "",
                "expected_stay_status": exp_status,
                "expected_los_days": "" if exp_los is None else exp_los,
                "expected_bed_days_consumed": exp_bed_days,
                "expected_dq_flag": exp_dq_flag,
                "manual_calculation_notes": notes,
            }
        )

    # 1-10: Standard multi-day discharged stays across all 6 departments
    standard_cases = [
        ("ADM-V001", "PAT-V001", "General Medicine", date(2025, 1, 5), date(2025, 1, 9), "Emergency", "Community-Acquired Pneumonia", 4, 4, "2025-01-09 - 2025-01-05 = 4 days"),
        ("ADM-V002", "PAT-V002", "Neurology", date(2025, 2, 1), date(2025, 2, 4), "Elective", "Multiple Sclerosis Flare", 3, 3, "2025-02-04 - 2025-02-01 = 3 days"),
        ("ADM-V003", "PAT-V003", "Cardiology", date(2025, 3, 10), date(2025, 3, 16), "Emergency", "Congestive Heart Failure", 6, 6, "2025-03-16 - 2025-03-10 = 6 days"),
        ("ADM-V004", "PAT-V004", "Emergency", date(2025, 4, 2), date(2025, 4, 7), "Emergency", "Acute Respiratory Failure", 5, 5, "2025-04-07 - 2025-04-02 = 5 days"),
        ("ADM-V005", "PAT-V005", "Orthopedics", date(2025, 5, 12), date(2025, 5, 13), "Elective", "Ankle ORIF", 1, 1, "2025-05-13 - 2025-05-12 = 1 day"),
        ("ADM-V006", "PAT-V006", "Pediatrics", date(2025, 6, 18), date(2025, 6, 20), "Urgent", "Pediatric Bronchiolitis", 2, 2, "2025-06-20 - 2025-06-18 = 2 days"),
        ("ADM-V007", "PAT-V007", "General Medicine", date(2025, 7, 1), date(2025, 7, 15), "Emergency", "Sepsis Observation", 14, 14, "2025-07-15 - 2025-07-01 = 14 days"),
        ("ADM-V008", "PAT-V008", "Neurology", date(2025, 8, 8), date(2025, 8, 13), "Urgent", "Acute Ischemic Stroke", 5, 5, "2025-08-13 - 2025-08-08 = 5 days"),
        ("ADM-V009", "PAT-V009", "Cardiology", date(2025, 9, 20), date(2025, 9, 22), "Elective", "Atrial Fibrillation", 2, 2, "2025-09-22 - 2025-09-20 = 2 days"),
        ("ADM-V010", "PAT-V010", "Orthopedics", date(2025, 10, 4), date(2025, 10, 11), "Elective", "Total Knee Arthroplasty", 7, 7, "2025-10-11 - 2025-10-04 = 7 days"),
    ]
    for idx, (adm_id, pat_id, dept, adm_d, dis_d, atype, diag, los, bdays, note) in enumerate(standard_cases):
        add_case(
            adm_id, pat_id, dept, adm_d, dis_d, atype, diag, "Discharged",
            32 + idx * 4, GENDERS[idx % 2], INSURANCE_TYPES[idx % 4],
            "DISCHARGED", los, bdays, "CLEAN", note,
        )

    # 11-13: Same-day discharges (LOS = 0, bed_days_consumed = 1)
    same_day_cases = [
        ("ADM-V011", "PAT-V011", "Emergency", date(2025, 3, 25), "Emergency", "Acute Chest Pain Evaluation"),
        ("ADM-V012", "PAT-V012", "Pediatrics", date(2025, 6, 4), "Urgent", "Viral Croup"),
        ("ADM-V013", "PAT-V013", "Neurology", date(2025, 9, 11), "Elective", "Severe Migraine Observation"),
    ]
    for idx, (adm_id, pat_id, dept, adm_d, atype, diag) in enumerate(same_day_cases):
        add_case(
            adm_id, pat_id, dept, adm_d, adm_d, atype, diag, "Discharged",
            25 + idx * 10, GENDERS[idx % 2], INSURANCE_TYPES[idx % 4],
            "DISCHARGED", 0, 1, "SAME_DAY_DISCHARGE",
            f"Same-day admit & discharge on {adm_d}: LOS=0, bed_days=1",
        )

    # 14-15: Active open stays (missing discharge date in late Dec 2025)
    add_case(
        "ADM-V014", "PAT-V014", "General Medicine", date(2025, 12, 26), None,
        "Emergency", "COPD Exacerbation", "Active", 67, "M", "Medicare",
        "ACTIVE", None, 6, "ACTIVE_OPEN_STAY",
        "Missing discharge (Active); censored Dec 26..31 = 6 occupied days, LOS=NULL",
    )
    add_case(
        "ADM-V015", "PAT-V015", "Cardiology", date(2025, 12, 29), None,
        "Urgent", "Acute Coronary Syndrome", "Active", 59, "F", "Private PPO",
        "ACTIVE", None, 3, "ACTIVE_OPEN_STAY",
        "Missing discharge (Active); censored Dec 29..31 = 3 occupied days, LOS=NULL",
    )

    # 16: Stale missing discharge anomaly (mid-year, not Active -> excluded)
    add_case(
        "ADM-V016", "PAT-V016", "General Medicine", date(2025, 4, 15), None,
        "Emergency", "Uncontrolled Diabetes Mellitus", "", 51, "M", "Medicaid",
        "EXCLUDED", None, 0, "MISSING_DISCHARGE_ANOMALY",
        "Stale missing discharge >45d before snapshot with blank status -> excluded",
    )

    # 17-18: Duplicate overlap (same patient, same department -> 2nd excluded)
    add_case(
        "ADM-V017A", "PAT-V017", "Cardiology", date(2025, 5, 2), date(2025, 5, 7),
        "Emergency", "Congestive Heart Failure", "Discharged", 72, "M", "Medicare",
        "DISCHARGED", 5, 5, "CLEAN",
        "Primary stay May 2..May 7 kept (LOS=5)",
    )
    add_case(
        "ADM-V017B", "PAT-V017", "Cardiology", date(2025, 5, 3), date(2025, 5, 7),
        "Emergency", "Congestive Heart Failure", "Discharged", 72, "M", "Medicare",
        "EXCLUDED", None, 0, "DUPLICATE_OVERLAP",
        "Same-dept overlapping duplicate May 3..May 7 -> excluded",
    )
    add_case(
        "ADM-V018A", "PAT-V018", "Neurology", date(2025, 8, 18), date(2025, 8, 22),
        "Elective", "Status Epilepticus", "Discharged", 40, "F", "Private PPO",
        "DISCHARGED", 4, 4, "CLEAN",
        "Primary stay Aug 18..Aug 22 kept (LOS=4)",
    )
    add_case(
        "ADM-V018B", "PAT-V018", "Neurology", date(2025, 8, 19), date(2025, 8, 21),
        "Elective", "Status Epilepticus", "Discharged", 40, "F", "Private PPO",
        "EXCLUDED", None, 0, "DUPLICATE_OVERLAP",
        "Same-dept overlapping duplicate Aug 19..Aug 21 -> excluded",
    )

    # 19-20: Transfer overlap (same patient, different departments -> prior truncated)
    add_case(
        "ADM-V019A", "PAT-V019", "Emergency", date(2025, 10, 10), date(2025, 10, 14),
        "Emergency", "Polytrauma Stabilization", "Discharged", 45, "M", "Private PPO",
        "DISCHARGED", 2, 2, "TRANSFER_OVERLAP_ADJUSTED",
        "Overlapped next dept admit Oct 12 -> discharge truncated Oct 14 -> Oct 12 (LOS=2)",
    )
    add_case(
        "ADM-V019B", "PAT-V019", "Orthopedics", date(2025, 10, 12), date(2025, 10, 17),
        "Urgent", "Femoral Neck Fracture", "Discharged", 45, "M", "Private PPO",
        "DISCHARGED", 5, 5, "CLEAN",
        "Post-transfer stay Oct 12..Oct 17 (LOS=5)",
    )
    add_case(
        "ADM-V020A", "PAT-V020", "Emergency", date(2025, 11, 3), date(2025, 11, 6),
        "Emergency", "Acute Chest Pain Evaluation", "Discharged", 63, "F", "Medicare",
        "DISCHARGED", 1, 1, "TRANSFER_OVERLAP_ADJUSTED",
        "Overlapped next dept admit Nov 4 -> discharge truncated Nov 6 -> Nov 4 (LOS=1)",
    )
    add_case(
        "ADM-V020B", "PAT-V020", "Cardiology", date(2025, 11, 4), date(2025, 11, 9),
        "Urgent", "Acute Coronary Syndrome", "Discharged", 63, "F", "Medicare",
        "DISCHARGED", 5, 5, "CLEAN",
        "Post-transfer stay Nov 4..Nov 9 (LOS=5)",
    )

    return raw_rows, expected_rows


def generate_all() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    np_rng = np.random.default_rng(42)

    # 1. Write departments_beds.csv
    dept_path = RAW_DIR / "departments_beds.csv"
    with dept_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "department_id",
                "department_name",
                "licensed_beds",
                "high_load_threshold_pct",
                "clinical_service_line",
            ],
        )
        writer.writeheader()
        for d in DEPARTMENTS:
            writer.writerow(
                {k: d[k] for k in ["department_id", "department_name", "licensed_beds", "high_load_threshold_pct", "clinical_service_line"]}
            )

    # 2. Generate bulk synthetic admissions across 2025
    raw_rows, expected_20 = build_verification_patients()
    adm_seq = 1001
    pat_seq = 1001

    # Track non-verification patient pool so some patients return legitimately (non-overlapping)
    returning_patients: list[tuple[str, int, str, str, date]] = []

    for day_offset in range(365):
        cur_date = START_DATE + timedelta(days=day_offset)
        mult = seasonal_multiplier(cur_date)

        for dept in DEPARTMENTS:
            dept_name = dept["department_name"]
            expected_count = dept["daily_rate"] * mult
            n_adm = int(np_rng.poisson(expected_count))

            for _ in range(n_adm):
                adm_id = f"ADM-{adm_seq:05d}"
                adm_seq += 1

                # 12% chance of non-overlapping returning patient
                if returning_patients and rng.random() < 0.12:
                    cand = rng.choice(returning_patients)
                    if (cur_date - cand[4]).days >= 14:
                        pat_id, age, gender, insurance, _ = cand
                    else:
                        pat_id = f"PAT-{pat_seq:05d}"
                        pat_seq += 1
                        age = int(rng.randint(1, 17) if dept_name == "Pediatrics" else rng.randint(22, 89))
                        gender = rng.choice(GENDERS)
                        insurance = rng.choice(INSURANCE_TYPES)
                else:
                    pat_id = f"PAT-{pat_seq:05d}"
                    pat_seq += 1
                    age = int(rng.randint(1, 17) if dept_name == "Pediatrics" else rng.randint(22, 89))
                    gender = rng.choice(GENDERS)
                    insurance = rng.choice(INSURANCE_TYPES)

                # Same-day discharge (~4.5% of bulk admissions, higher in Emergency & General Medicine)
                same_day_prob = 0.065 if dept_name in {"Emergency", "General Medicine"} else 0.035
                if cur_date <= date(2025, 12, 28) and rng.random() < same_day_prob:
                    dis_date: date | None = cur_date
                    dis_status = "Discharged"
                else:
                    # Gamma distribution around department mean LOS (min 1 day)
                    los = max(1, int(round(np_rng.gamma(shape=2.2, scale=dept["mean_los"] / 2.2))))
                    los = min(los, 22)
                    tentative_dis = cur_date + timedelta(days=los)
                    if tentative_dis > SNAPSHOT_DATE:
                        dis_date = None
                        dis_status = "Active"
                    else:
                        dis_date = tentative_dis
                        dis_status = "Discharged"

                adm_type = (
                    "Emergency"
                    if dept_name == "Emergency"
                    else rng.choices(ADMISSION_TYPES, weights=[0.52, 0.30, 0.18], k=1)[0]
                )
                diag = rng.choice(DIAGNOSES_BY_DEPT[dept_name])

                raw_rows.append(
                    {
                        "admission_id": adm_id,
                        "patient_id": pat_id,
                        "department_name": format_messy_dept(dept_name, rng),
                        "admission_date": format_messy_date(cur_date, rng),
                        "discharge_date": format_messy_date(dis_date, rng),
                        "admission_type": adm_type,
                        "primary_diagnosis": diag,
                        "discharge_status": dis_status,
                        "patient_age": age,
                        "patient_gender": gender,
                        "insurance_type": insurance,
                    }
                )

                last_busy = dis_date if dis_date is not None else SNAPSHOT_DATE
                if len(returning_patients) < 600:
                    returning_patients.append((pat_id, age, gender, insurance, last_busy))

    # 3. Inject additional realistic anomalies (beyond verification set)
    # 3a. 5 extra stale missing discharge anomalies mid-year
    for i in range(5):
        adm_id = f"ADM-{adm_seq:05d}"
        adm_seq += 1
        pat_id = f"PAT-{pat_seq:05d}"
        pat_seq += 1
        d_adm = date(2025, 2 + i * 2, 10 + i)
        dept = DEPARTMENTS[i % len(DEPARTMENTS)]["department_name"]
        raw_rows.append(
            {
                "admission_id": adm_id,
                "patient_id": pat_id,
                "department_name": dept,
                "admission_date": d_adm.strftime("%Y-%m-%d"),
                "discharge_date": "",
                "admission_type": "Emergency",
                "primary_diagnosis": rng.choice(DIAGNOSES_BY_DEPT[dept]),
                "discharge_status": "" if i % 2 == 0 else "Unknown",
                "patient_age": rng.randint(30, 78),
                "patient_gender": rng.choice(GENDERS),
                "insurance_type": rng.choice(INSURANCE_TYPES),
            }
        )

    # 3b. 6 extra duplicate-overlap stays (same patient, same dept)
    clean_candidates = [r for r in raw_rows if r["admission_id"].startswith("ADM-0") and r["discharge_date"] and r["admission_date"] != r["discharge_date"]]
    for i in range(6):
        src = clean_candidates[50 + i * 120]
        # Only pick YYYY-MM-DD clean dates for simple offset arithmetic
        if len(src["admission_date"]) == 10 and src["admission_date"][4] == "-" and len(src["discharge_date"]) == 10 and src["discharge_date"][4] == "-":
            adm_d = date.fromisoformat(src["admission_date"])
            dis_d = date.fromisoformat(src["discharge_date"])
            if (dis_d - adm_d).days >= 2:
                dup = dict(src)
                dup["admission_id"] = f"ADM-{adm_seq:05d}"
                adm_seq += 1
                dup["admission_date"] = (adm_d + timedelta(days=1)).strftime("%Y-%m-%d")
                raw_rows.append(dup)

    # 3c. 6 extra cross-department transfer overlaps
    for i in range(6):
        src = clean_candidates[90 + i * 140]
        if len(src["admission_date"]) == 10 and src["admission_date"][4] == "-" and len(src["discharge_date"]) == 10 and src["discharge_date"][4] == "-":
            adm_d = date.fromisoformat(src["admission_date"])
            dis_d = date.fromisoformat(src["discharge_date"])
            if (dis_d - adm_d).days >= 3:
                other_depts = [d["department_name"] for d in DEPARTMENTS if d["department_name"].lower() != src["department_name"].strip().lower()]
                new_dept = other_depts[i % len(other_depts)]
                xfer_adm = adm_d + timedelta(days=2)
                xfer_dis = xfer_adm + timedelta(days=3)
                if xfer_dis <= SNAPSHOT_DATE:
                    raw_rows.append(
                        {
                            "admission_id": f"ADM-{adm_seq:05d}",
                            "patient_id": src["patient_id"],
                            "department_name": new_dept,
                            "admission_date": xfer_adm.strftime("%Y-%m-%d"),
                            "discharge_date": xfer_dis.strftime("%Y-%m-%d"),
                            "admission_type": "Urgent",
                            "primary_diagnosis": rng.choice(DIAGNOSES_BY_DEPT[new_dept]),
                            "discharge_status": "Discharged",
                            "patient_age": src["patient_age"],
                            "patient_gender": src["patient_gender"],
                            "insurance_type": src["insurance_type"],
                        }
                    )
                    adm_seq += 1

    # 3d. 4 exact duplicate admission_id rows
    for i in range(4):
        raw_rows.append(dict(raw_rows[100 + i * 75]))

    # Shuffle bulk rows slightly while keeping deterministic order
    rng.shuffle(raw_rows)

    raw_path = RAW_DIR / "hospital_admissions_raw.csv"
    fieldnames = [
        "admission_id",
        "patient_id",
        "department_name",
        "admission_date",
        "discharge_date",
        "admission_type",
        "primary_diagnosis",
        "discharge_status",
        "patient_age",
        "patient_gender",
        "insurance_type",
    ]
    with raw_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(raw_rows)

    exp_path = RAW_DIR / "manual_verification_expected_20.csv"
    with exp_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "patient_id",
                "admission_id",
                "department_name",
                "admission_date",
                "raw_discharge_date",
                "expected_stay_status",
                "expected_los_days",
                "expected_bed_days_consumed",
                "expected_dq_flag",
                "manual_calculation_notes",
            ],
        )
        writer.writeheader()
        writer.writerows(expected_20)

    print(f"Generated {len(raw_rows)} raw admission records -> {raw_path}")
    print(f"Generated 20 manual verification patient cases ({len(expected_20)} rows) -> {exp_path}")


if __name__ == "__main__":
    generate_all()
