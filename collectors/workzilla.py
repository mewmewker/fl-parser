import os
from urllib.parse import urljoin
from collectors.base import BaseCollector
from schemas import OrderCreate

class WorkzillaCollector(BaseCollector):
    source = "workzilla"
    enabled_flag = "ENABLE_WORKZILLA"
    enabled_by_default = False

    async def fetch_orders(self):
        return await self._run_strategies([
            ("playwright", self._s_playwright),
        ])

    async def _s_playwright(self):
        from playwright.async_api import async_playwright
        raw = os.getenv("WORKZILLA_COOKIES", "")
        if not raw:
            raise Exception("WORKZILLA_COOKIES not set")
        orders = []
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True)
            ctx = await b.new_context()
            for pair in raw.split(";"):
                if "=" in pair:
                    k, v = pair.strip().split("=", 1)
                    await ctx.add_cookies([{"name": k, "value": v, "domain": ".work-zilla.com", "path": "/"}])
            page = await ctx.new_page()
            url = "https://client.work-zilla.com/freelancer/tasks"
            response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            if response and not response.ok:
                raise OSError(f"Workzilla HTTP {response.status}")
            await page.wait_for_timeout(3000)
            for card in await page.query_selector_all(".task-item, [class*='task']"):
                t = await card.query_selector("a[href*='task']")
                if not t: continue
                href = await t.get_attribute("href")
                title = await t.inner_text()
                if not href or not title.strip(): continue
                orders.append(OrderCreate(
                    source="workzilla", external_id=href.split("/")[-1],
                    title=title.strip(), url=urljoin(url, href)
                ))
            await b.close()
        return orders
