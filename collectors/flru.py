import os

from collectors.base import BaseCollector
from schemas import OrderCreate


class FLCollector(BaseCollector):
    source = "fl.ru"
    enabled_flag = "ENABLE_FLRU"

    async def fetch_orders(self):
        from flru import Client

        async with Client(timeout=15, retries=1, proxy=os.getenv("PROXY_URL") or None) as client:
            projects = await client.projects()
        orders = []
        for project in projects:
            money = project.budget
            budget = None
            if money:
                budget = money.raw
                if money.amount_min is not None and not budget:
                    budget = str(money.amount_min)
                    if money.amount_max not in (None, money.amount_min):
                        budget += f" – {money.amount_max}"
                    if money.currency:
                        budget += f" {money.currency}"
            orders.append(OrderCreate(
                source=self.source, external_id=str(project.id), title=project.title,
                description=project.description, category=project.category,
                budget=budget, url=project.url, published_at=project.published_at,
            ))
        return orders
