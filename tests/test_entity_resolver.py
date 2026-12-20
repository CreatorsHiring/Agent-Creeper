from agent_creeper.schemas import Company, Evidence, Member
from agent_creeper.services.entity_resolver import resolve


def test_ambiguity():
    p = Member(
        name="Ada Doe",
        role="CEO",
        quote="Ada Doe CEO",
        source_url="https://example.org/",
    )
    r = Company(domain="example.org", leadership=[p])
    docs = [
        Evidence(
            url="https://linkedin.com/in/" + i,
            text="Ada Doe Chief Executive Officer Example",
        )
        for i in "ab"
    ]
    resolve(r, docs, 0.85)
    assert not p.linkedin_url and p.linkedin_verification.status == "ambiguous"
    docs[1].text = "Ada Doe CEO Other"
    resolve(r, docs, 0.85)
    assert p.linkedin_url.endswith("/a")
    resolve(r, docs[1:], 0.85)
    assert not p.linkedin_url
