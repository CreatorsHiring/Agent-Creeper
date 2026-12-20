from ..utils.url_utils import official


def confidence(r):
    urls = set(
        filter(
            None,
            [
                r.company_overview_source_url,
                *r.target_audience_source_urls,
                *[p.source_url for p in r.contact_points + r.leadership],
            ],
        )
    )
    quality = sum(official(u, r.domain) for u in urls) / max(1, len(urls))
    verified = sum(bool(p.linkedin_url) for p in r.leadership) / max(
        1, len(r.leadership)
    )
    return round(
        0.25 * bool(r.company_overview and r.company_overview_source_url)
        + 0.2 * bool(r.target_audience and r.target_audience_source_urls)
        + 0.15 * bool(r.contact_points)
        + 0.2 * bool(r.leadership)
        + 0.1 * verified
        + 0.1 * quality,
        4,
    )
