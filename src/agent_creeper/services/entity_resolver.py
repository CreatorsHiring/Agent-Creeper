import re
from urllib.parse import urlsplit

from rapidfuzz.fuzz import token_set_ratio

from ..schemas import Verification
from ..utils.url_utils import official


def norm(value):
    return " ".join(
        re.findall(
            r"\w+",
            value.casefold()
            .replace("chief executive officer", "ceo")
            .replace("co-founder", "founder")
            .replace("cofounder", "founder"),
        )
    )


def matches(value, text):
    return bool(value and f" {norm(value)} " in f" {norm(text)} ")


def resolve(result, docs, threshold, conflicts=()):
    for member in result.leadership:
        scores = {}
        direct = set()
        company = result.company_name or result.domain.split(".")[0]
        for d in docs:
            candidates = {}
            if official(d.url, result.domain) and d.status == 200:
                candidates.update(d.profiles)
            if official(d.url, "linkedin.com") and re.fullmatch(
                "/in/[^/]+/?", urlsplit(d.url).path
            ):
                candidates[d.url.split("?")[0].rstrip("/")] = d.text
            for url, text in candidates.items():
                named = matches(member.name, text) and len(member.name.split()) >= 2
                first_party = (
                    d.status == 200
                    and named
                    and d.url == member.source_url
                    and matches(member.role, text)
                )
                if first_party:
                    direct.add(url)
                company_ok = first_party or matches(company, text)
                role_ok = matches(member.role, text)
                score = (
                    0.25 * token_set_ratio(norm(member.name), norm(text)) / 100
                    + 0.4 * company_ok
                    + 0.2 * role_ok
                )
                score += sum(
                    w
                    for attr, w in [(member.location, 0.1), (member.industry, 0.05)]
                    if matches(attr, member.quote) and matches(attr, text)
                )
                valid = (
                    named
                    and d.url not in conflicts
                    and company_ok
                    and role_ok
                    and not re.search(
                        r"\b(former|previously|ex-|left)\b", text, re.IGNORECASE
                    )
                )
                if url in direct and not first_party:
                    continue
                scores[url] = (round(score, 4), valid, d.url)
        plausible = [u for u, (s, ok, _) in scores.items() if ok and s >= threshold]
        if len(direct) == 1:
            plausible = [u for u in plausible if u in direct]
        chosen = plausible[0] if len(plausible) == 1 else None
        member.linkedin_url = chosen
        member.linkedin_verification = Verification(
            status="verified"
            if chosen
            else "ambiguous"
            if plausible
            else "unverified"
            if scores
            else "not_found",
            identity_match_score=scores[chosen][0]
            if chosen
            else max((v[0] for v in scores.values()), default=None),
            source_urls=list(
                dict.fromkeys([member.source_url] + [v[2] for v in scores.values()])
            ),
        )
