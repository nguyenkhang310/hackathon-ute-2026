"""Read one public HTTPS job page. Keep the downloader separate from HTML extraction."""

import asyncio
import ipaddress
import json
import re
import socket
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin

import httpx
from trafilatura import bare_extraction, load_html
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
GEMINI_FALLBACK_ERRORS = frozenset(
    {
        "SOURCE_ACCESS_DENIED",
        "SOURCE_NO_JOB_TEXT",
        "SOURCE_UNAVAILABLE",
        "SOURCE_FORMAT_UNSUPPORTED",
    }
)


@dataclass(frozen=True)
class PostingPage:
    text: str = field(repr=False)
    host: str
    truncated: bool
    structured: bool = False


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


async def public_fallback_url(value: str) -> str:
    """Use a direct public article link, never send a query string to Gemini."""
    url, host = _validated_url(value)
    if url.query or not url.path.strip("/") or _JOB_LIST.fullmatch(url.path):
        raise SourceFailure("SOURCE_URL_REJECTED")
    try:
        async with asyncio.timeout(2):
            await _public_ipv4(host)
    except (OSError, TimeoutError) as exc:
        raise SourceFailure("SOURCE_URL_REJECTED") from exc
    return str(url)


def is_job_text(text: str) -> bool:
    return len(text.strip()) >= 60 and bool(_JOB_TEXT.search(normalize(text)))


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
    if html.startswith(b"\x1f\x8b"):
        raise SourceFailure("SOURCE_FORMAT_UNSUPPORTED")
    document = bare_extraction(
        html,
        fast=True,
        with_metadata=True,
        include_comments=False,
        include_links=True,
        favor_precision=True,
    )
    if not isinstance(document, Document) or not document.text or not is_job_text(document.text):
        return _structured_posting(html, url)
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


def _structured_posting(html: bytes, url: httpx.URL) -> PostingPage:
    """Read one first-party JobPosting when the page shell has no usable main text."""
    tree = load_html(html)
    posts: list[dict[str, Any]] = []
    if tree is not None:
        for block in tree.xpath('//script[@type="application/ld+json"]/text()')[:20]:
            try:
                node = json.loads(block)
            except (ValueError, RecursionError):
                continue
            records = node.get("@graph", [node]) if isinstance(node, dict) else node
            if isinstance(records, list):
                posts.extend(
                    record
                    for record in records
                    if isinstance(record, dict)
                    and record.get("@type") in ("JobPosting", ["JobPosting"])
                )
    if len(posts) != 1:
        raise SourceFailure("SOURCE_NO_JOB_TEXT")
    posting = posts[0]
    description = posting.get("description")
    title = posting.get("title")
    if not isinstance(description, str) or not isinstance(title, str) or not title.strip():
        raise SourceFailure("SOURCE_NO_JOB_TEXT")
    body = load_html(f"<html><body>{description}</body></html>")
    if body is not None:
        for element in body.xpath("//script | //style | //template"):
            element.drop_tree()
    text = body.text_content().strip() if body is not None else ""
    if len(text) < 60:
        raise SourceFailure("SOURCE_NO_JOB_TEXT")
    organization = posting.get("hiringOrganization")
    name = organization.get("name") if isinstance(organization, dict) else None
    parts = [f"Vị trí: {' '.join(title.split())[:160]}", f"Mô tả công việc: {text}"]
    if isinstance(name, str) and name.strip():
        parts.insert(1, f"Công ty: {' '.join(name.split())[:160]}")
    location = posting.get("jobLocation")
    if isinstance(location, list) and len(location) == 1:
        location = location[0]
    address = location.get("address") if isinstance(location, dict) else None
    if isinstance(address, dict):
        address = ", ".join(
            " ".join(value.split())[:160]
            for key in ("streetAddress", "addressLocality", "addressRegion")
            if isinstance(value := address.get(key), str) and value.strip()
        )
    if isinstance(address, str) and address.strip():
        parts.insert(-1, f"Địa điểm: {' '.join(address.split())[:320]}")
    elif posting.get("jobLocationType") == "TELECOMMUTE":
        parts.insert(-1, "Địa điểm: Làm việc từ xa")
    salary = posting.get("baseSalary")
    value = (
        salary.get("value")
        if isinstance(salary, dict) and salary.get("currency") == "VND"
        else None
    )
    if isinstance(value, dict):
        period = {"HOUR": "giờ", "DAY": "ngày", "WEEK": "tuần", "MONTH": "tháng"}
        unit = value.get("unitText")
        low = value.get("minValue", value.get("value"))
        high = value.get("maxValue", low)
        if (
            isinstance(unit, str)
            and unit in period
            and isinstance(low, (int, float))
            and isinstance(high, (int, float))
            and not isinstance(low, bool)
            and not isinstance(high, bool)
            and 0 < low <= high < 1_000_000_000
        ):
            amount = f"{low:.0f}" if low == high else f"{low:.0f} - {high:.0f}"
            parts.insert(-1, f"Lương: {amount} VND/{period[unit]}")
    content = "\n".join(parts)
    return PostingPage(
        content[:MAX_TEXT], url.raw_host.decode("ascii"), len(content) > MAX_TEXT, True
    )


async def read_posting(url: str, remaining_seconds: float) -> PostingPage:
    try:
        async with asyncio.timeout(min(8, remaining_seconds)):
            html, final_url = await _download(url)
            return await asyncio.to_thread(extract_posting, html, final_url)
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, TimeoutError) as exc:
        raise SourceFailure("SOURCE_UNAVAILABLE") from exc
