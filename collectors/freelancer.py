import json
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import fetch_text
from schemas import OrderCreate

ROOT_URL = "https://www.freelancer.com"
API = f"{ROOT_URL}/api/projects/0.1/projects/active/?limit=50&sort_field=submitdate&compact=true"


class FreelancerCollector(BaseCollector):
    source = "freelancer"
    enabled_flag = "ENABLE_FREELANCER"

    async def fetch_orders(self):
        return self.parse(json.loads(await fetch_text(API)))

    @staticmethod
    def parse(payload):
        if payload.get("status") != "success":
            raise ValueError("Freelancer.com вернул ошибку API")
        orders = []
        for project in payload["result"]["projects"]:
            if (project["status"] != "active" or not project.get("seo_url")
                    or not project.get("title") or project.get("nonpublic")):
                continue
            minimum = project["budget"].get("minimum")
            maximum = project["budget"].get("maximum")
            currency = project["currency"]["code"]
            budget = None
            if minimum is not None and maximum is not None:
                budget = f"{minimum:g}" if minimum == maximum else f"{minimum:g} – {maximum:g}"
                budget += f" {currency}"
                if project["type"] == "hourly":
                    budget += " / час"
            body = project.get("preview_description") or project.get("description") or ""
            orders.append(OrderCreate(
                source="freelancer", external_id=str(project["id"]),
                title=project["title"],
                url=f"{ROOT_URL}/projects/{project['seo_url'].strip('/')}/details",
                description=BeautifulSoup(body, "lxml").get_text(" ", strip=True) or None,
                budget=budget,
                published_at=datetime.fromtimestamp(project["submitdate"], timezone.utc),
            ))
        return orders
