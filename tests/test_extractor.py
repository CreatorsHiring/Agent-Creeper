from types import SimpleNamespace as NS

import pytest
from pydantic import ValidationError

from agent_creeper.config import Config
from agent_creeper.llm.client import LLMService
from agent_creeper.schemas import Company, Extraction


def test_schema():
    with pytest.raises(ValidationError):
        Extraction.model_validate({})
    with pytest.raises(ValidationError):
        Company(domain="a", data_confidence_score=2)


@pytest.mark.asyncio
async def test_budget(monkeypatch):
    import litellm

    async def mock(**kw):
        assert kw["response_format"] is Extraction and not kw["num_retries"]
        return NS(
            usage=NS(prompt_tokens=5, completion_tokens=3),
            choices=[
                NS(
                    message=NS(
                        content='{"company_name":null,"company_overview":null,"target_audience":[],"leadership":[]}'
                    )
                )
            ],
        )

    monkeypatch.setattr(litellm, "acompletion", mock)
    monkeypatch.setattr(litellm, "completion_cost", lambda **kw: 0.01)
    llm = LLMService(
        Config(max_llm_calls=1, gemini_api_key="test"), Company(domain="example.org")
    )
    assert isinstance(await llm.generate("a", "b", Extraction), Extraction)
    with pytest.raises(RuntimeError):
        await llm.generate("a", "b")
    assert llm.metrics.input_tokens == 5 and llm.metrics.llm_calls == 1


def test_founder_verb_does_not_imply_executive_position():
    from agent_creeper.schemas import Person
    from agent_creeper.services.extractor import supported_role

    person = Person(
        name="Ada Doe",
        role="Co-founder",
        quote="Ada Doe co-founded Example.",
        source_url="https://example.org/",
    )
    assert supported_role(person)
    person.role = "Co-founder and CEO"
    assert not supported_role(person)


def test_headquarters_prefers_official_company_statement():
    from agent_creeper.schemas import Evidence
    from agent_creeper.services.extractor import headquarters

    result = Company(domain="example.org")
    headquarters(
        result,
        [
            Evidence(
                url="https://directory.com/", text="Example is headquartered in Paris."
            ),
            Evidence(
                url="https://example.org/",
                text="Example is headquartered in San Francisco and has an office in Berlin.",
            ),
        ],
    )
    assert result.company_headquarters == "San Francisco"
    assert result.source_urls.company_headquarters == "https://example.org/"


def test_headquarters_dual_and_directory_labels():
    from agent_creeper.schemas import Evidence
    from agent_creeper.services.extractor import headquarters

    result = Company(domain="example.org")
    official = Evidence(
        url="https://example.org/press",
        text="Example has dual headquarters in London and Dublin, as well as offices in Paris.",
    )
    directory = Evidence(
        url="https://directory.com/example",
        title="Example",
        text="Headquarters: London, England, United Kingdom",
    )
    headquarters(result, [directory, official])
    assert result.company_headquarters == "London and Dublin"
    assert result.source_urls.company_headquarters == official.url
    result = Company(domain="example.org")
    shorter = Evidence(
        url="https://info.com/example", text="Example is headquartered in London."
    )
    headquarters(result, [shorter, directory])
    assert result.company_headquarters == "London, England, United Kingdom"
    assert result.source_urls.company_headquarters == directory.url


def test_headquarters_unrelated_and_conflicting():
    from agent_creeper.schemas import Evidence
    from agent_creeper.services.extractor import headquarters

    result = Company(domain="example.org")
    unrelated = Evidence(
        url="https://other.org/", title="Other", text="Headquarters: Paris"
    )
    headquarters(result, [unrelated])
    assert result.company_headquarters is None
    headquarters(
        result,
        [
            Evidence(
                url="https://directory.com/",
                text="Example is headquartered in Paris. Example is headquartered in London.",
            )
        ],
    )
    assert result.company_headquarters is None
