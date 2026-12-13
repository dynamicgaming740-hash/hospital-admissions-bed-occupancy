"""
Daily Hospital Operations Helper: Admit, Discharge, Transfer & Refresh Dates.

Updates data/raw/hospital_admissions_raw.csv cleanly whenever new patients
arrive, active patients are discharged, or the reporting snapshot date advances,
and automatically re-runs the Python cleaning pipeline + SQL verification so
all Star Schema CSVs, reports, and dashboard/dashboard_data.js stay up to date.

Examples:
  # 1. Admit a new active patient today (or on a specific date):
  python src/update_patient_record.py admit --patient PAT-20001 --dept "Cardiology" --adm-date 2026-01-02 --type Emergency --diagnosis "Atrial Fibrillation" --age 64 --gender M

  # 2. Discharge an existing active patient (same-day or multi-day):
  python src/update_patient_record.py discharge --admission ADM-12345 --dis-date 2026-01-05

  # 3. Recompute all dates & KPIs as of a new reporting snapshot date:
  python src/update_patient_record.py refresh --snapshot-date 2026-01-05
"""

from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

from clean_admissions import run_pipeline
from run_sql_verification import verify_sql

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CSV = BASE_DIR / "data" / "raw" / "hospital_admissions_raw.csv"
DEPT_CSV = BASE_DIR / "data" / "raw" / "departments_beds.csv"


def load_raw() -> tuple[list[str], list[dict]]:
    with RAW_CSV.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def save_raw(fieldnames: list[str], rows: list[dict]) -> None:
    with RAW_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def next_admission_id(rows: list[dict]) -> str:
    max_num = 10000
    for r in rows:
        aid = r["admission_id"].strip()
        if aid.startswith("ADM-") and aid[4:].isdigit():
            max_num = max(max_num, int(aid[4:]))
    return f"ADM-{max_num + 1:05d}"


def valid_departments() -> dict[str, str]:
    with DEPT_CSV.open("r", newline="", encoding="utf-8") as f:
        return {r["department_name"].lower(): r["department_name"] for r in csv.DictReader(f)}


def parse_date_arg(val: str) -> str:
    if val.lower() == "today":
        return date.today().strftime("%Y-%m-%d")
    return date.fromisoformat(val).strftime("%Y-%m-%d")


def cmd_admit(args: argparse.Namespace) -> None:
    fieldnames, rows = load_raw()
    depts = valid_departments()
    dept_key = args.dept.strip().lower()
    if dept_key not in depts:
        raise ValueError(f"Unknown department {args.dept!r}. Choose from: {list(depts.values())}")

    adm_id = args.admission or next_admission_id(rows)
    adm_d = parse_date_arg(args.adm_date)
    dis_d = parse_date_arg(args.dis_date) if args.dis_date else ""
    dis_status = "Discharged" if dis_d else "Active"

    rows.append(
        {
            "admission_id": adm_id,
            "patient_id": args.patient.strip(),
            "department_name": depts[dept_key],
            "admission_date": adm_d,
            "discharge_date": dis_d,
            "admission_type": args.type.strip().title(),
            "primary_diagnosis": args.diagnosis.strip(),
            "discharge_status": dis_status,
            "patient_age": str(args.age),
            "patient_gender": args.gender.strip().upper(),
            "insurance_type": args.insurance.strip(),
        }
    )
    save_raw(fieldnames, rows)
    print(f"Added admission {adm_id} for {args.patient} ({depts[dept_key]}, admit={adm_d}, status={dis_status}).")


def cmd_discharge(args: argparse.Namespace) -> None:
    fieldnames, rows = load_raw()
    dis_d = parse_date_arg(args.dis_date)
    updated = 0
    for r in rows:
        if r["admission_id"].strip() == args.admission.strip():
            r["discharge_date"] = dis_d
            r["discharge_status"] = "Discharged"
            updated += 1
    if updated == 0:
        raise ValueError(f"Admission ID {args.admission!r} not found in {RAW_CSV}")
    save_raw(fieldnames, rows)
    print(f"Updated {updated} row(s) for {args.admission}: discharge_date={dis_d}, status=Discharged.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Update patient admissions/discharges and refresh all pipeline outputs.")
    sub = parser.add_subparsers(dest="action", required=True)

    p_admit = sub.add_parser("admit", help="Record a new patient admission (active or same-day/discharged)")
    p_admit.add_argument("--patient", required=True, help="Patient ID (e.g., PAT-20001)")
    p_admit.add_argument("--dept", required=True, help="Department name (e.g., 'Cardiology')")
    p_admit.add_argument("--adm-date", required=True, help="Admission date (YYYY-MM-DD or 'today')")
    p_admit.add_argument("--dis-date", default="", help="Optional discharge date (YYYY-MM-DD or 'today'); leave blank for Active stay")
    p_admit.add_argument("--admission", default="", help="Optional explicit admission ID")
    p_admit.add_argument("--type", default="Emergency", choices=["Emergency", "Elective", "Urgent"])
    p_admit.add_argument("--diagnosis", default="General Observation")
    p_admit.add_argument("--age", type=int, default=50)
    p_admit.add_argument("--gender", default="M", choices=["M", "F", "O"])
    p_admit.add_argument("--insurance", default="Private PPO")
    p_admit.add_argument("--snapshot-date", default=None, help="Optional snapshot date override (YYYY-MM-DD or 'today')")

    p_dis = sub.add_parser("discharge", help="Record a discharge date for an existing active admission")
    p_dis.add_argument("--admission", required=True, help="Admission ID (e.g., ADM-12345)")
    p_dis.add_argument("--dis-date", required=True, help="Discharge date (YYYY-MM-DD or 'today')")
    p_dis.add_argument("--snapshot-date", default=None, help="Optional snapshot date override (YYYY-MM-DD or 'today')")

    p_ref = sub.add_parser("refresh", help="Re-run cleaning, reports, dashboard data & SQL checks")
    p_ref.add_argument("--snapshot-date", default=None, help="Snapshot date (YYYY-MM-DD or 'today')")

    args = parser.parse_args()
    if args.action == "admit":
        cmd_admit(args)
    elif args.action == "discharge":
        cmd_discharge(args)

    snap_override: date | None = None
    if getattr(args, "snapshot_date", None):
        snap_override = date.fromisoformat(parse_date_arg(args.snapshot_date))

    run_pipeline(snapshot_override=snap_override)
    verify_sql()


if __name__ == "__main__":
    main()
