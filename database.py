import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, or_, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from categories import order_category
from dedup import simhash
from order_data import parse_budget, search_text, url_key

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
database_url = make_url(os.getenv("DATABASE_URL", "sqlite:///./freelance.db"))
is_sqlite = database_url.get_backend_name() == "sqlite"
if is_sqlite and database_url.database and database_url.database != ":memory:":
    database_url = database_url.set(database=str(ROOT / database_url.database))

engine = create_engine(
    database_url,
    connect_args={"check_same_thread": False} if is_sqlite else {},
)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()


def get_db():
    with SessionLocal() as db:
        yield db


def ensure_schema():
    from models import Order

    Base.metadata.create_all(bind=engine)
    columns_to_add = {
        "simhash": "BIGINT DEFAULT 0",
        "is_duplicate": "BOOLEAN NOT NULL DEFAULT FALSE",
        "duplicate_of_id": "INTEGER",
        "budget_min_num": "FLOAT",
        "budget_max_num": "FLOAT",
        "budget_currency": "VARCHAR",
        "url_key": "VARCHAR",
        "search_text": "TEXT",
        "category_group": "VARCHAR",
    }
    with engine.begin() as conn:
        schema = inspect(conn)
        columns = {column["name"] for column in schema.get_columns("orders")}
        for column, sql_type in columns_to_add.items():
            if column not in columns:
                conn.execute(text(f"ALTER TABLE orders ADD COLUMN {column} {sql_type}"))

        if conn.dialect.name == "postgresql" and "budget_currency" not in columns:
            for column in ("budget_min_num", "budget_max_num"):
                conn.execute(text(f"ALTER TABLE orders ALTER COLUMN {column} TYPE DOUBLE PRECISION"))

        for index in Order.__table__.indexes:
            index.create(bind=conn, checkfirst=True)
        if any(index["name"] == "ix_orders_external_id" and index["unique"]
               for index in schema.get_indexes("orders")):
            conn.execute(text("DROP INDEX ix_orders_external_id"))

    # Keep numeric IDs used by existing browser bookmarks and favourites.
    while True:
        with SessionLocal.begin() as db:
            rows = db.query(Order).filter(
                or_(Order.search_text.is_(None), Order.category_group.is_(None)),
            ).limit(500).all()
            if not rows:
                break
            for order in rows:
                if order.search_text is None:
                    order.search_text = search_text(order.title, order.description, order.category)
                    order.url_key = url_key(order.url or "")
                    order.budget_min_num, order.budget_max_num, order.budget_currency = parse_budget(order.budget)
                    order.simhash = simhash(f"{order.title or ''} {order.description or ''}")
                    if order.is_duplicate is None:
                        order.is_duplicate = False
                if order.category_group is None:
                    order.category_group = order_category(order.source, order.title, order.category, order.url or "")
