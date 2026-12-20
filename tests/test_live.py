import json
import os
from pathlib import Path

import pytest

from agent_creeper.config import Config
from agent_creeper.schemas import Batch
from agent_creeper.services.batch_processor import batch


@pytest.mark.skipif(
    os.getenv("RUN_LIVE") != "1", reason="requires network and provider credentials"
)
@pytest.mark.asyncio
async def test_live():
    cfg = Config.load()
    assert (
        cfg.gemini_api_key.get_secret_value() and cfg.tavily_api_key.get_secret_value()
    )
    domains = json.loads(Path("examples/domains.json").read_text())
    data = Batch.model_validate_json((await batch(domains, cfg)).read_bytes())
    assert [c.domain for c in data.companies] == domains
    assert all(c.company_overview and c.metrics.input_tokens for c in data.companies)
