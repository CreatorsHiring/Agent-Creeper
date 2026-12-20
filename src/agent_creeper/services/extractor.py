import re

from ..llm.prompts import SYSTEM
from ..schemas import Audience, Contact, Extraction, Member
from ..tools.preprocessor import context
from ..utils.url_utils import official

PLACE = r"[A-Z][\w'-]*(?: [A-Z][\w'-]*)*(?:, [A-Z][\w'-]*(?: [A-Z][\w'-]*)*){0,2}"
LOCATION = re.compile(
    rf"(?P<place>{PLACE}(?: (?:and|&) {PLACE})?)(?=[.\n;|]|$| and |, [a-z]| as well as | \[\.\.\.\])"
)


def headquarters(result, docs):
    """Prefer company statements and reconcile city-only and qualified mentions."""
    if result.company_headquarters:
        return
    label = re.escape(result.company_name or result.domain.split(".")[0])
    statement = re.compile(
        rf"\b{label}\s+(?:is (?:dual-)?headquartered in|has (?:its |dual |two |its global )?headquarters in)\s+",
        re.I,
    )
    field = re.compile(
        r"(?im)^(?:[-*#| ]+)?(?:global |corporate )?(?:headquarters|HQ)(?:\s*[:|]\s*|[ \t]*\n[ \t]*)"
    )
    for first_party in (True, False):
        candidates = {}
        for doc in docs:
            if official(doc.url, result.domain) != first_party or official(
                doc.url, "linkedin.com"
            ):
                continue
            text = doc.text.replace("**", "")
            markers = list(statement.finditer(text))
            if (
                re.search(rf"\b{label}\b", doc.title, re.I)
                or result.domain in text[:250].lower()
            ):
                markers.extend(field.finditer(text))
            for marker in markers:
                found = LOCATION.match(text, marker.end())
                if not found:
                    continue
                place = found["place"]
                if re.match(
                    r"(?i)^(global|remote|worldwide|distributed|unknown)\b", place
                ):
                    continue
                cities = tuple(
                    part.split(",")[0].casefold()
                    for part in re.split(r" (?:and|&) ", place)
                )
                if len(cities) == 1 and "dual" in marker[0].lower():
                    continue
                candidates.setdefault(cities, []).append((place, doc.url))
        if candidates:
            # Separate branch offices must never be combined into invented dual HQs.
            if len(candidates) == 1:
                values = next(iter(candidates.values()))
                result.company_headquarters, result.source_urls.company_headquarters = (
                    max(values, key=lambda pair: len(pair[0]))
                )
            return


def contacts(result, docs):
    seen = {c.email for c in result.contact_points}
    for d in docs:
        for email in d.emails:
            if email not in seen and official(d.url, result.domain):
                purpose = email.split("@")[0]
                result.contact_points.append(
                    Contact(
                        email=email,
                        purpose="General inquiries"
                        if purpose in ("info", "hello", "contact")
                        else purpose.capitalize(),
                        source_url=d.url,
                    )
                )
                seen.add(email)


def add_founder_lists(result, docs):
    """Recover explicitly labelled group captions without assigning executive titles."""
    known = {p.name.casefold() for p in result.leadership}
    for doc in docs:
        if doc.status != 200 or not official(doc.url, result.domain):
            continue
        for line in doc.text.splitlines():
            group = re.fullmatch(
                r"(?i)\s*Our (?:co[- ]?)?founders[:\s]+([^.!?]+)\.?(?: Photograph\.)?\s*",
                line,
            )
            if not group:
                continue
            names = re.split(r",\s*(?:and\s+)?|\s+(?:and|&)\s+", group[1])
            if len(names) < 2 or not all(
                re.fullmatch(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+){1,4}", n) for n in names
            ):
                continue
            for name in names:
                if name.casefold() not in known:
                    result.leadership.append(
                        Member(
                            name=name, role="Co-founder", quote=line, source_url=doc.url
                        )
                    )
                    known.add(name.casefold())


def supported_role(person):
    """Allow a founding verb to support a founder title, checking other titles separately."""
    quote = person.quote.casefold()
    if person.role.casefold() in quote:
        return True
    titles = re.split(r"\s*(?:,|&|\band\b)\s*", person.role.casefold())
    return all(
        bool(re.search(r"\b(?:co[- ]?)?found(?:ed|er)\b", quote))
        if title in ("co-founder", "cofounder", "founder")
        else bool(title and title in quote)
        for title in titles
    )


async def extract(result, docs, llm, cfg):
    text = context(docs, cfg)
    if not text:
        return
    data = await llm.generate(SYSTEM, result.domain + "\n" + text, Extraction)

    def plain(value):
        # Markdown formatting and typographic apostrophes can differ across pages.
        return " ".join(re.sub(r"[*#`]", "", value.replace("\u2019", "'")).split())

    def supported(fact, *, sentences=False):
        return fact and any(
            d.url == fact.source_url
            and not official(d.url, "linkedin.com")
            and plain(fact.quote)
            and (
                plain(fact.quote) in plain(d.text)
                or (
                    sentences
                    and all(
                        len(piece) > 15 and piece in plain(d.text)
                        for piece in re.split(r"(?<=[.!?])\s+", plain(fact.quote))
                    )
                )
            )
            and (
                official(d.url, result.domain)
                or result.domain.split(".")[0] in d.text.lower()
            )
            for d in docs
        )

    llm.conflicts.update(data.conflicting_profiles)
    name = data.company_name
    if (
        not result.company_name
        and supported(name)
        and not name.inferred
        and name.value.casefold() in name.quote.casefold()
    ):
        result.company_name = name.value
        result.source_urls.company_name = name.source_url
    hq = data.company_headquarters
    if (
        not result.company_headquarters
        and supported(hq)
        and not hq.inferred
        and hq.value.casefold() in hq.quote.casefold()
        and re.search(r"\b(?:headquarters?|headquartered|HQ)\b", hq.quote, re.I)
        and not re.match(r"(?i)^(global|remote|worldwide|distributed)\b", hq.value)
    ):
        result.company_headquarters = hq.value
        result.source_urls.company_headquarters = hq.source_url
    overview = data.company_overview
    if (
        not result.company_overview
        and supported(overview, sentences=True)
        and not overview.inferred
        and len(re.findall(r"[.!?](?:\s|$)", overview.value)) == 2
    ):
        result.company_overview = overview.value
        result.source_urls.company_overview = overview.source_url
    for f in data.target_audience if not result.target_audience else []:
        if supported(f) and all(
            a.audience.casefold() != f.value.casefold() for a in result.target_audience
        ):
            result.target_audience.append(
                Audience(
                    audience=f.value,
                    evidence_type="inferred" if f.inferred else "explicit",
                )
            )
            result.source_urls.target_audience[f.value] = f.source_url
    for p in data.leadership:
        official_card = any(
            d.url == p.source_url
            and d.status == 200
            and official(d.url, result.domain)
            and any(p.name in t and p.role in t for t in d.profiles.values())
            for d in docs
        )
        if (
            supported(p)
            and (
                official_card
                or result.domain.split(".")[0] in p.quote.lower()
                or any(
                    word in p.source_url.lower().split("/", 3)[-1]
                    for word in ("/team", "about", "company", "leadership")
                )
            )
            and p.name.lower() in p.quote.lower()
            and supported_role(p)
        ):
            existing = next(
                (
                    m
                    for m in result.leadership
                    if m.name.casefold() == p.name.casefold()
                ),
                None,
            )
            if not existing:
                result.leadership.append(Member(**p.model_dump()))
            elif "founder" in p.role.lower() and "founder" not in existing.role.lower():
                existing.role += (
                    " and Co-founder"
                    if re.search(r"\bco[- ]?founder", p.role, re.I)
                    else " and Founder"
                )
                existing.quote += " " + p.quote
