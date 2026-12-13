"""
One-command end-to-end pipeline runner.
Runs dataset generation, Python cleaning + Star Schema export, diagram generation,
and SQLite-backed SQL parity verification.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run_step(label: str, script: Path) -> None:
    print(f"\n==> {label}: {script.name}")
    subprocess.run([sys.executable, str(script)], check=True)


def main() -> None:
    run_step("1/4 Generating raw dataset & 20-patient verification baseline", ROOT / "src" / "generate_dataset.py")
    run_step("2/4 Running Python cleaning, Star Schema & report generation", ROOT / "src" / "clean_admissions.py")
    run_step("3/4 Generating Star Schema diagram PNG", ROOT / "src" / "generate_diagrams.py")
    run_step("4/4 Running SQL parity & overlap verification", ROOT / "src" / "run_sql_verification.py")
    print("\nAll 4 pipeline stages completed with 0 errors.")
    print(f"Open the interactive dashboard: {ROOT / 'dashboard' / 'index.html'}")


if __name__ == "__main__":
    main()
