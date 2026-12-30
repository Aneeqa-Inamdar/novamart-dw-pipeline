"""Seed a new Compose database, run ETL, and serve the local dashboard."""

import os
import subprocess
import sys

from src.db_manager import DatabaseManager


def main():
    with DatabaseManager().transaction(readonly=True) as cursor:
        cursor.execute("SELECT EXISTS(SELECT 1 FROM novamart_oltp.orders)")
        seeded = bool(cursor.fetchone()[0])
    if not seeded:
        subprocess.run([sys.executable, "-m", "scripts.generate_data"], check=True)
    subprocess.run([sys.executable, "-m", "src.main"], check=True)
    os.execv(sys.executable, [
        sys.executable, "-m", "streamlit", "run", "dashboard.py",
        "--server.address=0.0.0.0", "--server.headless=true",
    ])


if __name__ == "__main__":
    main()
