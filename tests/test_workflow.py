import pytest

from agent_creeper.agent.workflow import workflow
from agent_creeper.config import Config
from agent_creeper.llm.client import LLMService
from agent_creeper.schemas import Company, Evidence


class Search:
    client = True

    async def run(self, q, r):
        r.metrics.search_queries += 1
        return [
            Evidence(
                url="https://example.org/contact",
                text="sales@example.org",
                emails=["sales@example.org"],
            )
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize("budget", [0, 1])
async def test_graph(budget):
    async def fetch(url):
        raise TimeoutError()

    r = Company(domain="example.org")
    cfg = Config(max_search_requests=budget)
    state = await workflow(cfg, fetch, LLMService(cfg, r), Search()).ainvoke(
        {"result": r}
    )
    assert state["result"].metrics.search_queries == budget
    assert len(r.contact_points) == budget
    assert r.status == ("partial" if budget else "failed")


@pytest.mark.asyncio
async def test_supported_success(monkeypatch):
    from agent_creeper.schemas import Extraction

    url = "https://example.org/"
    quote = "Example builds tools for developers."

    async def fetch(target):
        return (
            target,
            f'<title>Example</title><p>{quote}</p><div>Ada Doe CEO <a href="https://www.linkedin.com/in/ada">LinkedIn</a></div><footer>sales@example.org</footer>',
            200,
        )

    cfg = Config(gemini_api_key="test")
    r = Company(domain="example.org")
    llm = LLMService(cfg, r)

    async def generate(*args):
        base = {"quote": quote, "source_url": url, "inferred": False}
        return Extraction(
            company_name={**base, "value": "Example"},
            company_overview={
                **base,
                "value": "Example builds tools. Developers use them.",
            },
            target_audience=[
                {**base, "value": "developers"},
                {**base, "quote": "missing", "value": "astronauts"},
            ],
            leadership=[
                {
                    "source_url": url,
                    "quote": "Ada Doe CEO",
                    "name": "Ada Doe",
                    "role": "CEO",
                }
            ],
        )

    monkeypatch.setattr(llm, "generate", generate)
    await workflow(cfg, fetch, llm, Search()).ainvoke({"result": r})
    assert r.status == "success" and r.target_audience == ["developers"]
    assert r.metrics.search_queries == 0 and r.data_confidence_score == 1
