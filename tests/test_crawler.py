import pytest

from agent_creeper.config import Config
from agent_creeper.schemas import Company
from agent_creeper.tools.browser import Browser, chromium
from agent_creeper.tools.crawler import crawl
from agent_creeper.utils.url_utils import address, domain


def test_domain():
    assert domain("HTTPS://www.Example.org/a") == "example.org"
    for x in ("file:///a", "127.0.0.1", "localhost", "a@foo.com", "[::1]"):
        with pytest.raises(ValueError):
            domain(x)
    with pytest.raises(ValueError):
        address("10.0.0.1")


@pytest.mark.asyncio
async def test_browser(monkeypatch):
    def request(url, *args):
        return (
            200,
            {"content-type": "text/html"},
            b""
            if url.endswith("robots.txt")
            else b'<body><script>document.body.innerHTML="Rendered company website <a href=/team>Team</a>"</script>',
        )

    monkeypatch.setattr("agent_creeper.tools.browser.request", request)
    c = Config()
    async with chromium(c) as b, Browser(c, "example.org").session(b) as fetch:
        state = await crawl(fetch, Company(domain="example.org"), c)
        assert len(state["pages"]) == 2
        assert "<a href=" in state["pages"][0][1]


@pytest.mark.asyncio
async def test_redirect_rejected(monkeypatch):
    b = Browser(Config(), "example.org")

    async def redirect(url):
        assert url == "https://example.org/"
        return 302, {"location": "http://127.0.0.1/"}, b""

    monkeypatch.setattr(b, "get", redirect)
    with pytest.raises(ValueError):
        await b.fetch("https://example.org/")
