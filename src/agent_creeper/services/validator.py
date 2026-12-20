def validate(result):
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
    unresolved = [p.name for p in result.leadership if not p.linkedin_url]
    if unresolved:
        missing.append("leadership.linkedin_url")
    result.missing_fields = missing
    return unresolved
