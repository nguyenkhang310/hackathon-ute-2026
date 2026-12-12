"""Synthetic official-source server responses, never evidence about a real employer."""

import asyncio
import json
import time
from datetime import date
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.modules.job_scam.ai import GeminiJobProvider
from app.modules.job_scam.domain import JobFacts, JobSubmission, VerificationCheck
from app.modules.job_scam.service import JobScamModule, make_context
from app.modules.job_scam.sources import OfficialSourceClient, SourceFailure, public_host
from app.modules.job_scam.verification import CompanyReference, ReferenceCatalog, verify
from app.schemas.analysis import Signal

TODAY = date(2026, 12, 12)
ROOT = "https://careers.employer.example.org/"


def catalog(checked_at: str = "2026-12-12") -> ReferenceCatalog:
    return ReferenceCatalog(
        version="synthetic",
        profiles=[
            CompanyReference(
                name="Doanh nghiệp mẫu",
                aliases=["Doanh nghiệp mẫu"],
                official_domains=["employer.example.org"],
                email_domains=["employer.example.org"],
                careers_urls=[ROOT],
                source_url="https://employer.example.org/careers",
                checked_at=checked_at,
                note_vi="Synthetic reference only.",
                scope_vi="Synthetic test only.",
            )
        ],
    )


def posting(**changes: object) -> str:
    value = {
        "@type": "JobPosting",
        "title": "Kế toán",
        "url": ROOT + "jobs/accountant",
        "hiringOrganization": {"name": "Doanh nghiệp mẫu"},
        "validThrough": "2026-12-31",
        "baseSalary": {
            "currency": "VND",
            "value": {
                "unitText": "MONTH",
                "minValue": 10_000_000,
                "maxValue": 20_000_000,
            },
        },
        **changes,
    }
    return '<script type="application/ld+json">' + json.dumps(value) + "</script>"


def client_for(html: str, requests: list[httpx.Request] | None = None) -> OfficialSourceClient:
    def respond(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    return OfficialSourceClient(
        frozenset({"careers.employer.example.org"}),
        time.monotonic() + 20,
        transport=httpx.MockTransport(respond),
    )


def run_check(
    facts: JobFacts,
    html: str,
) -> tuple[VerificationCheck, VerificationCheck, list[Signal]]:
    return asyncio.run(verify(facts, catalog(), client_for(html), today=TODAY))


def test_corroboration_has_source_date_and_mock_provenance() -> None:
    company, job, signals = run_check(
        JobFacts(company_name="Doanh nghiệp mẫu", job_title="Kế toán"), posting()
    )
    assert company.status == job.status == "CORROBORATED"
    assert not signals
    assert job.sources[0].url == ROOT  # The actual page read, not an unfetched inferred URL.
    assert job.posting_url == ROOT + "jobs/accountant"
    assert job.sources[0].checked_at == "2026-12-12"
    assert job.sources[0].mode == "MOCK"
    assert company.sources[0].mode == "CURATED"


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "Kỹ sư"},
        {"hiringOrganization": {"name": "Một doanh nghiệp khác"}},
        {"hiringOrganization": None},
        {"validThrough": "2025-01-01"},
        {"validThrough": "invalid"},
        {"url": "https://evil.example.org/job"},
    ],
)
def test_unrelated_expired_or_unattributed_job_is_unknown(changes: dict[str, object]) -> None:
    _, job, signals = run_check(
        JobFacts(company_name="Doanh nghiệp mẫu", job_title="Kế toán"), posting(**changes)
    )
    assert job.status == "UNKNOWN"
    assert not signals  # Absence of a matching source is not proof of scam.


def test_salary_mismatch_is_nonhard_and_same_currency_period_only() -> None:
    facts = JobFacts(
        company_name="Doanh nghiệp mẫu",
        job_title="Kế toán",
        salary_min_vnd=40_000_000,
        salary_max_vnd=50_000_000,
    )
    _, job, signals = run_check(facts, posting())
    assert job.status == "MISMATCH"
    assert [s.code for s in signals] == ["JOB_OFFICIAL_SALARY_MISMATCH"]
    assert all(s.source == "reputation" and not s.hard for s in signals)
    _, job, signals = run_check(
        facts,
        posting(
            baseSalary={
                "currency": "USD",
                "value": {"unitText": "YEAR", "value": 100_000},
            }
        ),
    )
    assert job.status == "CORROBORATED"
    assert not signals


def test_claimed_lookalike_application_url_is_not_fetched() -> None:
    requests: list[httpx.Request] = []
    facts = JobFacts(
        company_name="Doanh nghiệp mẫu",
        job_title="Kế toán",
        email_domains=["employer.example.org.evil.test"],
        application_urls=["https://127.0.0.1/private?token=private-marker"],
    )
    company, job, signals = asyncio.run(
        verify(facts, catalog(), client_for(posting(), requests), today=TODAY)
    )
    assert company.status == job.status == "MISMATCH"
    assert {s.code for s in signals} == {
        "JOB_CONTACT_DOMAIN_MISMATCH",
        "JOB_APPLICATION_DOMAIN_MISMATCH",
    }
    assert {r.url.host for r in requests} == {"careers.employer.example.org"}
    assert "private-marker" not in company.model_dump_json() + job.model_dump_json()


@pytest.mark.parametrize("checked_at", ["2026-11-01", "2026-12-13"])
def test_stale_and_future_reference_does_not_claim_company_verified(checked_at: str) -> None:
    requests: list[httpx.Request] = []
    company, job, signals = asyncio.run(
        verify(
            JobFacts(company_name="Doanh nghiệp mẫu"),
            catalog(checked_at),
            client_for(posting(), requests),
            today=TODAY,
        )
    )
    assert company.status == job.status == "UNKNOWN"
    assert requests == [] and signals == []


def test_unknown_company_does_not_make_network_request() -> None:
    requests: list[httpx.Request] = []
    company, job, signals = asyncio.run(
        verify(
            JobFacts(company_name="Unknown"),
            catalog(),
            client_for(posting(), requests),
            today=TODAY,
        )
    )
    assert company.status == job.status == "UNKNOWN"
    assert not requests and not signals


def test_catalog_alias_requires_exact_or_unique_bounded_match() -> None:
    references = catalog()
    assert references.find("Doanh nghiệp mẫu") is not None
    assert references.find("Doanh nghiệp mẫu giả") is None
    assert references.find(None, "Đây là Doanh nghiệp mẫu.") is not None
    assert references.find(None, "xDoanh nghiệp mẫux") is None


@pytest.mark.parametrize(
    "url",
    [
        "http://careers.employer.example.org/",
        "https://127.0.0.1/",
        "https://[::1]/",
        "https://localhost/",
        "https://a.local/",
        "https://user:pass@example.org/",
        "https://example.org:8443/",
        "https://example.org\\evil/",
        "file:///secret",
        "https://bad_host.example.org/",
    ],
)
def test_unsafe_source_url_is_rejected(url: str) -> None:
    with pytest.raises(SourceFailure, match="SOURCE_URL_REJECTED"):
        public_host(url)


def test_redirects_are_not_followed_and_request_budget_counts_failures() -> None:
    requested: list[str] = []

    def redirect(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret"})

    client = OfficialSourceClient(
        frozenset({"careers.employer.example.org"}),
        time.monotonic() + 20,
        max_requests=1,
        transport=httpx.MockTransport(redirect),
    )
    with pytest.raises(SourceFailure, match="SOURCE_UNAVAILABLE"):
        asyncio.run(client.fetch(ROOT))
    with pytest.raises(SourceFailure, match="SOURCE_BUDGET_EXCEEDED"):
        asyncio.run(client.fetch(ROOT))
    assert requested == [ROOT]


def test_private_dns_result_is_rejected_before_http() -> None:
    async def check() -> None:
        client = OfficialSourceClient(
            frozenset({"careers.employer.example.org"}), time.monotonic() + 20
        )
        with patch.object(
            asyncio.get_running_loop(),
            "getaddrinfo",
            AsyncMock(
                return_value=[(2, 1, 6, "", ("127.0.0.1", 443))],
            ),
        ):
            with pytest.raises(SourceFailure, match="SOURCE_URL_REJECTED"):
                await client.fetch(ROOT)

    asyncio.run(check())


def test_large_or_nontext_source_is_bounded() -> None:
    for content_type, content, code in [
        ("text/html", b"x" * 512_001, "SOURCE_TOO_LARGE"),
        ("image/png", b"not html", "SOURCE_FORMAT_UNSUPPORTED"),
    ]:
        client = OfficialSourceClient(
            frozenset({"careers.employer.example.org"}),
            time.monotonic() + 20,
            transport=httpx.MockTransport(
                lambda request, payload=content, mime=content_type: httpx.Response(
                    200,
                    content=payload,
                    headers={"content-type": mime},
                )
            ),
        )
        with pytest.raises(SourceFailure, match=code):
            asyncio.run(client.fetch(ROOT))


def test_search_only_returns_registered_host_and_never_infers_from_snippets() -> None:
    def search(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.search.brave.com"
        assert "site:careers.employer.example.org" in request.url.params["q"]
        assert request.headers["X-Subscription-Token"] == "synthetic-search-key"
        return httpx.Response(
            200,
            json={
                "web": {
                    "results": [
                        {"url": ROOT + "jobs/accountant"},
                        {"url": "https://evil.test/fake"},
                    ]
                }
            },
        )

    client = OfficialSourceClient(
        frozenset({"careers.employer.example.org"}),
        time.monotonic() + 20,
        search_key="synthetic-search-key",
        transport=httpx.MockTransport(search),
    )
    assert "synthetic-search-key" not in repr(client)
    assert asyncio.run(
        client.search("Doanh nghiệp mẫu", "Kế toán", "careers.employer.example.org")
    ) == [
        ROOT + "jobs/accountant",
    ]


def test_source_mock_forces_mock_report_and_role_match_alone_cannot_be_safe() -> None:
    def factory(hosts: frozenset[str], deadline: float) -> OfficialSourceClient:
        return client_for(posting(validThrough="9999-12-31"))

    provider = GeminiJobProvider(
        "synthetic-key",
        "model",
        request=AsyncMock(
            return_value={"analysis_complete": True, "signals": []},
        ),
    )

    report = asyncio.run(
        JobScamModule(catalog=catalog(date.today().isoformat()), source_factory=factory).assess(
            JobSubmission(text="Công ty: Doanh nghiệp mẫu\nVị trí: Kế toán"),
            context=make_context(provider, external_ai_allowed=True),
        )
    )
    assert report.module_result.analysis_mode == "MOCK"
    assert not report.module_result.coverage_complete
    assert report.risk_level == "UNKNOWN"


def test_complete_simulated_checks_stay_mock_and_cannot_prove_safe() -> None:
    provider = GeminiJobProvider(
        "synthetic-key",
        "model",
        request=AsyncMock(
            return_value={"analysis_complete": True, "signals": []},
        ),
    )
    module = JobScamModule(
        catalog=catalog(date.today().isoformat()),
        source_factory=lambda hosts, deadline: client_for(posting(validThrough="9999-12-31")),
    )
    report = asyncio.run(
        module.assess(
            JobSubmission(
                text=(
                    "Công ty: Doanh nghiệp mẫu\nVị trí: Kế toán\nỨng tuyển: "
                    + ROOT
                    + "jobs/accountant"
                )
            ),
            context=make_context(provider, external_ai_allowed=True),
        )
    )
    assert report.module_result.status == "SUCCEEDED"
    assert report.module_result.coverage_complete
    assert report.module_result.analysis_mode == "MOCK"
    assert report.risk_level == "UNKNOWN"
    assert any("giả lập" in line for line in report.module_result.limitations_vi)


def test_other_registered_company_host_cannot_validate_this_company_posting() -> None:
    client = client_for(posting(url="https://other.employer.example.org/job"))
    client.allowed_hosts = frozenset({"careers.employer.example.org", "other.employer.example.org"})
    _, job, signals = asyncio.run(
        verify(
            JobFacts(company_name="Doanh nghiệp mẫu", job_title="Kế toán"),
            catalog(),
            client,
            today=TODAY,
        )
    )
    assert job.status == "UNKNOWN"
    assert not signals


def test_http_claim_does_not_get_mislabeled_as_different_domain() -> None:
    company, _, signals = asyncio.run(
        verify(
            JobFacts(
                company_name="Doanh nghiệp mẫu",
                company_website="http://employer.example.org/",
            ),
            catalog(),
            None,
            today=TODAY,
        )
    )
    assert company.status == "CORROBORATED" and not signals


def test_malformed_source_salary_and_deep_json_do_not_create_false_mismatch() -> None:
    facts = JobFacts(
        company_name="Doanh nghiệp mẫu",
        job_title="Kế toán",
        salary_min_vnd=15_000_000,
        salary_max_vnd=15_000_000,
    )
    _, job, signals = run_check(
        facts,
        posting(
            baseSalary={
                "currency": "VND",
                "value": {"unitText": "MONTH", "minValue": 20_000_000, "maxValue": 10_000_000},
            }
        ),
    )
    assert job.status == "CORROBORATED" and not signals
    _, job, signals = run_check(
        facts, '<script type="application/ld+json">' + "[" * 1500 + "0" + "]" * 1500 + "</script>"
    )
    assert job.status == "UNKNOWN" and not signals


# ---- TK-J01 regressions (lỗi thật tìm bằng probe, 2026-12-12) ----


def facts(**extra: object) -> JobFacts:
    return JobFacts.model_validate(
        {"company_name": "Doanh nghiệp mẫu", "job_title": "Kế toán", **extra}
    )


def test_malformed_posting_url_does_not_hide_valid_posting_on_same_page() -> None:
    page = posting(url="ftp://careers.employer.example.org/x") + posting()
    _, job, signals = run_check(facts(), page)
    assert job.status == "CORROBORATED"
    assert job.posting_url == ROOT + "jobs/accountant"
    assert signals == []


def test_json_ld_type_list_is_read_as_job_posting() -> None:
    _, job, _ = run_check(facts(), posting(**{"@type": ["JobPosting", "Thing"]}))
    assert job.status == "CORROBORATED"


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.employer.example.org/apply",
        "https://www.employer.example.org/tuyen-dung",
        "https://careers.employer.example.org/jobs/1",
        "http://employer.example.org/apply",
    ],
)
def test_official_subdomain_application_link_is_not_a_mismatch(url: str) -> None:
    company, job, signals = run_check(facts(application_urls=[url]), posting())
    assert company.status == "CORROBORATED"
    assert job.status == "CORROBORATED"
    assert signals == []


@pytest.mark.parametrize("domain", ["employer.example.org", "hr.employer.example.org"])
def test_official_email_domain_or_subdomain_is_not_a_mismatch(domain: str) -> None:
    company, _, signals = run_check(facts(email_domains=[domain]), posting())
    assert company.status == "CORROBORATED"
    assert signals == []


@pytest.mark.parametrize(
    "url",
    [
        "https://employer.example.org.evil.example/apply",
        "https://xemployer.example.org/apply",
        "https://employer-example.org/apply",
        "https://employer.example.com/apply",
        "javascript:alert(1)",
    ],
)
def test_lookalike_application_link_is_still_a_mismatch(url: str) -> None:
    company, job, signals = run_check(facts(application_urls=[url]), posting())
    assert company.status == "MISMATCH"
    assert job.status == "MISMATCH"
    assert [s.code for s in signals] == ["JOB_APPLICATION_DOMAIN_MISMATCH"]
    assert all(not s.hard for s in signals)


@pytest.mark.parametrize(
    "domain", ["employer-example.org", "xemployer.example.org", "employer.example.org.evil.example"]
)
def test_lookalike_email_domain_is_still_a_mismatch(domain: str) -> None:
    company, _, signals = run_check(facts(email_domains=[domain]), posting())
    assert company.status == "MISMATCH"
    assert [s.code for s in signals] == ["JOB_CONTACT_DOMAIN_MISMATCH"]


def test_bundled_reference_catalog_loads_with_checked_official_sources() -> None:
    profiles = {p.name: p for p in ReferenceCatalog.load().profiles}
    assert {"Tập đoàn FPT", "Vietcombank", "BIDV", "Thế Giới Di Động"} <= set(profiles)
    for profile in profiles.values():
        host = public_host(profile.source_url)
        assert any(host == d or host.endswith("." + d) for d in profile.official_domains)
        date.fromisoformat(profile.checked_at)


def _reference(source_url: str) -> CompanyReference:
    return CompanyReference(
        name="Doanh nghiệp mẫu",
        aliases=["Doanh nghiệp mẫu"],
        official_domains=["employer.example.org"],
        careers_urls=[ROOT],
        source_url=source_url,
        checked_at="2026-12-12",
        note_vi="Synthetic.",
        scope_vi="Synthetic.",
    )


def test_reference_source_may_live_on_owned_subdomain() -> None:
    assert _reference("https://tuyendung.employer.example.org/canh-bao.html").source_url


@pytest.mark.parametrize(
    "source_url",
    [
        "https://employer.example.org.evil.example/canh-bao.html",
        "https://xemployer.example.org/canh-bao.html",
        "https://employer-example.org/canh-bao.html",
    ],
)
def test_reference_source_on_lookalike_domain_is_rejected(source_url: str) -> None:
    with pytest.raises(ValueError):
        _reference(source_url)


@pytest.mark.parametrize(
    ("company", "email", "expected_codes"),
    [
        ("BIDV", "tuyendung.tcns@bidv.com.vn", []),
        ("BIDV", "bidv.tuyendung@gmail.com", ["JOB_CONTACT_DOMAIN_MISMATCH"]),
        ("Thế Giới Di Động", "tuyendung@thegioididong.com", []),
        ("Thế Giới Di Động", "hr@thegioididong-tuyendung.com", ["JOB_CONTACT_DOMAIN_MISMATCH"]),
    ],
)
def test_bundled_profiles_compare_contact_email_domain(
    company: str, email: str, expected_codes: list[str]
) -> None:
    domain = email.rsplit("@", 1)[1]
    company_check, _, signals = asyncio.run(
        verify(
            JobFacts(company_name=company, job_title="Giao dịch viên", email_domains=[domain]),
            ReferenceCatalog.load(),
            None,
            today=TODAY,
        )
    )
    assert [s.code for s in signals] == expected_codes
    assert company_check.status == ("MISMATCH" if expected_codes else "CORROBORATED")
    assert all(not s.hard for s in signals)


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("https://tuyendung.bidv.com.vn/viec-lam/1", "BIDV"),
        ("Xem tại http://vieclam.thegioididong.com/x", "Thế Giới Di Động"),
        ("https://bidv-tuyendung.invalid/dk", "BIDV"),  # alias "bidv" still names the company
    ],
)
def test_catalog_finds_company_from_official_link_or_alias(text: str, name: str) -> None:
    profile = ReferenceCatalog.load().find(None, text)
    assert profile is not None and profile.name == name


def test_catalog_does_not_guess_company_from_unrelated_link() -> None:
    assert ReferenceCatalog.load().find(None, "https://viec-nhe-luong-cao.invalid/ctv") is None
