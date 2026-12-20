import re
from urllib.parse import unquote, urlsplit

import trafilatura
from bs4 import BeautifulSoup

from ..schemas import Evidence
from ..utils.url_utils import normalize, official


def tokens(text: str) -> int:
    return (len(text.encode()) + 2) // 3


def emails(text: str, host: str) -> list[str]:
    addresses = re.findall(
        r"(?i)\b(?:support|info|contact|press|hello|media|sales|security|privacy|legal|careers|jobs|partnerships|business|help|billing)@[\w.-]+\.[a-z]{2,}\b",
        text,
    )
    return sorted(
        {
            e.lower()
            for e in addresses
            if ("." + e.lower().split("@")[1]).endswith("." + host)
        }
    )


def preprocess(url: str, html: str, status: int, host: str) -> Evidence:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    meta = soup.select_one('meta[name="description"]')
    for node in soup.select("script,style,svg,noscript,template"):
        node.decompose()
    mail = []
    profiles = {}
    for a in soup.select("a[href]"):
        href = a["href"]
        if href.lower().startswith("mailto:"):
            mail.append(unquote(href[7:].split("?")[0]))
        try:
            link = normalize(href)
        except ValueError:
            continue
        if official(link, "linkedin.com") and re.fullmatch(
            "/in/[^/]+/?", urlsplit(link).path
        ):
            # A link may wrap an entire biography card; its parent can be the full roster.
            anchor = a.get_text(" ", strip=True)
            if (
                len(anchor.split()) >= 3
                and len(anchor) < 240
                and not re.search(r"(?i)\b(linkedin|profile|follow|view)\b", anchor)
            ):
                profiles[link.split("?")[0].rstrip("/")] = anchor
                continue
            container = a.parent
            while len(container.get_text(strip=True)) < 5 and container.parent:
                container = container.parent
            context = container.get_text(" ", strip=True)
            profiles[link.split("?")[0].rstrip("/")] = (
                context
                if len(context) < 400
                and len(container.select('a[href*="linkedin.com/in/"]')) == 1
                else ""
            )
    headquarters = [
        line
        for line in soup.get_text("\n", strip=True).splitlines()
        if re.search(r"(?i)\b(?:headquarters?|headquartered|HQ)\b", line)
    ]
    public = emails(soup.get_text(" ", strip=True) + " " + " ".join(mail), host)
    for node in soup.select(
        'nav,footer,[role=navigation],[id*="cookie" i],[class*="cookie-banner" i]'
    ):
        node.decompose()
    body = (
        trafilatura.extract(str(soup), output_format="markdown", include_comments=False)
        or ""
    )
    fallback = soup.get_text("\n", strip=True)
    if len(body) < min(160, len(fallback)):
        body = fallback
    text = "\n".join(
        [
            title,
            meta.get("content", "") if meta else "",
            *(
                img["alt"].strip()
                for img in soup.select("img[alt]")
                if re.search(
                    r"(?i)\b(?:founders?|leadership|executives?)\b", img["alt"]
                )
            ),
            *headquarters,
            body,
            *profiles.values(),
            *public,
        ]
    )
    return Evidence(
        url=url,
        title=title,
        text=text,
        emails=public,
        profiles=profiles,
        status=status,
        tokens=tokens(text),
    )


def context(docs: list[Evidence], cfg) -> str:
    seen = set()
    chunks = []
    remaining = cfg.max_context_tokens
    for doc in docs:
        header = "\nSOURCE " + doc.url + "\n"
        budget = min(remaining, cfg.max_tokens_per_page) - tokens(header)
        lines = []
        for line in sorted(
            doc.text.splitlines(),
            key=lambda s: (
                not re.search(
                    r"(?i)headquarter|\bHQ\b|founder|chief|CEO|customer|platform|product|team|developer|@|^#",
                    s,
                )
            ),
        ):
            line = " ".join(line.split())
            if not line or line in seen:
                continue
            if tokens(line + "\n") > budget:
                if budget < 40:
                    continue
                line = line.encode()[: 3 * (budget - 1)].decode(errors="ignore")
            lines.append(line)
            seen.add(line)
            budget -= tokens(line + "\n")
        if lines:
            chunk = header + "\n".join(lines)
            chunks.append(chunk)
            remaining -= tokens(chunk)
    return "".join(chunks)
