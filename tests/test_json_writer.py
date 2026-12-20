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
