import re
import unicodedata
from urllib.parse import urlsplit

from rapidfuzz.fuzz import token_sort_ratio

from ..schemas import Verification
from ..utils.url_utils import official

PROFILE = re.compile(r"(?i)\b(?:[\w-]+\.)?linkedin\.com/in/([\w%-]+)")
PAST = re.compile(
    r"\b(former(?:ly)?|previously|ex-|left|retired|past|until)\b|(?:to|[-–])\s*(?:[a-z]{3,9} )?\d{4}\b",
    re.I,
)


def norm(value):
    text = "".join(
        c
        for c in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(c)
    )
    for title, key in (
        ("chief executive officer", "ceo"),
        ("chief technology officer", "cto"),
        ("chief operating officer", "coo"),
        ("chief financial officer", "cfo"),
    ):
        text = text.replace(title, key)
    return " ".join(re.findall(r"\w+", re.sub(r"\bco[- ]?founder\b", "founder", text)))


def matches(value, text):
    return bool(norm(value) and f" {norm(value)} " in f" {norm(text)} ")


def role_match(role, text):
    return matches(role, text) or any(
        matches(k, role) and matches(k, text)
        for k in ("founder", "ceo", "cto", "coo", "cfo", "president")
    )


def brand(result):
    name = re.sub(
        r"(?i),?\s+(?:incorporated|inc|ltd|limited|llc|corp|corporation|gmbh|plc)\.?$",
        "",
        result.company_name or result.domain.split(".")[0],
    )
    label = result.domain.split(".")[0]
    if name.lower().startswith(label + " ") and (
        result.company_overview or ""
    ).lower().startswith(label + " "):
        return name.split()[0]
    return name


def canonical(url):
    if not official(url, "linkedin.com"):
        return None
    match = re.fullmatch(r"/in/([\w%-]+)(?:/[a-z]{2})?/?", urlsplit(url).path, re.I)
    return (
        "https://" + urlsplit(url).hostname + "/in/" + match[1].lower()
        if match
        else None
    )


def profile_lines(doc, name):
    """Keep only owner metadata and current experience, excluding activity and endorsements."""
    body = doc.text.removeprefix(doc.title).strip()
    heading = re.match(r"^#{1,3}\s+([^\n]+)", body)
    title = "" if doc.title.startswith("http") else doc.title
    owner = re.split(
        r"\s+[-|–—·]\s+|,\s+", heading[1] if heading else title or body.split("\n")[0]
    )[0]
    parts = norm(name).split()
    slug = canonical(doc.url).split("/")[-1].replace("-", "")
    short = (
        len(parts) == 2
        and norm(owner) == parts[0] + " " + parts[1][0]
        and slug == "".join(parts)
    )
    if norm(owner) != norm(name) and not short:
        return []
    lines = []
    if title and matches(name, title) and not short:
        lines.append(title)
    section = ""
    for raw in body.splitlines():
        line = raw.strip()
        if re.match(
            r"(?i)^#*\s*(?:recent activity|activity|posts|recommendations|education|likes|comments)\b",
            line,
        ):
            break
        if re.match(r"(?i)^#*\s*experience\s*:?\s*$", line):
            section = "experience"
            continue
        if line.startswith("## "):
            section = "other"
        if section == "experience":
            if re.search(r"\b(present|current|now)\b", line, re.I):
                lines.append(line)
        elif (
            not section
            and not short
            and len(lines) < 6
            and len(line) < 220
            and not re.search(
                r"(?i)^(location|followers|connections|seniority|description):|reposted|liked:",
                line,
            )
        ):
            lines.append(line)
    return list(dict.fromkeys(lines)) or [name]


def corroboration(docs, slug, member, company):
    links = []
    for d in docs:
        if official(d.url, "linkedin.com"):
            continue
        for m in PROFILE.finditer(d.text):
            if m[1].lower() != slug:
                continue
            window = d.title + " " + d.text[max(0, m.start() - 350) : m.end() + 250]
            if (
                matches(member.name, window)
                and matches(company, window)
                and role_match(member.role, window)
                and len(set(PROFILE.findall(window))) == 1
                and not PAST.search(window)
            ):
                links.append(d.url)
    return list(dict.fromkeys(links))


def resolve(result, docs, threshold, conflicts=(), semantic=None, margin=0.08):
    """Aggregate by profile slug. A close second requires independent evidence."""
    rows = []
    company = brand(result)
    for member in result.leadership:
        pool = {}
        for d in docs:
            profile = canonical(d.url)
            entries = []
            if profile:
                lines = profile_lines(d, member.name)
                if not lines:
                    rows.append(
                        {
                            "name": member.name,
                            "url": profile,
                            "reason": "owner mismatch or missing",
                            "score": 0,
                        }
                    )
                    continue
                entries.append((profile, lines, False))
            if d.status == 200 and official(d.url, result.domain):
                entries.extend(
                    (canonical(u), [t], True)
                    for u, t in d.profiles.items()
                    if matches(member.name, t)
                )
            for url, lines, first in entries:
                if not url:
                    continue
                slug = url.split("/")[-1]
                item = pool.setdefault(
                    slug,
                    {
                        "name": member.name,
                        "url": url,
                        "lines": [],
                        "sources": [],
                        "direct": False,
                        "blocked": False,
                    },
                )
                item["sources"].append(d.url)
                item["blocked"] |= d.url in conflicts
                item["direct"] |= first and any(
                    role_match(member.role, t) for t in lines
                )
                item["lines"].extend(t for t in lines if t and t not in item["lines"])
        for slug, item in pool.items():
            direct = item["direct"]
            links = corroboration(docs, slug, member, company)
            item["sources"] = list(dict.fromkeys(item["sources"] + links))
            lines = item["lines"]
            current = [line for line in lines if not PAST.search(line)]
            affiliated = [line for line in current if matches(company, line)]
            joint = any(role_match(member.role, line) for line in affiliated)
            # A duplicated search title alone is weak when a structured body exists.
            if any(line.startswith("# ") for line in lines):
                joint = any(
                    role_match(member.role, t) and not matches(member.name, t)
                    for t in affiliated
                )
            key = (member.name, slug)
            judgment = (semantic or {}).get(key)
            conflict = (
                item["blocked"]
                or judgment == "conflict"
                or any(PAST.search(t) and matches(company, t) for t in lines)
            )
            employment = direct or joint or judgment == "supported"
            company_ok = direct or bool(affiliated) or bool(links)
            role_ok = (
                employment
                or bool(links)
                or any(role_match(member.role, t) for t in current)
            )
            consistent = norm(member.name).replace(" ", "") == slug.replace("-", "")
            weights = {
                "name": 0.25,
                "company": 0.30 * company_ok,
                "role": 0.20 * role_ok,
                "current": 0.10 * employment,
                "corroboration": 0.10 * bool(links or direct),
                "slug": 0.05 * consistent,
            }
            score = round(sum(weights.values()), 4)
            valid = (
                not conflict
                and len(member.name.split()) >= 2
                and company_ok
                and role_ok
                and (employment or bool(links))
                and score >= threshold
            )
            item.update(
                score=score,
                weights=weights,
                semantic=judgment,
                valid=valid,
                similarity=token_sort_ratio(
                    norm(member.name), norm(slug.replace("-", " "))
                ),
                reason="conflict"
                if conflict
                else "eligible"
                if valid
                else "insufficient affiliation or role",
            )
            rows.append(item)
        ranked = sorted(
            pool.values(), key=lambda x: (x["direct"], x["score"]), reverse=True
        )
        eligible = [x for x in ranked if x["valid"]]
        chosen = eligible[0] if eligible else None
        if (
            len(eligible) > 1
            and chosen["direct"] == eligible[1]["direct"]
            and round(chosen["score"] - eligible[1]["score"], 4) < margin
        ):
            chosen = None
            for x in eligible:
                x["reason"] = "ambiguous"
        if chosen:
            chosen["reason"] = "verified"
        member.linkedin_url = chosen["url"] if chosen else None
        support = [chosen] if chosen else ranked
        member.linkedin_verification = Verification(
            status="verified"
            if chosen
            else "ambiguous"
            if eligible
            else "unverified"
            if pool
            else "not_found",
            identity_match_score=support[0]["score"] if support else None,
            source_urls=list(
                dict.fromkeys(
                    [member.source_url] + [u for x in support for u in x["sources"]]
                )
            ),
        )
    return rows
