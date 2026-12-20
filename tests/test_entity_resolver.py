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
            url="https://linkedin.com/in/ada-doe-" + i,
            title="Ada Doe - CEO at Example",
            text="Ada Doe Chief Executive Officer Example",
        )
        for i in "ab"
    ]
    resolve(r, docs, 0.85)
    assert not p.linkedin_url and p.linkedin_verification.status == "ambiguous"
    docs[1].title = docs[1].text = "Ada Doe - CEO at Other"
    resolve(r, docs, 0.85)
    assert p.linkedin_url.endswith("-a")
    resolve(r, docs[1:], 0.85)
    assert not p.linkedin_url

    docs[0].title = "Another Person - Example"
    docs[0].url = "https://linkedin.com/in/another-person"
    resolve(r, docs, 0.85)
    assert p.linkedin_url is None


def test_tavily_owner_current_position_and_official_priority():
    p = Member(
        name="Ada Doe",
        role="Founder",
        quote="Ada Doe Founder of Example",
        source_url="https://example.org/",
    )
    r = Company(domain="example.org", leadership=[p])

    def profile(slug, body):
        url = "https://linkedin.com/in/" + slug
        return Evidence(url=url, title=url, text=url + " # " + body)

    past = profile("old", "Ada Doe\n## Experience\n- Founder at Example (2011 to 2016)")
    mention = profile("other", "Other Name\n## Activity\nAda Doe Founder at Example")
    current = profile(
        "nickname", "Ada Doe\n## Experience\n- Founder at Example (2020 to present)"
    )
    resolve(r, [past, mention], 0.85)
    assert p.linkedin_url is None
    resolve(r, [past, mention, current], 0.85)
    assert p.linkedin_url == current.url
    direct = Evidence(
        url="https://example.org/team",
        status=200,
        text="Ada Doe Founder",
        profiles={"https://linkedin.com/in/official": "Ada Doe Founder"},
    )
    resolve(r, [current, direct], 0.85)
    assert p.linkedin_url.endswith("/official")


def test_abbreviated_name_requires_full_slug_and_present_role():
    p = Member(
        name="Ada Doe",
        role="Founder",
        quote="Ada Doe Founder of Example",
        source_url="https://example.org/",
    )
    r = Company(domain="example.org", company_name="Example, Inc.", leadership=[p])
    doc = Evidence(
        url="https://linkedin.com/in/adadoe",
        text="# Ada D\nHeadline: Founder at Example",
    )
    resolve(r, [doc], 0.85)
    assert not p.linkedin_url
    doc.text += "\n## Experience\n- Founder at Example (2021 to present)"
    resolve(r, [doc], 0.85)
    assert p.linkedin_url == doc.url
    doc.url = "https://linkedin.com/in/adadavis"
    resolve(r, [doc], 0.85)
    assert not p.linkedin_url
