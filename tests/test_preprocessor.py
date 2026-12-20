from pathlib import Path

from agent_creeper.config import Config
from agent_creeper.tools.preprocessor import context, preprocess, tokens


def test_content():
    d = preprocess(
        "https://example.org/",
        Path("tests/fixtures/home.html").read_text(),
        200,
        "example.org",
    )
    assert d.emails == ["sales@example.org"] and "Ada" in next(
        iter(d.profiles.values())
    )
    s = context([d, d], Config(max_context_tokens=80))
    assert tokens(s) <= 80 and "junk" not in s and s.count("Developer platform") == 1
