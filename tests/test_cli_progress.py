import logging
import sys
from contextlib import asynccontextmanager

from agent_creeper import cli
from agent_creeper.config import Config
from agent_creeper.services import batch_processor as bp


def test_cli_progress(tmp_path, monkeypatch, capsys):
    @asynccontextmanager
    async def browser(cfg):
        yield object()

    @asynccontextmanager
    async def session(self, browser):
        async def fetch(url):
            return url, "<body>Contact sales@" + self.host + "</body>", 200

        yield fetch

    app = logging.getLogger("agent_creeper")
    for key in ("handlers", "propagate", "level"):
        monkeypatch.setattr(app, key, getattr(app, key) if key != "handlers" else [])
    path = tmp_path / "batch.json"
    domains = ["one.example", "two.example", "three.example", "four.example"]
    monkeypatch.setattr(sys, "argv", ["agent-creeper", "--domains", *domains])
    monkeypatch.setattr(cli.Config, "load", lambda **kw: Config(output_file=str(path)))
    monkeypatch.setattr(bp, "chromium", browser)
    monkeypatch.setattr(bp.Browser, "session", session)
    monkeypatch.setattr(bp, "address", lambda host: None)
    cli.main()
    streams = capsys.readouterr()
    assert streams.out.strip() == str(path)
    for domain in domains:
        start = streams.err.index(f"[{domain}] Crawling website")
        end = streams.err.index(f"[{domain}] Completed crawl")
        assert start < end
    assert "saved 4/4" in streams.err
    assert "Batch complete" in streams.err
    assert "Fetching page" not in streams.err
