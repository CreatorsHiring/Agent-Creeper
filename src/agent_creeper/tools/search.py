import asyncio

from tavily import AsyncTavilyClient

from ..schemas import Evidence
from ..utils.url_utils import normalize, official
from .preprocessor import emails, tokens


class Search:
    def __init__(self, cfg):
        self.cfg = cfg
        key = cfg.tavily_api_key.get_secret_value()
        self.client = AsyncTavilyClient(api_key=key) if key else None

    async def run(self, query, result):
        docs = []
        for attempt in range(2):
            if result.metrics.search_queries >= self.cfg.max_search_requests:
                return []
            result.metrics.search_queries += 1
            try:
                async with asyncio.timeout(self.cfg.request_timeout_ms / 1000):
                    response = await self.client.search(query=query, max_results=5)
                break
            except TimeoutError, ConnectionError:
                if attempt:
                    raise
                await asyncio.sleep(1)
        for item in response["results"]:
            try:
                url = normalize(item["url"])
            except ValueError:
                continue
            title = item.get("title") or ""
            text = title + " " + (item.get("content") or "")
            if text.strip():
                docs.append(
                    Evidence(
                        url=url,
                        title=title,
                        text=text,
                        tokens=tokens(text),
                        emails=emails(text, result.domain)
                        if official(url, result.domain)
                        else [],
                    )
                )
        return docs
