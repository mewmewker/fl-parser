import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import fetch_text
from schemas import OrderCreate

URL = "https://kwork.ru/projects"


def category_names(html, decoder):
    match = re.search(r"window\.stateData\s*=\s*", html)
    if not match:
        return {}
    try:
        state, _ = decoder.raw_decode(html, match.end())
    except json.JSONDecodeError:
        return {}

    categories = state.get("categories") if isinstance(state, dict) else None
    if not isinstance(categories, dict):
        return {}
    labels = {}
    for group in categories.values():
        group_name = group.get("name")
        if not group_name:
            continue
        labels[str(group.get("CATID"))] = group_name
        for child in group.get("cats") or []:
            if child.get("CATID") and child.get("name"):
                labels[str(child["CATID"])] = f"{child['name']} / {group_name}"
    return labels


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
        decoder = json.JSONDecoder()
        data, _ = decoder.raw_decode(html, match.end())
        categories = category_names(html, decoder)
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
                category=categories.get(str(project.get("category_id"))),
                url=f"{URL}/{project_id}/view",
                budget=f"до {budget} ₽" if budget and float(budget) > 0 else None,
                published_at=datetime.fromisoformat(date).replace(tzinfo=ZoneInfo("Europe/Moscow"))
                if date else None,
            ))
        return orders
