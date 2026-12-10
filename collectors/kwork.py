import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import fetch_text
from schemas import OrderCreate

URL = "https://kwork.ru/projects"


class KworkCollector(BaseCollector):
    source = "kwork"
    enabled_flag = "ENABLE_KWORK"

    async def fetch_orders(self):
        return self.parse(await fetch_text(URL))

    @staticmethod
    def parse(html):
        match = re.search(r'"wantsListData"\s*:\s*', html)
        if not match:
            raise ValueError("На странице Kwork не найден список проектов")
        data, _ = json.JSONDecoder().raw_decode(html, match.end())
        orders = []
        for project in data["pagination"]["data"]:
            project_id = project.get("id")
            title = (project.get("name") or "").strip()
            if not project_id or not title or not project.get("isWantActive"):
                continue
            date = project.get("date_active")
            budget = project.get("priceLimit")
            body = BeautifulSoup(project.get("description") or "", "lxml").get_text(" ", strip=True)
            orders.append(OrderCreate(
                source="kwork", external_id=str(project_id), title=title,
                description=body or None,
                url=f"{URL}/{project_id}/view",
                budget=f"до {budget} ₽" if budget and float(budget) > 0 else None,
                published_at=datetime.fromisoformat(date).replace(tzinfo=ZoneInfo("Europe/Moscow"))
                if date else None,
            ))
        return orders
