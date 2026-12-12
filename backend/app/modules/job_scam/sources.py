"""Bounded read-only access to server-configured official sources.

User-submitted links are NEVER fetched. Redirects and local/IP URLs are rejected.
The optional search API only discovers pages on an already registered careers host.
"""

import asyncio
import ipaddress
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx


class SourceFailure(Exception):
    pass


def public_host(url: str) -> str:
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower()
        if (
            parts.scheme != "https"
            or not host
            or "." not in host
            or host.endswith((".local", ".localhost"))
            or parts.username is not None
            or parts.password is not None
            or parts.port not in {None, 443}
            or len(url) > 2048
            or "\\" in url
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}", host)
        ):
            raise ValueError
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return host
        raise ValueError
    except (ValueError, UnicodeError):
        raise SourceFailure("SOURCE_URL_REJECTED") from None


@dataclass
class OfficialSourceClient:
    allowed_hosts: frozenset[str]
    deadline: float
    search_key: str | None = field(default=None, repr=False)
    max_requests: int = 6
    requests_used: int = 0
    transport: httpx.AsyncBaseTransport | None = None  # Tests only; explicit injection.
    mode: str = "LIVE"

    def __post_init__(self) -> None:
        if not 0 <= self.max_requests <= 6:
            raise ValueError("Source request budget must be between zero and six")
        if self.transport is not None:
            self.mode = "MOCK"

    async def _read(self, url: str, *, search: bool = False) -> bytes:
        host = public_host(url)
        if search:
            if host != "api.search.brave.com" or not self.search_key:
                raise SourceFailure("SEARCH_UNAVAILABLE")
        elif host not in self.allowed_hosts:
            raise SourceFailure("SOURCE_URL_REJECTED")
        remaining = self.deadline - asyncio.get_running_loop().time()
        if remaining <= 0 or self.requests_used >= self.max_requests:
            raise SourceFailure("SOURCE_BUDGET_EXCEEDED")
        self.requests_used += 1
        try:
            async with asyncio.timeout(min(8.0, remaining)):
                if self.transport is None:
                    resolved = await asyncio.get_running_loop().getaddrinfo(host, 443)
                    if not resolved or any(
                        not ipaddress.ip_address(str(item[4][0])).is_global for item in resolved
                    ):
                        raise SourceFailure("SOURCE_URL_REJECTED")
                headers = {"Accept": "text/html,application/json", "Accept-Encoding": "identity"}
                if search:
                    headers["X-Subscription-Token"] = self.search_key or ""
                async with httpx.AsyncClient(
                    timeout=8,
                    follow_redirects=False,
                    trust_env=False,
                    transport=self.transport,
                ) as client:
                    async with client.stream("GET", url, headers=headers) as response:
                        if response.status_code != 200:
                            raise SourceFailure("SOURCE_UNAVAILABLE")
                        if (
                            response.headers.get("content-encoding", "identity").lower()
                            != "identity"
                        ):
                            raise SourceFailure("SOURCE_FORMAT_UNSUPPORTED")
                        content_type = response.headers.get("content-type", "").lower()
                        if not any(t in content_type for t in ("text/", "json", "xhtml")):
                            raise SourceFailure("SOURCE_FORMAT_UNSUPPORTED")
                        chunks = bytearray()
                        async for chunk in response.aiter_bytes(chunk_size=65_536):
                            chunks.extend(chunk)
                            if len(chunks) > 512_000:
                                raise SourceFailure("SOURCE_TOO_LARGE")
                        return bytes(chunks)
        except (httpx.HTTPError, TimeoutError, OSError):
            raise SourceFailure("SOURCE_UNAVAILABLE") from None

    async def fetch(self, url: str) -> str:
        return (await self._read(url)).decode("utf-8", errors="replace")

    async def search(self, company: str, title: str, careers_host: str) -> list[str]:
        import json

        from app.modules.job_scam.local import mask_text

        if careers_host not in self.allowed_hosts:
            raise SourceFailure("SOURCE_URL_REJECTED")
        # Only public company/title claims; never submit original text/contact identifiers.
        query = f"site:{careers_host} {mask_text(company)[:160]} {mask_text(title)[:160]}"
        url = str(
            httpx.URL(
                "https://api.search.brave.com/res/v1/web/search",
                params={
                    "q": query,
                    "count": 3,
                },
            )
        )
        try:
            data = json.loads(await self._read(url, search=True))
            candidates = data.get("web", {}).get("results", [])
            if not isinstance(candidates, list):
                raise ValueError
            urls: list[str] = []
            for item in candidates[:3]:
                candidate = item.get("url") if isinstance(item, dict) else None
                if isinstance(candidate, str):
                    try:
                        if public_host(candidate) == careers_host:
                            urls.append(candidate)
                    except SourceFailure:
                        continue
            return urls
        except (ValueError, AttributeError, TypeError, RecursionError):
            raise SourceFailure("SOURCE_INVALID_OUTPUT") from None
