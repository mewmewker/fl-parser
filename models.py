from sqlalchemy import BigInteger, Boolean, Column, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.sql import func
from database import Base

class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_source_external_id", "source", "external_id", unique=True),
        Index("ix_orders_source_url_key", "source", "url_key"),
    )
    id = Column(Integer, primary_key=True, index=True)
    source = Column(String, index=True)
    external_id = Column(String)
    title = Column(String)
    description = Column(Text, nullable=True)
    category = Column(String, nullable=True)
    category_group = Column(String, index=True)
    budget = Column(String, nullable=True)
    url = Column(String)
    simhash = Column(BigInteger, default=0)
    is_duplicate = Column(Boolean, default=False, index=True)
    duplicate_of_id = Column(Integer, nullable=True)
    budget_min_num = Column(Float, nullable=True)
    budget_max_num = Column(Float, nullable=True)
    budget_currency = Column(String, nullable=True)
    url_key = Column(String, nullable=True)
    search_text = Column(Text, nullable=True)
    published_at = Column(DateTime(timezone=True), server_default=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ParserHealth(Base):
    __tablename__ = "parser_health"
    id = Column(Integer, primary_key=True)
    source = Column(String, index=True)
    strategy = Column(String)
    cards_found = Column(Integer, default=0)
    success = Column(Boolean, default=False)
    error = Column(Text, nullable=True)
    duration_ms = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
