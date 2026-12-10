import json
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from collectors.base import BaseCollector
from http_utils import fetch_text
from schemas import OrderCreate

URL = "https://www.toptal.com/freelance-jobs/developers/jobs"


class ToptalCollector(BaseCollector):
    source = "toptal"
    enabled_flag = "ENABLE_TOPTAL"
    enabled_by_default = False

    async def fetch_orders(self):
        soup = BeautifulSoup(await fetch_text(URL), "lxml")
        script = soup.select_one("#__NEXT_DATA__")
        if not script or not script.string:
            raise ValueError("Toptal не вернул данные о проектах")
        orders = []
        for project in self._find_jobs(json.loads(script.string)):
            if not isinstance(project, dict):
                continue
            project_id = project.get("id") or project.get("slug")
            title = project.get("title")
            href = project.get("url")
            if not project_id or not isinstance(title, str) or not isinstance(href, str):
                continue
            url = urljoin(URL, href)
            parts = urlsplit(url)
            if parts.hostname != "www.toptal.com" or not parts.path.startswith("/freelance-jobs/"):
                continue
            orders.append(OrderCreate(
                source=self.source, external_id=str(project_id), title=title, url=url,
            ))
        if not orders:
            raise ValueError("Toptal не вернул ссылки на отдельные проекты")
        return orders[:40]

    def _find_jobs(self, data):
        if isinstance(data, dict):
            for key, value in data.items():
                if key == "jobs" and isinstance(value, list):
                    yield from value
                else:
                    yield from self._find_jobs(value)
        elif isinstance(data, list):
            for value in data:
                yield from self._find_jobs(value)
