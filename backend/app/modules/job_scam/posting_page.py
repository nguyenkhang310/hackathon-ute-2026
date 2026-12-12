"""Read one public HTTPS job page. Keep the downloader separate from HTML extraction."""

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpx
from trafilatura import bare_extraction
from trafilatura.settings import Document

from .rules import normalize
from .sources import SourceFailure, public_host

MAX_HTML = 2 * 1024 * 1024
MAX_TEXT = 10_000
_REDIRECTS = {301, 302, 303, 307, 308}
_SOCIAL = ("facebook.com", "fb.watch", "fb.com", "linkedin.com", "zalo.me", "t.me", "telegram.me")
_JOB_TEXT = re.compile(
    r"\b(?:tuyen dung|ung tuyen|ung vien|mo ta cong viec|cong tac vien|ctv|nhan viec|"
    r"phong van|nhiem vu|job description|apply now|responsibilities|hiring)\b"
)
_JOB_LIST = re.compile(r"/(?:search|tim-viec-lam|viec-lam|jobs|career|careers|tuyen-dung)/?$")
_APPLY_LABEL = re.compile(r"^(?:ung tuyen|dang ky ung tuyen|nop ho so|apply)\b")


@dataclass(frozen=True)
class PostingPage:
    text: str = field(repr=False)
    host: str
    truncated: bool


def _validated_url(value: str) -> tuple[httpx.URL, str]:
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise SourceFailure("SOURCE_URL_REJECTED")
    host = public_host(value)
    if any(host == name or host.endswith("." + name) for name in _SOCIAL):
        raise SourceFailure("SOURCE_RESTRICTED")
    url = httpx.URL(value).copy_with(fragment=None)
    if url.raw_host.decode("ascii") != host:
        raise SourceFailure("SOURCE_URL_REJECTED")
    return url, host


async def _public_ipv4(host: str) -> str:
    entries = await asyncio.get_running_loop().getaddrinfo(
        host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM
    )
    addresses = [ipaddress.IPv4Address(info[4][0]) for info in entries]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise SourceFailure("SOURCE_URL_REJECTED")
    return str(addresses[0])


async def _download(value: str) -> tuple[bytes, httpx.URL]:
    for _ in range(3):
        url, host = _validated_url(value)
        address = await _public_ipv4(host)
        # Connect to exactly the address checked above, with TLS verifying the original host.
        # A fresh client per hop also prevents cookie forwarding and connection reuse by IP.
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            async with client.stream(
                "GET",
                url.copy_with(host=address),
                headers={"Host": host, "Accept": "text/html", "Accept-Encoding": "identity"},
                extensions={"sni_hostname": host},
                follow_redirects=False,
            ) as response:
                if response.status_code in _REDIRECTS and (
                    location := response.headers.get("location")
                ):
                    value = urljoin(str(url), location)
                    continue
                if response.status_code in {401, 403}:
                    raise SourceFailure("SOURCE_ACCESS_DENIED")
                if response.status_code != 200:
                    raise SourceFailure("SOURCE_UNAVAILABLE")
                media_type = (
                    response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                )
                if media_type not in {"text/html", "application/xhtml+xml"}:
                    raise SourceFailure("SOURCE_FORMAT_UNSUPPORTED")
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise SourceFailure("SOURCE_FORMAT_UNSUPPORTED")
                body = bytearray()
                async for chunk in response.aiter_raw():
                    if len(body) + len(chunk) > MAX_HTML:
                        raise SourceFailure("SOURCE_TOO_LARGE")
                    body.extend(chunk)
                if _JOB_LIST.fullmatch(url.path) and not url.query:
                    raise SourceFailure("SOURCE_JOB_LIST")
                return bytes(body), url
    raise SourceFailure("SOURCE_REDIRECT_LIMIT")


def extract_posting(html: bytes, url: httpx.URL) -> PostingPage:
    # Parse HTML already bounded by the downloader. No browser, images or linked resources.
    document = bare_extraction(
        html,
        fast=True,
        with_metadata=True,
        include_comments=False,
        include_links=True,
        favor_precision=True,
    )
    if not isinstance(document, Document) or not document.text or len(document.text.strip()) < 60:
        raise SourceFailure("SOURCE_NO_JOB_TEXT")
    if not _JOB_TEXT.search(normalize(document.text)):
        raise SourceFailure("SOURCE_NO_JOB_TEXT")
    content = f"{(document.title or '')[:160]}\n{document.text}".strip()
    # Keep application targets present in the extracted article, never follow them.
    links: list[str] = []
    for node in document.body.iter("ref"):
        target = node.get("target", "")
        label = " ".join("".join(node.itertext()).split())
        if target and _APPLY_LABEL.match(normalize(label)):
            link = urljoin(str(url), target)
            if link.startswith(("https://", "http://")) and len(link) <= 2048 and link not in links:
                links.append(link)
                if len(links) == 3:
                    break
    if links:
        content += "\n" + "\n".join(f"Ứng tuyển tại {link}" for link in links)
    return PostingPage(content[:MAX_TEXT], url.raw_host.decode("ascii"), len(content) > MAX_TEXT)


async def read_posting(url: str, remaining_seconds: float) -> PostingPage:
    try:
        async with asyncio.timeout(min(8, remaining_seconds)):
            html, final_url = await _download(url)
            return await asyncio.to_thread(extract_posting, html, final_url)
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, TimeoutError) as exc:
        raise SourceFailure("SOURCE_UNAVAILABLE") from exc
