import heapq
import logging
import time

from ..schemas import Company
from .link_discovery import links

log = logging.getLogger(__name__)


async def crawl(fetch, result: Company, cfg):
    start = time.monotonic()
    log.info("[%s] Crawling website", result.domain)
    home = "https://" + result.domain + "/"
    discovered = {home: (11, 0)}
    visited = set()
    failed = set()
    pages = []
    groups = set()
    queue = [(-11, 0, home, "home")]
    while queue and result.metrics.pages_attempted < cfg.max_pages_per_domain:
        priority, depth, url, group = heapq.heappop(queue)
        if url in visited:
            continue
        if group in groups and priority < 0:
            heapq.heappush(queue, (priority + 11, depth, url, group))
            continue
        visited.add(url)
        result.metrics.pages_attempted += 1
        log.debug(
            "[%s] Fetching page %d/%d at depth %d",
            result.domain,
            result.metrics.pages_attempted,
            cfg.max_pages_per_domain,
            depth,
        )
        try:
            final, html, status = await fetch(url)
            if final != url and final in visited:
                continue
            visited.add(final)
            pages.append((final, html, status))
            groups.add(group)
            result.metrics.pages_crawled += 1
            result.metrics.raw_html_bytes += len(html.encode())
            if depth < cfg.max_crawl_depth:
                for dest, (score, category) in links(
                    html, final, result.domain
                ).items():
                    if dest not in discovered:
                        discovered[dest] = (score, depth + 1)
                        heapq.heappush(queue, (-score, depth + 1, dest, category))
        except Exception as exc:
            log.warning(
                "[%s] Page %d failed (%s). Continuing crawl.",
                result.domain,
                result.metrics.pages_attempted,
                type(exc).__name__,
            )
            failed.add(url)
            result.error("crawl", exc, url)
    log.info(
        "[%s] Completed crawl | %d/%d pages retrieved in %.1fs",
        result.domain,
        len(pages),
        result.metrics.pages_attempted,
        time.monotonic() - start,
    )
    return {
        "discovered": discovered,
        "visited": visited,
        "failed": failed,
        "pages": pages,
    }
