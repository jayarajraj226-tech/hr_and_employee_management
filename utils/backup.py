
import sqlite3
from pathlib import Path
from datetime import datetime

# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Database location
DATABASE_PATH = BASE_DIR / "database" / "workforce.db"

# Backup folder
BACKUP_DIR = BASE_DIR / "database" / "backups"


def create_backup():

    if not DATABASE_PATH.exists():
        raise FileNotFoundError("Database file not found.")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_path = BACKUP_DIR / f"workforce_backup_{timestamp}.db"

    source = sqlite3.connect(str(DATABASE_PATH))
    destination = sqlite3.connect(str(backup_path))

    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    return backup_path
