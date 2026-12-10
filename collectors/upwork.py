import os
import re
from urllib.parse import urljoin

from collectors.base import BaseCollector
from schemas import OrderCreate

URL = "https://www.upwork.com/nx/search/jobs/"
JOB_ID = re.compile(r"~([0-9]+)")


class UpworkCollector(BaseCollector):
    source = "upwork"
    enabled_flag = "ENABLE_UPWORK"
    enabled_by_default = False

    async def fetch_orders(self):
        from playwright.async_api import async_playwright

        async with async_playwright() as playwright:
            cdp = os.getenv("UPWORK_CDP_URL")
            browser = await playwright.chromium.connect_over_cdp(cdp, timeout=8000) if cdp else (
                await playwright.chromium.launch(headless=True)
            )
            try:
                page = await browser.contexts[0].new_page() if cdp else await browser.new_page()
                try:
                    return await self._read_page(page)
                finally:
                    await page.close()
            finally:
                await browser.close()

    async def _read_page(self, page):
        response = await page.goto(URL, wait_until="domcontentloaded", timeout=25000)
        if response and not response.ok:
            raise OSError(f"Upwork HTTP {response.status}")
        cards = page.locator("[data-test='JobTile'], [data-test='job-tile'], article[data-ev-job-uid]")
        await cards.first.wait_for(timeout=10000)
        orders = []
        for card in (await cards.all())[:40]:
            link = card.locator("a[href*='~']").first
            if not await link.count():
                continue
            href = await link.get_attribute("href") or ""
            match = JOB_ID.search(href)
            title = (await link.inner_text()).strip()
            if not match or not title:
                continue
            budget = card.locator("[data-test='budget']").first
            orders.append(OrderCreate(
                source=self.source, external_id=match[1], title=title, url=urljoin(URL, href),
                budget=(await budget.inner_text()).strip() if await budget.count() else None,
            ))
        if not orders:
            raise ValueError("На странице Upwork не найдены ссылки на заказы")
        return orders
