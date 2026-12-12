"""Transport and extraction regressions with synthetic HTML and no network."""

import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest

from app.modules.job_scam import posting_page
from app.modules.job_scam.sources import SourceFailure

URL = "https://jobs.example.org/posts/1"
HTML = b"""<html><head><title>Hiring: project assistant</title></head><body>
<nav>Ignore unrelated recruiter promotion.</nav><main><article>
<h1>Hiring project assistant</h1>
<p>Job description: The assistant supports project tracking and documentation for a retail team.
Responsibilities include preparing weekly summaries and coordinating group meetings.</p>
<p>Applicants should submit a resume describing past work and availability for interviews.
<a href="/apply/1">Apply now</a></p>
</article></main><footer>Do not analyze unrelated footer text.</footer></body></html>"""


class ResponseStream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield HTML
        yield HTML


def test_reads_only_post_and_keeps_application_target() -> None:
    post = posting_page.extract_posting(HTML, httpx.URL(URL))
    assert "project tracking and documentation" in post.text
    assert "Ứng tuyển tại https://jobs.example.org/apply/1" in post.text
    assert "unrelated" not in post.text
    assert not post.truncated


def test_login_shell_is_not_a_posting() -> None:
    with pytest.raises(SourceFailure, match="SOURCE_NO_JOB_TEXT"):
        posting_page.extract_posting(
            b"<title>Hiring</title><main>Log in to view this page.</main>", httpx.URL(URL)
        )


def test_jobposting_metadata_is_read_when_visible_text_is_empty() -> None:
    html = b"""<html><head><script type="application/ld+json">{
        "@type":"JobPosting", "title":"Project assistant",
        "hiringOrganization":{"name":"Example company"},
        "jobLocation":{"address":{"addressLocality":"Hoc Mon","addressRegion":"Ho Chi Minh"}},
        "baseSalary":{"currency":"VND","value":{"value":9500000,"unitText":"MONTH"}},
        "description":"<p>Assist with weekly tracking, meeting notes and documentation.</p>"
    }</script></head><body><main></main></body></html>"""
    post = posting_page.extract_posting(html, httpx.URL(URL))
    assert post.structured
    assert "Vị trí: Project assistant" in post.text
    assert "Địa điểm: Hoc Mon, Ho Chi Minh" in post.text
    assert "Lương: 9500000 VND/tháng" in post.text
    assert "weekly tracking" in post.text


def test_job_url_with_query_is_not_sent_to_gemini() -> None:
    with pytest.raises(SourceFailure, match="SOURCE_URL_REJECTED"):
        asyncio.run(posting_page.public_fallback_url(URL + "?token=secret"))


@pytest.mark.parametrize(
    ("upstream_status", "failure"),
    [(200, "SOURCE_TOO_LARGE"), (302, "SOURCE_URL_REJECTED"), (403, "SOURCE_ACCESS_DENIED")],
)
def test_pinned_fetch_reports_transport_failures(
    monkeypatch: pytest.MonkeyPatch, upstream_status: int, failure: str
) -> None:
    real_client = httpx.AsyncClient
    requests: list[httpx.Request] = []

    async def resolve(host: str) -> str:
        assert host == "jobs.example.org"
        return "93.184.216.34"

    async def response(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.host == "93.184.216.34"
        assert request.headers["host"] == request.extensions["sni_hostname"] == "jobs.example.org"
        assert not {"cookie", "authorization"} & set(request.headers)
        if upstream_status == 302:
            return httpx.Response(302, headers={"Location": "https://127.0.0.1/"})
        if upstream_status == 403:
            return httpx.Response(403)
        return httpx.Response(200, headers={"Content-Type": "text/html"}, stream=ResponseStream())

    def client(**kwargs: object) -> httpx.AsyncClient:
        assert kwargs["trust_env"] is False
        return real_client(transport=httpx.MockTransport(response))

    monkeypatch.setattr(posting_page, "_public_ipv4", resolve)
    monkeypatch.setattr(posting_page.httpx, "AsyncClient", client)
    monkeypatch.setattr(posting_page, "MAX_HTML", len(HTML))
    with pytest.raises(SourceFailure, match=failure):
        asyncio.run(posting_page.read_posting(URL, 8))
    assert len(requests) == 1


def test_dns_with_non_public_answer_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    async def lookup(
        *_: object, **__: object
    ) -> list[tuple[None, None, None, None, tuple[str, int]]]:
        return [
            (None, None, None, None, (address, 443)) for address in ("93.184.216.34", "10.0.0.1")
        ]

    async def check() -> None:
        monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", lookup)
        with pytest.raises(SourceFailure, match="SOURCE_URL_REJECTED"):
            await posting_page._public_ipv4("jobs.example.org")

    asyncio.run(check())
