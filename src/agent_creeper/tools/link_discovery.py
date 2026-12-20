import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from ..utils.url_utils import normalize, official

GROUPS = [
    (10, "team leadership founders management founder executives"),
    (9, "contact support"),
    (8, "press media newsroom"),
    (7, "pricing"),
    (6, "product products solutions customers"),
    (5, "introduction docs documentation"),
    (3, "careers jobs"),
    (2, "blog"),
    (10, "about company"),
]


def links(html: str, url: str, host: str):
    found = {}
    for a in BeautifulSoup(html, "html.parser").select("a[href]"):
        try:
            dest = normalize(urljoin(url, a["href"]))
        except ValueError:
            continue
        if not official(dest, host):
            continue
        path = urlsplit(dest).path.lower()
        words = set(
            re.findall("[a-z]+", path + " " + a.get_text(" ", strip=True).lower())
        )
        if words.intersection(
            [
                "auth",
                "authentication",
                "login",
                "signup",
                "signin",
                "register",
                "logout",
            ]
        ) or re.search(r"\.(pdf|png|svg|zip|jpg|mp4)$", path):
            continue
        for score, group in GROUPS:
            if words.intersection(group.split()):
                found[dest] = max(found.get(dest, (0, "")), (score, group))
                break
    return found
