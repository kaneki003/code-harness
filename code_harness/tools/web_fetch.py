import socket
import warnings
from ipaddress import ip_address

import httpx

MAX_REDIRECTS = 5
MAX_PAGE_BYTES = 20_000_000


def _public_address(url: httpx.URL) -> str:
    if url.scheme not in ("http", "https") or not url.host or url.userinfo:
        raise ValueError("Expected a public HTTP(S) URL without credentials")

    records = socket.getaddrinfo(url.raw_host, url.port, type=socket.SOCK_STREAM)
    addresses = [ip_address(record[4][0]) for record in records]
    if not addresses or any(
        not ip.is_global or ip.is_multicast or ip.is_reserved for ip in addresses
    ):
        raise ValueError("Only public web addresses are allowed")
    return str(addresses[0])


def _fetch_page(url: httpx.URL) -> str | None:
    for _ in range(MAX_REDIRECTS + 1):
        # Connect to the checked IP without a second DNS lookup. Keep the original
        # host for HTTP routing, certificate verification and relative redirects.
        target = url.copy_with(host=_public_address(url))
        with httpx.Client(timeout=15, trust_env=False) as client, client.stream(
            "GET", target,
            headers={"Host": url.netloc},
            extensions={"sni_hostname": url.raw_host.decode("ascii")},
        ) as response:
            if response.has_redirect_location:
                url = url.join(response.headers["location"])
                continue
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in ("", "text/html", "application/xhtml+xml", "text/plain"):
                raise ValueError(f"Unsupported content type: {content_type}")

            body = bytearray()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > MAX_PAGE_BYTES:
                    raise ValueError("Web page exceeds the 20 MB download limit")
                body.extend(chunk)
            if content_type == "text/plain":
                return body.decode(response.encoding or "utf-8", errors="replace")

            # Trafilatura probes for optional SOCKS support in its own downloader.
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", "SOCKS support in urllib3", module="urllib3.contrib.socks")
                from trafilatura import extract
            return extract(bytes(body), url=str(url), include_comments=False)
    raise ValueError("Too many redirects")


def run_web_fetch(url: str) -> str:
    if not isinstance(url, str) or not url.strip():
        return "Error: url must be a non-empty string"
    try:
        content = _fetch_page(httpx.URL(url.strip()))
        if not content or not content.strip():
            return "Error: No readable content found on this page"
        return content
    except Exception as e:
        return f"Error: {e}"
