import re

from ..llm.prompts import SYSTEM
from ..schemas import Audience, Contact, Extraction, Member
from ..tools.preprocessor import context
from ..utils.url_utils import official


def headquarters(result, docs):
    """Accept explicit company statements even when model calls are unavailable."""
    if result.company_headquarters:
        return
    label = re.escape(result.company_name or result.domain.split(".")[0])
    pattern = re.compile(
        rf"(?i:\b{label} (?:is headquartered in|has its headquarters in) )"
        r"([A-Z][\w'-]*(?: [A-Z][\w'-]*)*(?:, [A-Z][\w'-]*(?: [A-Z][\w'-]*)*){0,2})"
        r"(?=[.\n;]|$| and |, where )"
    )
    for first_party in (True, False):
        candidates = {}
        for doc in docs:
            if official(doc.url, result.domain) != first_party or official(
                doc.url, "linkedin.com"
            ):
                continue
            for match in pattern.finditer(doc.text):
                candidates[match[1]] = doc.url
        if candidates:
            if len(candidates) == 1:
                result.company_headquarters, result.source_urls.company_headquarters = (
                    next(iter(candidates.items()))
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

    def supported(fact):
        return fact and any(
            d.url == fact.source_url
            and not official(d.url, "linkedin.com")
            and " ".join(fact.quote.split()) in " ".join(d.text.split())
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
        and supported(overview)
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
        if (
            supported(p)
            and (
                result.domain.split(".")[0] in p.quote.lower()
                or any(
                    word in p.source_url.lower().split("/", 3)[-1]
                    for word in ("/team", "about", "company", "leadership")
                )
            )
            and p.name.lower() in p.quote.lower()
            and supported_role(p)
            and all(m.name.lower() != p.name.lower() for m in result.leadership)
        ):
            result.leadership.append(Member(**p.model_dump()))
