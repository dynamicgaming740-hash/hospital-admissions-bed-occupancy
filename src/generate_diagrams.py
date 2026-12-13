"""Generate a clean Star Schema visual diagram PNG in docs/star_schema_diagram.png."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_PATH = BASE_DIR / "docs" / "star_schema_diagram.png"


def draw_table(ax, x, y, w, h, title, fields, header_color="#0f4c81", body_color="#f8fafc"):
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.04", linewidth=1.5, edgecolor=header_color, facecolor=body_color)
    ax.add_patch(box)
    hdr_h = 0.52
    hdr = FancyBboxPatch((x, y + h - hdr_h), w, hdr_h, boxstyle="round,pad=0.02,rounding_size=0.04", linewidth=1.5, edgecolor=header_color, facecolor=header_color)
    ax.add_patch(hdr)
    ax.text(x + w / 2, y + h - hdr_h / 2, title, ha="center", va="center", color="white", fontsize=10.5, fontweight="bold")
    step = (h - hdr_h - 0.15) / max(len(fields), 1)
    for i, f in enumerate(fields):
        ax.text(x + 0.14, y + h - hdr_h - 0.22 - i * step, f, ha="left", va="center", color="#1e293b", fontsize=8.6, family="monospace")


def main():
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(13, 7.6), dpi=160)
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    ax.text(6.5, 7.25, "Hospital Admissions & Bed Occupancy — Star Schema", ha="center", va="center", fontsize=14.5, fontweight="bold", color="#0f172a")

    # Dimensions
    draw_table(ax, 0.4, 4.4, 3.0, 2.3, "DIM_DATE", [
        "PK  date_key (YYYYMMDD)",
        "    full_date (DATE)",
        "    year_num / quarter_num",
        "    month_num / month_name",
        "    year_month / is_weekend",
    ], header_color="#0d9488")

    draw_table(ax, 0.4, 0.7, 3.0, 2.3, "DIM_DEPARTMENT", [
        "PK  department_id",
        "    department_name",
        "    licensed_beds",
        "    high_load_threshold_pct",
        "    clinical_service_line",
    ], header_color="#0d9488")

    draw_table(ax, 9.5, 4.4, 3.1, 2.3, "DIM_PATIENT", [
        "PK  patient_id",
        "    age",
        "    age_group",
        "    gender",
        "    insurance_type",
    ], header_color="#0d9488")

    # Facts
    draw_table(ax, 4.4, 3.7, 4.1, 3.0, "FACT_ADMISSIONS (Episode Grain)", [
        "PK  admission_id",
        "FK  patient_id / department_id",
        "FK  admission_date_key / discharge_date_key",
        "    admission_date / effective_discharge_date",
        "    stay_status / admission_type",
        "    los_days / bed_days_consumed",
        "    is_same_day / is_valid_for_metrics / dq_flag",
    ], header_color="#0f4c81")

    draw_table(ax, 4.4, 0.5, 4.1, 2.6, "FACT_DAILY_OCCUPANCY (Daily Census)", [
        "PK,FK date_key",
        "PK,FK department_id",
        "      occupied_beds / licensed_beds",
        "      occupancy_pct",
        "      admissions_count / discharges_count",
        "      is_high_load_day / is_critical_peak_day",
    ], header_color="#1d4ed8")

    # Connectors
    arrow_kw = dict(arrowstyle="-|>", lw=1.6, color="#475569")
    ax.annotate("", xy=(4.35, 5.5), xytext=(3.45, 5.5), arrowprops=arrow_kw)  # DIM_DATE -> FACT_ADMISSIONS
    ax.annotate("", xy=(4.35, 2.2), xytext=(3.45, 5.0), arrowprops=arrow_kw)  # DIM_DATE -> FACT_DAILY
    ax.annotate("", xy=(4.35, 4.4), xytext=(3.45, 2.1), arrowprops=arrow_kw)  # DIM_DEPT -> FACT_ADMISSIONS
    ax.annotate("", xy=(4.35, 1.5), xytext=(3.45, 1.5), arrowprops=arrow_kw)  # DIM_DEPT -> FACT_DAILY
    ax.annotate("", xy=(8.55, 5.5), xytext=(9.45, 5.5), arrowprops=arrow_kw)  # DIM_PATIENT -> FACT_ADMISSIONS

    fig.tight_layout()
    fig.savefig(OUT_PATH)
    plt.close(fig)
    print(f"Saved diagram -> {OUT_PATH}")


if __name__ == "__main__":
    main()
