from agent_creeper.tools.link_discovery import links


def test_links():
    d = links(
        '<a href="/team#f">Team</a><a href="/team?utm_a=b">Team</a><a href="/login">About</a><a href="/pricing">Pricing</a>',
        "https://example.org",
        "example.org",
    )
    assert (
        len(d) == 2
        and d["https://example.org/team"][0] > d["https://example.org/pricing"][0]
    )
