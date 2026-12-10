import sqlite3
from contextlib import closing
from datetime import datetime
import logging
from pathlib import Path

from database import ROOT, database_url, is_sqlite

log = logging.getLogger(__name__)

def backup_db():
    if not is_sqlite or not database_url.database or not Path(database_url.database).is_file():
        return
    directory = ROOT / "backups"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = directory / f"freelance_{stamp}.db"
    temporary = destination.with_suffix(".tmp")
    try:
        directory.mkdir(exist_ok=True)
        with closing(sqlite3.connect(database_url.database)) as origin:
            with closing(sqlite3.connect(temporary)) as target:
                origin.backup(target)
        temporary.replace(destination)
        log.info("DB backup saved: %s", destination)
        for old in sorted(directory.glob("freelance_*.db"))[:-7]:
            old.unlink()
    except (OSError, sqlite3.Error):
        log.exception("Database backup failed")
    finally:
        temporary.unlink(missing_ok=True)
