import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import element_text, fetch_text
from schemas import OrderCreate

URL = "https://www.weblancer.net/freelance/"
DETAIL = re.compile(r"^/freelance/[^/]+/[^/]+-(\d+)/?$")
DATE = re.compile(r"\d{2}\.\d{2}\.\d{4}")


class WeblancerCollector(BaseCollector):
    source = "weblancer"
    enabled_flag = "ENABLE_WEBLANCER"

    async def fetch_orders(self):
        soup = BeautifulSoup(await fetch_text(URL), "lxml")
        orders = []
        for link in soup.select("article h2 a[href], article a[href] h2"):
            heading = link if link.name == "h2" else link.parent
            anchor = link if link.name == "a" else link.parent
            href = urljoin(URL, anchor["href"])
            parts = urlsplit(href)
            match = DETAIL.fullmatch(parts.path)
            if parts.hostname != "www.weblancer.net" or not match or not element_text(heading):
                continue
            card = anchor.find_parent("article")
            tags = card.select("a.rounded-full[href^='/freelance/']")
            date_match = card.find(string=lambda value: value and DATE.fullmatch(value.strip()))
            published = None
            if date_match:
                try:
                    published = datetime.strptime(date_match.strip(), "%d.%m.%Y")
                    published = published.replace(tzinfo=ZoneInfo("Europe/Moscow"))
                except ValueError:
                    pass
            orders.append(OrderCreate(
                source=self.source, external_id=match[1], title=element_text(heading), url=href,
                description=element_text(card.select_one("p")),
                category=", ".join(element_text(tag) for tag in tags) or None,
                budget=element_text(card.select_one("span.text-green-600.whitespace-nowrap")),
                published_at=published,
            ))
        if not orders:
            raise ValueError("На странице Weblancer не найдены ссылки на заказы")
        return orders
