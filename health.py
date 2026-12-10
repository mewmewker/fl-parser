import logging
import os
from datetime import datetime, timezone

from database import ROOT, SessionLocal
from models import ParserHealth

log = logging.getLogger(__name__)
COLLECTION = "collection"


def check_alerts():
    threshold = max(1, int(os.getenv("HEALTH_ALERT_THRESHOLD", "3")))
    path = ROOT / os.getenv("ALERTS_LOG", "alerts.log")
    with SessionLocal() as db:
        history = db.query(ParserHealth).filter(ParserHealth.strategy == COLLECTION)
        for (source,) in history.with_entities(ParserHealth.source).distinct():
            runs = history.filter(ParserHealth.source == source).order_by(ParserHealth.id.desc())
            last_ok = runs.filter(ParserHealth.success.is_(True)).first()
            if not last_ok:
                continue
            recent = runs.filter(ParserHealth.id > last_ok.id).limit(threshold).all()
            if len(recent) < threshold:
                continue
            marker = f"(последний успешный цикл {last_ok.id})."
            message = (
                f"[{datetime.now(timezone.utc).isoformat()}] {source}: "
                f"не менее {threshold} последовательных ошибок сбора {marker}"
            )
            try:
                if path.exists() and marker in path.read_text(encoding="utf-8"):
                    continue
                with path.open("a", encoding="utf-8") as file:
                    file.write(message + "\n")
                log.warning("%s", message)
            except OSError:
                log.exception("Could not write alerts to %s", path)
