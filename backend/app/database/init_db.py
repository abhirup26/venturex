#!/usr/bin/env python3
"""
VentureX database initialisation and reset utilities (SYNTHETIC DEMO DATA).

Commands
--------
python init_db.py init       Create/verify schema and seed demo data if empty.
python init_db.py reset      Delete the existing demo database and re-seed from
                             scratch. Safe for repeated runs; no duplicates.
python init_db.py validate   Run data quality checks and write a report.

The backend data directory is:
    venturex/backend/data/venturex.db
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure the backend package is importable when this script is run directly.
_backend_root = Path(__file__).resolve().parents[1]
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))

from app.database import DB_PATH, DB_DIR, get_connection, seed_data_if_empty  # noqa: E402


def _ensure_dirs() -> None:
    DB_DIR.mkdir(parents=True, exist_ok=True)


def init() -> None:
    _ensure_dirs()
    seed_data_if_empty()
    print(f"Database ready: {DB_PATH}")


def reset() -> None:
    _ensure_dirs()
    if DB_PATH.exists():
        DB_PATH.unlink()
        wal = DB_PATH.with_suffix(".db-wal")
        shm = DB_PATH.with_suffix(".db-shm")
        wal.unlink(missing_ok=True)
        shm.unlink(missing_ok=True)
    with get_connection(autocommit=True) as conn:
        seed_data_if_empty()
    print(f"Database regenerated: {DB_PATH}")


def validate() -> None:
    from app.database.validators import run_checks, write_data_quality_report

    _ensure_dirs()
    if not DB_PATH.exists():
        print("Database missing. Run 'init' or 'reset' first.")
        sys.exit(1)

    report = run_checks()
    out_path = DB_DIR / "reports" / "data_quality_report.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_data_quality_report(report, out_path)
    print(f"Validation complete. Records checked: {report.get('records_checked', 'n/a')}")
    print(f"Report written: {out_path}")

    if not report.get("passed", False):
        print("Validation issues found. See the report for details.")
        sys.exit(1)
    print("All validation checks passed.")
    sys.exit(0)


def main() -> None:
    parser = argparse.ArgumentParser(prog="init_db.py", description="VentureX DB utilities")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Create schema and seed demo data if empty")
    sub.add_parser("reset", help="Delete and re-seed the demo database")
    sub.add_parser("validate", help="Run data quality checks and write a report")

    args = parser.parse_args()
    if args.command == "init":
        init()
    elif args.command == "reset":
        reset()
    elif args.command == "validate":
        validate()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
