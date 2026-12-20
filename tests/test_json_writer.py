import asyncio
from contextlib import asynccontextmanager

import pytest

from agent_creeper.config import Config
from agent_creeper.schemas import Batch, Company
from agent_creeper.services import batch_processor as bp


@pytest.mark.asyncio
async def test_checkpoint(tmp_path, monkeypatch):
    @asynccontextmanager
    async def browser(cfg):
        yield None

    async def process(value, *args):
        if value == "bad":
            raise ValueError()
        await asyncio.sleep(0.01)
        return Company(domain=value)

    monkeypatch.setattr(bp, "chromium", browser)
    monkeypatch.setattr(bp, "process", process)
    records = []

    def write(path, b):
        from agent_creeper.utils.json_writer import write

        write(path, b)
        records.append(Batch.model_validate_json(path.read_bytes()))

    monkeypatch.setattr(bp, "write", write)
    path = await bp.batch(
        ["example.org", "bad"], Config(output_file=str(tmp_path / "dir/out.json"))
    )
    assert len(records) == 2 and records[0].metadata.failed == 1
    assert records[-1].companies[0].domain == "example.org"
    assert records[-1].metadata.failed == 2 and list(path.parent.iterdir()) == [path]


def test_timestamped_paths(tmp_path, monkeypatch):
    from datetime import datetime

    from agent_creeper.utils import json_writer

    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 12, 20, 9, 5, 3)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(json_writer, "datetime", FixedClock)
    first = json_writer.output_path(Config().output_file)
    first.write_text("previous")
    second = json_writer.output_path(None)
    assert first == tmp_path / "output/company_data_20261220_090503.json"
    assert second.name == "company_data_20261220_090503_1.json"
    assert first.read_text() == "previous"
    assert json_writer.output_path("custom.json") == tmp_path / "custom.json"
