import asyncio
import os
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener, urlopen


async def fetch_text(url):
    try:
        return await asyncio.to_thread(_fetch_text, url)
    except HTTPError as error:
        if error.code not in (502, 503, 504):
            raise
    except (URLError, TimeoutError, ConnectionError):
        pass
    await asyncio.sleep(1)
    return await asyncio.to_thread(_fetch_text, url)


def _fetch_text(url):
    headers = {"User-Agent": "FreelanceAggregator/1.0", "Accept-Language": "ru,en;q=0.8"}
    request = Request(url, headers=headers)
    proxy = os.getenv("PROXY_URL")
    open_url = build_opener(ProxyHandler({"http": proxy, "https": proxy})).open if proxy else urlopen
    with open_url(request, timeout=20) as response:
        limit = 5 * 1024 * 1024
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Размер ответа источника превысил 5 МБ")
        return data.decode(response.headers.get_content_charset() or "utf-8")


def element_text(element):
    return element.get_text(" ", strip=True) if element else None
