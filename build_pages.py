import asyncio
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select

from collectors import ALL_COLLECTORS
from database import ROOT, SessionLocal, engine, ensure_schema, is_sqlite
from health import COLLECTION
from main import collect_one, get_collectors, get_sources, get_stats, is_enabled, visible_orders
from models import Order, ParserHealth
from order_data import as_utc
from schemas import OrderResponse

STATE_DB = ROOT / ".pages-state" / "orders.db"
OUTPUT = ROOT / "_site"
RETENTION_DAYS = 30


async def build():
    if not is_sqlite or Path(engine.url.database or "").resolve() != STATE_DB:
        raise SystemExit("Set DATABASE_URL=sqlite:///./.pages-state/orders.db")

    STATE_DB.parent.mkdir(exist_ok=True)
    ensure_schema()
    await asyncio.gather(*(collect_one(collector) for collector in ALL_COLLECTORS if is_enabled(collector)))

    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    with SessionLocal.begin() as db:
        expired = select(Order.id).where(Order.created_at < cutoff)
        db.query(Order).filter(Order.duplicate_of_id.in_(expired)).update(
            {Order.is_duplicate: False, Order.duplicate_of_id: None},
        )
        db.query(Order).filter(Order.created_at < cutoff).delete()
        db.query(ParserHealth).filter(ParserHealth.created_at < cutoff).delete()

        date = func.coalesce(Order.published_at, Order.created_at)
        rows = visible_orders(db).order_by(date.desc(), Order.id.desc()).all()
        if not rows:
            raise RuntimeError("No orders available to publish. Check the collector logs.")

        last_success = db.query(func.max(ParserHealth.created_at)).filter(
            ParserHealth.strategy == COLLECTION, ParserHealth.success.is_(True),
            ParserHealth.cards_found > 0,
        ).scalar()
        feed = {
            "updated_at": as_utc(last_success) if last_success else None,
            "orders": [
                {
                    **OrderResponse.model_validate(row).model_dump(
                        exclude={"id", "external_id", "duplicate_of_id"},
                    ),
                    "id": f"{row.source}:{row.external_id}",
                }
                for row in rows
            ],
            "stats": get_stats(db),
            "collectors": get_collectors(db),
            "sources": get_sources(db),
        }

    (OUTPUT / "data").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "static").mkdir(exist_ok=True)
    for asset in ("app.js", "styles.css"):
        shutil.copyfile(ROOT / "static" / asset, OUTPUT / "static" / asset)
    page = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    page = page.replace('="/static/', '="./static/').replace('href="/"', 'href="./"')
    page = page.replace("<body>", '<body data-feed-url="./data/feed.json">')
    (OUTPUT / "index.html").write_text(page, encoding="utf-8")
    (OUTPUT / "data" / "feed.json").write_text(
        json.dumps(jsonable_encoder(feed), ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    print(f"Built GitHub Pages site with {len(rows)} orders")


if __name__ == "__main__":
    asyncio.run(build())
