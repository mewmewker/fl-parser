import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import element_text, fetch_text
from schemas import OrderCreate

URL = "https://99designs.com/contests?status=open"


class Design99Collector(BaseCollector):
    source = "99designs"
    enabled_flag = "ENABLE_99DESIGNS"

    async def fetch_orders(self):
        return self.parse(await fetch_text(URL))

    @staticmethod
    def parse(html):
        soup = BeautifulSoup(html, "lxml")
        if not soup.select_one("input[name='status'][value='open'][checked]"):
            raise ValueError("99designs не вернул страницу открытых конкурсов")
        orders = []
        for card in soup.select("#contests-list .content-listing__item"):
            link = card.select_one(".listing-details__title__link[href]")
            if not link or not element_text(link):
                continue
            match = re.search(r"-(\d+)$", link["href"].rstrip("/"))
            if not match:
                continue
            orders.append(OrderCreate(
                source="99designs", external_id=match[1], url=urljoin(URL, link["href"]),
                title=element_text(link),
                description=element_text(card.select_one(".listing-details__subtitle")),
                budget=element_text(card.select_one(".listing-design__price")),
                category=element_text(card.select_one("a.pill--tag")),
            ))
        return orders
