from agent_creeper.schemas import Company
from agent_creeper.services.confidence import confidence
from agent_creeper.services.validator import validate


def test_confidence():
    r = Company(domain="example.org")
    validate(r)
    assert confidence(r) == 0 and "leadership" in r.missing_fields
    r.company_overview = "One. Two."
    r.company_overview_source_url = "https://example.org/"
    validate(r)
    assert confidence(r) == 0.35 and r.status == "partial"
