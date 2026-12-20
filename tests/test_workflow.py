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


def test_name_requires_official_attribution():
    from agent_creeper.schemas import Member
    from agent_creeper.services.validator import validate

    member = Member(
        name="Ada Doe",
        role="CEO",
        quote="Ada Doe, Example’s CEO",
        source_url="https://other.org/",
    )
    company = Company(domain="example.org", leadership=[member])
    validate(company)
    assert company.company_name is None
    member.source_url = "https://example.org/about"
    validate(company)
    assert company.company_name == "Example"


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
    quote = "Example builds tools for developers. Example is headquartered in London."

    async def fetch(target):
        return (
            target,
            f'<title>Example</title><p>{quote}</p><div>Ada Doe CEO of Example <a href="https://www.linkedin.com/in/ada">LinkedIn</a></div><footer>sales@example.org</footer>',
            200,
        )

    cfg = Config(gemini_api_key="test")
    r = Company(domain="example.org")
    llm = LLMService(cfg, r)

    async def generate(*args):
        base = {"quote": quote, "source_url": url, "inferred": False}
        return Extraction(
            company_name={**base, "value": "Example"},
            company_headquarters={**base, "value": "London"},
            company_overview={
                **base,
                "value": "Example builds tools. Developers use them.",
            },
            target_audience=[
                {**base, "value": "developers"},
                {**base, "value": "engineering teams", "inferred": True},
                {**base, "quote": "missing", "value": "astronauts"},
            ],
            leadership=[
                {
                    "source_url": url,
                    "quote": "Ada Doe CEO of Example",
                    "name": "Ada Doe",
                    "role": "CEO",
                }
            ],
        )

    monkeypatch.setattr(llm, "generate", generate)
    await workflow(cfg, fetch, llm, Search()).ainvoke({"result": r})
    assert r.status == "success"
    record = r.model_dump()
    assert list(record)[:5] == [
        "company_name",
        "company_headquarters",
        "company_overview",
        "target_audience",
        "source_urls",
    ]
    assert list(record["leadership"][0]) == [
        "name",
        "role",
        "linkedin_url",
        "source_url",
        "linkedin_verification",
    ]
    assert record["target_audience"] == [
        {"audience": "developers", "evidence_type": "explicit"},
        {"audience": "engineering teams", "evidence_type": "inferred"},
    ]
    assert record["source_urls"] == {
        "company_name": url,
        "company_headquarters": url,
        "company_overview": url,
        "target_audience": {"developers": url, "engineering teams": url},
    }
    assert r.metrics.search_queries == 0 and r.data_confidence_score == 1


@pytest.mark.asyncio
async def test_founder_search_and_targeted_profile():
    from agent_creeper.agent.nodes import Nodes
    from agent_creeper.schemas import Member

    cfg = Config(gemini_api_key="test")
    r = Company(
        domain="example.org",
        company_name="Example, Inc.",
        missing_fields=["leadership.linkedin_url"],
    )
    n = Nodes(cfg, None, LLMService(cfg, r), Search())
    state = {"result": r, "queries": []}
    q = (await n.search_planning_node(state))["query"]
    assert "founders of Example " in q
    state["queries"].append(q)
    r.leadership.append(
        Member(
            name="Ada Doe",
            role="Founder",
            quote="Ada Doe Founder of Example",
            source_url="https://example.org/",
        )
    )
    q = (await n.search_planning_node(state))["query"]
    assert q == "site:linkedin.com/in/ Ada Doe Example founder"
    state["queries"].append(q)
    assert (
        "LinkedIn accounts of the founders"
        in (await n.search_planning_node(state))["query"]
    )


def test_partial_roster_triggers_search_even_with_verified_ceo():
    from agent_creeper.agent.router import route
    from agent_creeper.schemas import Member
    from agent_creeper.services.extractor import add_founder_lists
    from agent_creeper.tools.preprocessor import preprocess

    url = "https://example.org/company"
    r = Company(
        domain="example.org",
        leadership=[
            Member(
                name="Ada Doe",
                role="CEO and Co-founder",
                source_url=url,
                quote="Ada Doe, CEO and Co-founder",
                linkedin_url="https://linkedin.com/in/ada",
            )
        ],
    )
    state = {"result": r, "queries": []}
    assert route(state, Config(), Search()) == "search_planning"
    doc = preprocess(
        url,
        '<img alt="Our Founders Alice Lee, Ada Doe, and Sam Jones. Photograph.">',
        200,
        r.domain,
    )
    add_founder_lists(r, [doc, doc])
    assert [p.name for p in r.leadership] == ["Ada Doe", "Alice Lee", "Sam Jones"]
    assert r.leadership[0].role == "CEO and Co-founder"
    assert all(p.source_url == url and p.name in p.quote for p in r.leadership)


@pytest.mark.asyncio
async def test_headquarters_fallback(monkeypatch):
    from agent_creeper.agent.nodes import Nodes
    from agent_creeper.schemas import Extraction
    from agent_creeper.services.extractor import extract
    from agent_creeper.services.validator import validate

    cfg = Config(gemini_api_key="test")
    r = Company(domain="example.org", company_name="Example")
    llm = LLMService(cfg, r)
    n = Nodes(cfg, None, llm, Search())
    doc = Evidence(url="https://example.org/", text="Example has an office in Paris.")

    async def generate(*args):
        return Extraction(
            company_name=None,
            company_overview=None,
            target_audience=[],
            leadership=[],
            company_headquarters={
                "value": "Paris",
                "source_url": doc.url,
                "quote": doc.text,
                "inferred": False,
            },
        )

    monkeypatch.setattr(llm, "generate", generate)
    await extract(r, [doc], llm, cfg)
    validate(r)
    assert r.company_headquarters is None
    q = (await n.search_planning_node({"result": r, "queries": []}))["query"]
    assert "headquarters" in q and q.startswith("site:" + r.domain)
    fallback = (await n.search_planning_node({"result": r, "queries": [q]}))["query"]
    assert "company headquarters location" in fallback and not fallback.startswith(
        "site:"
    )
    doc = Evidence(
        url="https://directory.org/example", text="Example is headquartered in Paris."
    )
    await extract(r, [doc], llm, cfg)
    assert (
        r.company_headquarters == "Paris"
        and r.source_urls.company_headquarters == doc.url
    )
