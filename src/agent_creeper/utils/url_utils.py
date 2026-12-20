import ipaddress
import re
import socket
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def normalize(url: str) -> str:
    p = urlsplit(url)
    h = (p.hostname or "").lower().rstrip(".").encode("idna").decode()
    if (
        "\\" in url
        or p.scheme not in ("http", "https")
        or p.username is not None
        or p.port not in (None, 443 if p.scheme == "https" else 80)
        or not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z][a-z0-9-]*", h)
        or h.endswith((".internal", ".local", ".localhost", ".home", ".lan"))
    ):
        raise ValueError("Invalid public URL")
    query = urlencode(
        [
            (k, v)
            for k, v in parse_qsl(p.query)
            if not k.lower().startswith(
                (
                    "utm_",
                    "fbclid",
                    "gclid",
                    "token",
                    "key",
                    "signature",
                    "auth",
                    "password",
                )
            )
        ]
    )
    return urlunsplit((p.scheme, h, p.path or "/", query, ""))


def domain(value: str) -> str:
    url = value.strip()
    return urlsplit(
        normalize(url if "://" in url else "https://" + url)
    ).hostname.removeprefix("www.")


def official(url: str, host: str) -> bool:
    return ("." + urlsplit(url).hostname).endswith("." + host)


def address(host: str) -> str:
    ips = [
        ipaddress.ip_address(row[4][0])
        for row in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    ]
    if not ips or any(not i.is_global or i.is_multicast or i.is_reserved for i in ips):
        raise ValueError("Unsafe DNS")
    return str(min(ips, key=lambda i: i.version))
