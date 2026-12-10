from datetime import datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import element_text, fetch_text
from schemas import OrderCreate

URL = "https://freelance.ru/task"


class FreelanceRuCollector(BaseCollector):
    source = "freelance.ru"
    enabled_flag = "ENABLE_FREELANCE_RU"

    async def fetch_orders(self):
        return self.parse(await fetch_text(URL))

    @staticmethod
    def parse(html):
        soup = BeautifulSoup(html, "lxml")
        if not soup.select_one(".task-feed-toolbar"):
            raise ValueError("На странице Freelance.ru не найдена лента заданий")
        orders = []
        for card in soup.select(".task-card"):
            link = card.select_one("a.task-card__title-link[href^='/task/view/']")
            if not link or not element_text(link):
                continue
            date = card.select_one(".task-card__foot-item[title] .fa-clock-o")
            published = None
            if date:
                try:
                    published = datetime.strptime(date.parent["title"], "%d.%m.%Y %H:%M")
                    published = published.replace(tzinfo=ZoneInfo("Europe/Moscow"))
                except ValueError:
                    pass
            orders.append(OrderCreate(
                source="freelance.ru", external_id=link["href"].rsplit("/", 1)[-1],
                url=urljoin(URL, link["href"]), title=element_text(link),
                category=element_text(card.select_one(".task-chip--cat")),
                description=element_text(card.select_one(".task-card__desc")),
                budget=element_text(card.select_one(".task-card__budget")),
                published_at=published,
            ))
        return orders
