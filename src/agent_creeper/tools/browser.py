import asyncio
import socket
import time
from contextlib import asynccontextmanager
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from playwright.async_api import TimeoutError as BrowserTimeout
from playwright.async_api import async_playwright
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..utils.url_utils import address, normalize, official


class Transient(Exception):
    pass


class Blocked(Exception):
    pass


def request(url: str, timeout: float, agent: str):
    """Pin validated DNS while retaining hostname for TLS verification."""
    p = urlsplit(url)
    ip = address(p.hostname)
    conn = (HTTPSConnection if p.scheme == "https" else HTTPConnection)(
        p.hostname, timeout=timeout
    )
    conn._create_connection = lambda addr, *args, **kwargs: socket.create_connection(
        (ip, addr[1]), *args, **kwargs
    )
    try:
        conn.request(
            "GET",
            p.path + ("?" + p.query if p.query else ""),
            headers={"User-Agent": agent, "Accept-Encoding": "identity"},
        )
        r = conn.getresponse()
        body = r.read(8_000_001)
        if len(body) > 8_000_000:
            raise Blocked("Size limit")
        return r.status, {k.lower(): v for k, v in r.getheaders()}, body
    finally:
        conn.close()


class Browser:
    def __init__(self, cfg, host):
        self.cfg = cfg
        self.host = host
        self.rules = {}
        self.next = {}
        self.locks = {}
        self.agent = "Mozilla/5.0 (compatible; AgentCreeper/1.0)"

    async def get(self, url):
        p = urlsplit(normalize(url))
        origin = f"{p.scheme}://{p.hostname}"
        async with self.locks.setdefault(origin, asyncio.Lock()):

            async def read(target):
                return await asyncio.to_thread(
                    request, target, self.cfg.request_timeout_ms / 1000, self.agent
                )

            if origin not in self.rules:
                robots = origin + "/robots.txt"
                for _ in range(5):
                    status, headers, body = await read(robots)
                    if status not in (301, 302, 303, 307, 308):
                        break
                    robots = normalize(urljoin(robots, headers["location"]))
                if status >= 500:
                    raise Transient()
                if status not in (200, 404, 410):
                    raise Blocked("robots unavailable")
                rule = RobotFileParser()
                rule.parse(
                    body.decode(errors="replace").splitlines() if status == 200 else []
                )
                self.rules[origin] = rule
            rule = self.rules[origin]
            if not rule.can_fetch("AgentCreeper", url):
                raise Blocked("robots denied")
            rate = rule.request_rate("AgentCreeper")
            delay = max(
                rule.crawl_delay("AgentCreeper") or 0,
                rate.seconds / rate.requests if rate and rate.requests else 0,
                0.15,
            )
            if self.next.get(origin) == float("inf"):
                raise Blocked("Rate limited")
            await asyncio.sleep(max(0, self.next.get(origin, 0) - time.monotonic()))
            self.next[origin] = time.monotonic() + delay
        status, headers, body = await read(url)
        if status == 429:
            self.next[origin] = float("inf")
        return status, headers, body

    async def route(self, route):
        req = route.request
        try:
            if req.method != "GET" or req.resource_type in (
                "media",
                "image",
                "font",
                "stylesheet",
                "document",
            ):
                return await route.abort()
            status, h, b = await self.get(req.url)
            if 300 <= status < 400:
                return await route.abort()
            await route.fulfill(
                status=status,
                body=b,
                headers={
                    k: v
                    for k, v in h.items()
                    if k
                    in (
                        "content-type",
                        "content-encoding",
                        "access-control-allow-origin",
                    )
                },
            )
        except Exception:
            await route.abort()

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(min=1),
        retry=retry_if_exception_type(
            (Transient, BrowserTimeout, TimeoutError, ConnectionError)
        ),
        reraise=True,
    )
    async def fetch(self, url):
        for _ in range(6):
            url = normalize(url)
            if not official(url, self.host):
                raise Blocked("External redirect")
            status, h, b = await self.get(url)
            if status in (301, 302, 303, 307, 308):
                url = urljoin(url, h["location"])
                continue
            if status in (500, 502, 503, 504):
                if "retry-after" in h:
                    raise Blocked("Retry later")
                raise Transient()
            if status != 200 or "html" not in h.get("content-type", ""):
                raise type(f"HTTP{status}", (Blocked,), {})()
            page = await self.context.new_page()
            try:

                async def document(route, *, status=status, b=b, h=h):
                    await route.fulfill(
                        status=status,
                        body=b,
                        headers={
                            k: v
                            for k, v in h.items()
                            if k
                            in (
                                "content-type",
                                "content-encoding",
                                "content-security-policy",
                            )
                        },
                    )

                await page.route(
                    lambda target, *, expected=url: target == expected,
                    document,
                    times=1,
                )
                await page.goto(
                    url,
                    wait_until="commit",
                    timeout=self.cfg.request_timeout_ms,
                )
                await page.wait_for_function(
                    "document.body && document.body.innerText.trim().length > 15",
                    timeout=min(5000, self.cfg.request_timeout_ms),
                )
                await page.evaluate(
                    "() => new Promise(resolve => requestAnimationFrame(() => resolve(true)))"
                )
                return url, await page.content(), status
            finally:
                await page.close()
        raise Blocked("Redirect limit")

    @asynccontextmanager
    async def session(self, browser):
        self.context = await browser.new_context(
            service_workers="block", user_agent=self.agent, accept_downloads=False
        )
        try:
            await self.context.route("**/*", self.route)
            await self.context.route_web_socket("**/*", lambda ws: ws.close())
            yield self.fetch
        finally:
            await self.context.close()


@asynccontextmanager
async def chromium(cfg):
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=cfg.headless,
            args=["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-quic"],
        )
        try:
            yield browser
        finally:
            await browser.close()
