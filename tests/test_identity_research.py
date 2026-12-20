import pytest

from agent_creeper.schemas import Company, Evidence, Member
from agent_creeper.services.entity_resolver import resolve
from agent_creeper.services.identity_review import Review, review


def reference():
    return Company(
        domain="example.org",
        leadership=[
            Member(name="Ada Doe", role="CEO", source_url="https://example.org/team")
        ],
    )


def candidate(body, slug="adadoe"):
    url = "https://www.linkedin.com/in/" + slug
    return Evidence(url=url, title=url, text=url + " # Ada Doe\n" + body)


@pytest.mark.parametrize(
    "body",
    [
        "Example CEO",
        "Headline: Example CEO",
        "CEO @ Example",
        "## Experience\n- CEO at Example (2020 to present)",
    ],
)
def test_formats(body):
    c = reference()
    doc = candidate(body)
    resolve(c, [doc], 0.85)
    assert c.leadership[0].linkedin_url == doc.url


def test_margin_and_reverse_evidence():
    c = reference()
    docs = [candidate("Example CEO"), candidate("CEO of Example", "ada-doe-123")]
    resolve(c, docs, 0.85)
    assert c.leadership[0].linkedin_verification.status == "ambiguous"
    bio = Evidence(
        url="https://conference.org/speaker",
        text="Ada Doe, CEO of Example. https://linkedin.com/in/adadoe",
    )
    resolve(c, docs + [bio], 0.85)
    assert c.leadership[0].linkedin_url == docs[0].url
    assert bio.url in c.leadership[0].linkedin_verification.source_urls


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "quote,expected", [("Current role: Chief Executive", True), ("fabrication", False)]
)
async def test_semantic_requires_verbatim_evidence(quote, expected):
    class Model:
        available = True

        async def generate(self, *args):
            return Review(
                decisions=[
                    {
                        "index": 0,
                        "verdict": "supported",
                        "role_quote": quote,
                        "company_quote": "Headline: Example",
                    }
                ]
            )

    c = reference()
    docs = [candidate("Headline: Example\nCurrent role: Chief Executive")]
    cache = {}
    await review(resolve(c, docs, 0.85), c, Model(), cache)
    resolve(c, docs, 0.85, semantic=cache)
    assert bool(c.leadership[0].linkedin_url) == expected


def test_former_employer_and_activity_rejected():
    c = reference()
    resolve(c, [candidate("Former CEO at Example\n## Activity\nExample CEO")], 0.85)
    assert not c.leadership[0].linkedin_url


def test_linked_cards_keep_individual_owners():
    from agent_creeper.tools.preprocessor import preprocess

    html = '<section><a href="https://linkedin.com/in/adadoe">Ada Doe CEO</a><a href="https://linkedin.com/in/samlee">Sam Lee CTO</a></section>'
    doc = preprocess("https://example.org/team", html, 200, "example.org")
    c = reference()
    resolve(c, [doc], 0.85)
    assert c.leadership[0].linkedin_url == "https://linkedin.com/in/adadoe"


def test_same_title_requires_owner_evidence():
    c = reference()
    docs = [
        Evidence(
            url="https://linkedin.com/in/" + slug,
            title="Ada Doe - Example CEO",
            text="Ada Doe - Example CEO # Ada Doe\n" + body,
        )
        for slug, body in [("ada-doe-abc", "## About"), ("adadoe", "Example CEO")]
    ]
    resolve(c, docs, 0.85)
    assert c.leadership[0].linkedin_url == docs[1].url


@pytest.mark.asyncio
async def test_research_fairness_and_trace():
    from agent_creeper.agent.nodes import Nodes
    from agent_creeper.agent.router import route
    from agent_creeper.config import Config
    from agent_creeper.llm.client import LLMService

    class Empty:
        client = True

        async def run(self, q, r):
            r.metrics.search_queries += 1
            return []

    c = reference()
    c.leadership.append(
        Member(name="Bob Doe", role="Founder", source_url="https://example.org/team")
    )
    cfg = Config(max_search_requests=2, save_research_trace=True)
    n = Nodes(cfg, None, LLMService(cfg, c), Empty())
    state = {"result": c, "queries": [], "evidence": [], "external": []}
    c.missing_fields = ["leadership.linkedin_url"]
    for name in ["Bob Doe", "Ada Doe"]:
        assert route(state, cfg, n.search) == "search_planning"
        state.update(await n.search_planning_node(state))
        assert name in state["query"]
        state.update(await n.search_node(state))
    assert route(state, cfg, n.search) == "finalize"
    assert len(c.trace) == 2 and "trace" not in c.model_dump()
