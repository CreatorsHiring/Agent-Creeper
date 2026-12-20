import asyncio
import json
import logging
import time
from contextlib import AsyncExitStack

from ..agent.nodes import finish
from ..agent.workflow import workflow
from ..llm.client import LLMService
from ..schemas import Batch, Company, Metadata
from ..tools.browser import Browser, chromium
from ..tools.search import Search
from ..utils.json_writer import output_path, write
from ..utils.url_utils import address, domain

log = logging.getLogger(__name__)


async def process(value, cfg, browser, search):
    start = time.monotonic()
    r = Company(domain="invalid")
    stage = "domain"
    try:
        async with asyncio.timeout(cfg.domain_timeout_seconds):
            r.domain = domain(value)
            try:
                await asyncio.to_thread(address, r.domain)
            except OSError as exc:
                r.error("dns", exc)
            stage = "workflow"

            async def unavailable(url):
                raise RuntimeError("Browser unavailable")

            async with AsyncExitStack() as stack:
                fetch = unavailable
                if browser:
                    fetch = await stack.enter_async_context(
                        Browser(cfg, r.domain).session(browser)
                    )
                graph = workflow(cfg, fetch, LLMService(cfg, r), search)
                await graph.ainvoke(
                    {"result": r}, {"recursion_limit": 12 + 6 * cfg.max_search_requests}
                )
    except Exception as e:
        r.error(stage, e)
    r.metrics.execution_time_seconds = round(time.monotonic() - start, 3)
    return finish(r)


async def batch(domains: list[str], cfg):
    start = time.monotonic()
    path = output_path(cfg.output_file)
    log.info(
        "Starting research | %d domains | up to %d at a time",
        len(domains),
        cfg.max_concurrent_domains,
    )
    slots = asyncio.Semaphore(cfg.max_concurrent_domains)
    results = {}
    search = Search(cfg)
    async with AsyncExitStack() as stack:
        try:
            browser = await stack.enter_async_context(chromium(cfg))
        except Exception:
            logging.getLogger(__name__).error("Chromium unavailable")
            browser = None

        async def worker(i, value):
            async with slots:
                try:
                    return i, await process(value, cfg, browser, search)
                except Exception as e:
                    r = Company(domain="invalid")
                    r.error("worker", e)
                    return i, finish(r)

        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(worker(i, v)) for i, v in enumerate(domains)]
            for done in asyncio.as_completed(tasks):
                i, r = await done
                if cfg.save_research_trace:
                    try:
                        trace = path.parent / "traces" / path.stem / f"{i + 1}.json"
                        trace.parent.mkdir(parents=True, exist_ok=True)
                        trace.write_text(
                            json.dumps(
                                {"domain": r.domain, "events": r.trace}, indent=2
                            ),
                            encoding="utf8",
                        )
                    except OSError as exc:
                        r.error("trace", exc)
                results[i] = r

                companies = [results[i] for i in sorted(results)]
                statuses = [c.status for c in companies]
                meta = Metadata(
                    total_domains=len(domains),
                    successful=statuses.count("success"),
                    partial=statuses.count("partial"),
                    failed=statuses.count("failed"),
                    llm_provider=cfg.llm_model.split("/")[0],
                    llm_model=cfg.llm_model,
                    total_execution_time_seconds=round(time.monotonic() - start, 3),
                )
                write(path, Batch(metadata=meta, companies=companies))
                report = (
                    log.info
                    if r.status == "success"
                    else log.warning
                    if r.status == "partial"
                    else log.error
                )
                report(
                    "[%s] %s | %.1fs | %d errors | saved %d/%d",
                    r.domain,
                    r.status.upper(),
                    r.metrics.execution_time_seconds,
                    len(r.errors),
                    len(results),
                    len(domains),
                )
                for error in r.errors:
                    if error.stage != "crawl":
                        log.warning(
                            "[%s] %s failed (%s)",
                            r.domain,
                            error.stage,
                            error.error_type,
                        )
    log.info(
        "Batch complete | %d successful, %d partial, %d failed | %.1fs",
        meta.successful,
        meta.partial,
        meta.failed,
        time.monotonic() - start,
    )
    return path
