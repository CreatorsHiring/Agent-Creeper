import re

from ..utils.url_utils import official


def documented_name(result):
    """Recover exact brand spelling only from explicit first-party role attribution."""
    label = re.escape(result.domain.split(".")[0])
    for member in result.leadership:
        if not official(member.source_url, result.domain):
            continue
        role = re.escape(member.role)
        match = re.search(
            rf"\b({label})['’]s\s+{role}\b|\b{role}\s+(?:at|of)\s+({label})\b",
            member.quote,
            re.IGNORECASE,
        )
        if match:
            result.source_urls.company_name = member.source_url
            return match[1] or match[2]
    return None


def validate(result):
    if not result.company_name:
        result.company_name = documented_name(result)
    fields = [
        "company_name",
        "company_overview",
        "target_audience",
        "contact_points",
        "leadership",
    ]
    missing = [field for field in fields if not getattr(result, field)]
    result.status = (
        "success"
        if not missing
        else "failed"
        if all(field in missing for field in fields[1:])
        else "partial"
    )
    if not result.company_headquarters:
        missing.append("company_headquarters")
    unresolved = [p.name for p in result.leadership if not p.linkedin_url]
    if unresolved:
        missing.append("leadership.linkedin_url")
    result.missing_fields = missing
    return unresolved
