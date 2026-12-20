import re

from ..llm.prompts import SYSTEM
from ..schemas import Contact, Extraction, Member
from ..tools.preprocessor import context
from ..utils.url_utils import official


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


async def extract(result, docs, llm, cfg):
    text = context(docs, cfg)
    if not text:
        return
    data = await llm.generate(SYSTEM, result.domain + "\n" + text, Extraction)

    def supported(fact):
        return fact and any(
            d.url == fact.source_url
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
        supported(name)
        and not name.inferred
        and name.value.casefold() in name.quote.casefold()
    ):
        result.company_name = name.value
    overview = data.company_overview
    if (
        supported(overview)
        and not overview.inferred
        and len(re.findall(r"[.!?](?:\s|$)", overview.value)) == 2
    ):
        result.company_overview = overview.value
        result.company_overview_source_url = overview.source_url
    for f in data.target_audience:
        if supported(f) and f.value.lower() not in map(
            str.lower, result.target_audience
        ):
            result.target_audience.append(f.value)
            result.target_audience_source_urls.append(f.source_url)
            if f.inferred:
                result.inferred_audience.append(f.value)
    for p in data.leadership:
        if (
            supported(p)
            and p.name.lower() in p.quote.lower()
            and p.role.lower() in p.quote.lower()
            and all(m.name.lower() != p.name.lower() for m in result.leadership)
        ):
            result.leadership.append(Member(**p.model_dump()))
