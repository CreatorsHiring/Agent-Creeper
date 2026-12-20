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


def profile_lines(doc, name):
    """Read the profile owner's headline and present positions, excluding activity."""
    body = doc.text.removeprefix(doc.title).strip()
    heading = re.match(r"^# +([^\n]+)", body)
    owner = heading[1] if heading else re.split(r"\s+[-|\u2013\u2014]\s+", doc.title)[0]
    parts = norm(name).split()
    slug = urlsplit(doc.url).path.rstrip("/").split("/")[-1].lower().replace("-", "")
    abbreviated = (
        len(parts) == 2
        and norm(owner) == parts[0] + " " + parts[1][0]
        and slug == "".join(parts)
    )
    if norm(owner) != norm(name) and not abbreviated:
        return []
    lines = []
    if not heading and not doc.title.startswith("http"):
        lines.append(doc.title)
    section = ""
    for line in body.splitlines():
        if line.startswith("## "):
            section = norm(line)
        elif section == "experience" and re.search(
            r"\b(present|current|now)\b", line, re.I
        ):
            lines.append(line)
        elif not section and (
            line.startswith(("Headline:", "Current role:"))
            or not heading
            and line.startswith(name)
        ):
            lines.append(line)
    if abbreviated:
        lines = [
            line
            for line in lines
            if re.search(r"\b(present|current|now)\b", line, re.I)
            and line.startswith("-")
        ]
    return [name + " " + line for line in lines] or [name]


def role_match(role, text):
    return matches(role, text) or any(
        matches(key, role) and matches(key, text)
        for key in ("founder", "ceo", "cto", "coo")
    )


def brand(result):
    name = result.company_name or result.domain.split(".")[0]
    return re.sub(
        r"(?i),?\s+(?:incorporated|inc|ltd|limited|llc|corp|corporation|gmbh|plc)\.?$",
        "",
        name,
    )


def resolve(result, docs, threshold, conflicts=()):
    for member in result.leadership:
        scores = {}
        direct = set()
        company = brand(result)
        for d in sorted(docs, key=lambda d: not official(d.url, result.domain)):
            candidates = {}
            if official(d.url, result.domain) and d.status == 200:
                candidates.update(d.profiles)
            if official(d.url, "linkedin.com") and re.fullmatch(
                "/in/[^/]+/?", urlsplit(d.url).path
            ):
                profile = d.url.split("?")[0].rstrip("/")
                lines = profile_lines(d, member.name)
                if not lines:
                    continue
                candidates[profile] = max(
                    lines,
                    key=lambda line: (
                        matches(company, line),
                        role_match(member.role, line),
                    ),
                )
            for url, text in candidates.items():
                named = matches(member.name, text) and len(member.name.split()) >= 2
                first_party = (
                    d.status == 200
                    and named
                    and official(d.url, result.domain)
                    and role_match(member.role, text)
                )
                if first_party:
                    direct.add(url)
                company_ok = first_party or matches(company, text)
                role_ok = role_match(member.role, text)
                score = (
                    0.25 * token_set_ratio(norm(member.name), norm(text)) / 100
                    + 0.4 * company_ok
                    + 0.2 * role_ok
                )
                valid = (
                    named
                    and d.url not in conflicts
                    and company_ok
                    and role_ok
                    and not re.search(
                        r"\b(former|previously|ex-|left|retired|past)\b",
                        text,
                        re.IGNORECASE,
                    )
                )
                if url in direct and not first_party:
                    continue
                if not first_party and url in scores and scores[url][1] and not valid:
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
                dict.fromkeys(
                    [member.source_url]
                    + (
                        [scores[chosen][2]]
                        if chosen
                        else [v[2] for v in scores.values()]
                    )
                )
            ),
        )
