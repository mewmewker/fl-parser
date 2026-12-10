import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import Depends, FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from backup import backup_db
from categories import CATEGORY_LABELS, order_category
from collectors import ALL_COLLECTORS
from database import ROOT, SessionLocal, ensure_schema, get_db, is_sqlite
from dedup import find_duplicate, simhash
from health import COLLECTION, check_alerts
from models import Order, ParserHealth
from order_data import as_utc, clean_url, parse_budget, search_text, url_key
from schemas import OrderFilters, OrderResponse, OrdersPage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

INTERVALS = {
    "fl.ru": ("INTERVAL_FLRU", 12),
    "kwork": ("INTERVAL_KWORK", 8),
    "upwork": ("INTERVAL_UPWORK", 25),
    "freelance.ru": ("INTERVAL_FREELANCE_RU", 12),
    "workzilla": ("INTERVAL_WORKZILLA", 15),
    "weblancer": ("INTERVAL_WEBLANCER", 10),
    "freelancer": ("INTERVAL_FREELANCER", 15),
    "toptal": ("INTERVAL_TOPTAL", 45),
    "99designs": ("INTERVAL_99DESIGNS", 15),
}


def is_enabled(collector):
    configured = os.getenv(collector.enabled_flag)
    return configured.strip().lower() == "true" if configured is not None else collector.enabled_by_default


def get_interval(source):
    key, default = INTERVALS[source]
    try:
        minutes = int(os.getenv(key, str(default)))
        if minutes > 0:
            return minutes
    except ValueError:
        pass
    log.warning("Invalid %s. Using %s minutes.", key, default)
    return default


def save_orders(db, source, orders):
    count = 0
    for order in orders:
        url = clean_url(order.url)
        title = order.title.strip()
        external_id = order.external_id.strip().removeprefix("curl_").removeprefix("pw_")
        if order.source != source or not url or not title or not external_id:
            continue
        key = url_key(url)
        existing = db.query(Order).filter(
            Order.source == source,
            or_(Order.url_key == key, Order.external_id.in_(
                (external_id, f"curl_{external_id}", f"pw_{external_id}")
            )),
        ).order_by(Order.is_duplicate, Order.id).first()
        data = order.model_dump()
        data.update(url=url, url_key=key, title=title, external_id=external_id)
        if data["published_at"] is not None:
            data["published_at"] = as_utc(data["published_at"])
        if existing:
            for name in ("description", "category", "budget", "published_at"):
                data[name] = data[name] or getattr(existing, name)
        data["budget_min_num"], data["budget_max_num"], data["budget_currency"] = parse_budget(data["budget"])
        data["search_text"] = search_text(title, data["description"], data["category"])
        data["category_group"] = order_category(source, title, data["category"], url)
        data["simhash"] = simhash(f"{title} {data['description'] or ''}")
        if existing:
            for name, value in data.items():
                if name != "external_id":
                    setattr(existing, name, value)
        else:
            original_id = find_duplicate(db, data)
            db.add(Order(**data, is_duplicate=original_id is not None, duplicate_of_id=original_id))
            count += 1
    return count


async def collect_one(collector):
    source = collector.source
    started = time.monotonic()
    try:
        orders = await asyncio.wait_for(collector.fetch_orders(), timeout=90)
        with SessionLocal.begin() as db:
            if is_sqlite:
                db.execute(text("BEGIN IMMEDIATE"))
            new_count = save_orders(db, source, orders)
            db.add(ParserHealth(
                source=source, strategy=COLLECTION, cards_found=len(orders), success=True,
                duration_ms=int((time.monotonic() - started) * 1000),
            ))
        log.info("%s: %s cards, %s new", source, len(orders), new_count)
    except Exception as error:
        message = (str(error).strip() or type(error).__name__).splitlines()[0][:400]
        log.warning("%s: %s", source, message)
        try:
            with SessionLocal.begin() as db:
                db.add(ParserHealth(
                    source=source, strategy=COLLECTION, cards_found=0, success=False,
                    error=message, duration_ms=int((time.monotonic() - started) * 1000),
                ))
        except Exception:
            log.exception("Could not record collection status for %s", source)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema()
    scheduler = AsyncIOScheduler()
    for collector in ALL_COLLECTORS:
        if is_enabled(collector):
            scheduler.add_job(
                collect_one, "interval", id=collector.source, minutes=get_interval(collector.source),
                args=[collector], next_run_time=datetime.now(timezone.utc),
                max_instances=1, misfire_grace_time=120,
            )
    scheduler.add_job(check_alerts, "interval", minutes=30)
    scheduler.add_job(backup_db, "cron", hour=3, minute=0)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


app = FastAPI(lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
Database = Annotated[Session, Depends(get_db)]


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static/index.html")


def visible_orders(db):
    return db.query(Order).filter(Order.source != "fiverr")


def filter_orders(db, filters):
    query = visible_orders(db)
    date = func.coalesce(Order.published_at, Order.created_at)
    if filters.sources:
        query = query.filter(Order.source.in_(filters.sources))
    elif filters.source:
        query = query.filter(Order.source == filters.source)
    if filters.categories:
        query = query.filter(Order.category_group.in_(filters.categories))
    elif filters.category:
        query = query.filter(Order.category_group == filters.category)
    if filters.q:
        for word in filters.q.casefold().split():
            query = query.filter(Order.search_text.contains(word, autoescape=True))
    if not filters.include_duplicates:
        query = query.filter(Order.is_duplicate.is_(False))
    if filters.budget_min is not None:
        query = query.filter(Order.budget_max_num >= filters.budget_min)
    if filters.budget_max is not None:
        query = query.filter(Order.budget_min_num <= filters.budget_max)
    if filters.budget_currency:
        query = query.filter(Order.budget_currency == filters.budget_currency)
    if filters.with_budget:
        query = query.filter(Order.budget_min_num.is_not(None))
    hours = filters.period_hours or (1 if filters.only_new else None)
    if hours:
        query = query.filter(date >= datetime.now(timezone.utc) - timedelta(hours=hours))
    if filters.created_after:
        query = query.filter(Order.created_at > as_utc(filters.created_after))
    if filters.include_ids is not None:
        query = query.filter(Order.id.in_(filters.include_ids))
    if filters.exclude_ids:
        query = query.filter(Order.id.not_in(filters.exclude_ids))
    return query, date


def order_page(query, date, filters):
    direction = (date.asc(), Order.id.asc()) if filters.sort == "old" else (date.desc(), Order.id.desc())
    return query.order_by(*direction).offset(filters.offset).limit(filters.limit).all()


@app.get("/api/orders", response_model=list[OrderResponse])
def get_orders(db: Database, filters: Annotated[OrderFilters, Query()]):
    query, date = filter_orders(db, filters)
    return order_page(query, date, filters)


@app.post("/api/orders/search", response_model=OrdersPage)
def search_orders(db: Database, filters: OrderFilters):
    seen_through = datetime.now(timezone.utc)
    query, date = filter_orders(db, filters)
    return {"items": order_page(query, date, filters), "total": query.count(), "seen_through": seen_through}


@app.get("/api/sources")
def get_sources(db: Database):
    return [
        source for (source,) in visible_orders(db).with_entities(Order.source).distinct().order_by(Order.source)
    ]


@app.get("/api/collectors")
def get_collectors(db: Database):
    latest = db.query(func.max(ParserHealth.id)).filter(
        ParserHealth.strategy == COLLECTION,
    ).group_by(ParserHealth.source)
    results = {row.source: row for row in db.query(ParserHealth).filter(ParserHealth.id.in_(latest))}
    return [
        {
            "source": collector.source,
            "status": ("disabled" if not is_enabled(collector) else "waiting" if not row else
                       "ok" if row.success else "error"),
            "checked_at": as_utc(row.created_at) if row else None,
            "cards_found": row.cards_found if row and row.success else None,
        }
        for collector in ALL_COLLECTORS
        for row in (results.get(collector.source),)
    ]


@app.get("/api/stats")
def get_stats(db: Database, since: datetime | None = None):
    now = datetime.now(timezone.utc)
    first_day = now.date() - timedelta(days=6)
    query = visible_orders(db).filter(Order.is_duplicate.is_(False))
    day = func.date(Order.created_at)
    grouped = query.with_entities(day, func.count()).filter(
        Order.created_at >= first_day.isoformat(),
    ).group_by(day)
    counts = {str(date): count for date, count in grouped}
    by_day = []
    for step in range(7):
        date = (first_day + timedelta(days=step)).isoformat()
        by_day.append({"date": date, "count": counts.get(date, 0)})
    by_source = dict(query.with_entities(Order.source, func.count()).group_by(Order.source))
    currencies = [
        currency for (currency,) in query.with_entities(Order.budget_currency)
        .filter(Order.budget_currency.is_not(None)).distinct().order_by(Order.budget_currency)
    ]
    return {
        "by_day": by_day,
        "by_source": by_source,
        "categories": CATEGORY_LABELS,
        "currencies": currencies,
        "total": sum(by_source.values()),
        "new_24h": query.filter(Order.created_at >= now - timedelta(hours=24)).count(),
        "new_since": query.filter(Order.created_at > as_utc(since)).count() if since else 0,
    }
