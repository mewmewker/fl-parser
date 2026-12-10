from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from datetime import datetime
from typing import Annotated, Literal, Optional

from order_data import as_utc

class OrderBase(BaseModel):
    source: str
    external_id: str
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    budget: Optional[str] = None
    url: str
    published_at: Optional[datetime] = None

class OrderCreate(OrderBase):
    pass

class OrderResponse(OrderBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_group: str
    is_duplicate: bool = False
    duplicate_of_id: Optional[int] = None
    budget_min_num: Optional[float] = None
    budget_max_num: Optional[float] = None
    budget_currency: Optional[str] = None
    created_at: datetime

    @field_validator("published_at", "created_at")
    @classmethod
    def utc_dates(cls, value):
        return as_utc(value) if value is not None else None


class OrderFilters(BaseModel):
    source: str | None = Field(default=None, max_length=80)
    category: str | None = Field(default=None, max_length=40)
    sources: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=30)
    categories: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=30)
    q: str | None = Field(default=None, max_length=200)
    budget_min: float | None = Field(default=None, ge=0, le=999_999_999)
    budget_max: float | None = Field(default=None, ge=0, le=999_999_999)
    budget_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    include_duplicates: bool = False
    with_budget: bool = False
    only_new: bool = False
    period_hours: int | None = Field(default=None, ge=1, le=72)
    created_after: datetime | None = None
    include_ids: list[int] | None = None
    exclude_ids: list[int] = Field(default_factory=list)
    sort: Literal["new", "old"] = "new"
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def valid_range(self):
        if self.budget_min is not None and self.budget_max is not None:
            if self.budget_min > self.budget_max:
                raise ValueError("Минимальный бюджет превышает максимальный")
        return self


class OrdersPage(BaseModel):
    items: list[OrderResponse]
    total: int
    seen_through: datetime
