"""Company identity references and official job comparison; never infer scam from absence."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin

from pydantic import Field, model_validator

from app.modules.job_scam.domain import JobFacts, SourceEvidence, VerificationCheck
from app.modules.job_scam.local import URLS, mask_text
from app.modules.job_scam.rules import normalize
from app.modules.job_scam.sources import OfficialSourceClient, SourceFailure, public_host
from app.schemas.analysis import ContractModel, Signal


class CompanyReference(ContractModel):
    name: str = Field(min_length=1, max_length=160)
    aliases: list[str] = Field(min_length=1, max_length=20)
    official_domains: list[str] = Field(min_length=1, max_length=20)
    email_domains: list[str] = Field(default_factory=list, max_length=20)
    careers_urls: list[str] = Field(min_length=1, max_length=5)
    source_url: str
    checked_at: str
    note_vi: str = Field(max_length=240)
    scope_vi: str = Field(max_length=240)

    @model_validator(mode="after")
    def validate_reference(self) -> "CompanyReference":
        date.fromisoformat(self.checked_at)
        # The source page may live on a subdomain the company owns (tuyendung.<domain>).
        if not _within(public_host(self.source_url), set(self.official_domains)):
            raise ValueError("Reference must cite the registered official domain")
        for item in self.careers_urls:
            public_host(item)
        for item in self.official_domains + self.email_domains:
            if public_host("https://" + item) != item:
                raise ValueError("Invalid reference domain")
        return self


class ReferenceCatalog(ContractModel):
    version: str
    profiles: list[CompanyReference] = Field(max_length=100)

    @classmethod
    def load(cls, path: Path | None = None) -> "ReferenceCatalog":
        source = path or Path(__file__).with_name("references.json")
        if source.stat().st_size > 512_000:
            raise ValueError("Reference catalog too large")
        return cls.model_validate_json(source.read_text(encoding="utf-8"))

    def find(self, name: str | None, text: str = "") -> CompanyReference | None:
        candidates = []
        for profile in self.profiles:
            if name and normalize(name.strip()) in {normalize(n) for n in profile.aliases}:
                candidates.append(profile)
            elif name is None and (
                any(
                    re.search(r"(?<!\w)" + re.escape(normalize(n)) + r"(?!\w)", normalize(text))
                    for n in profile.aliases
                )
                or any(_within(host, set(profile.official_domains)) for host in _hosts(text))
            ):
                candidates.append(profile)
        return candidates[0] if len(candidates) == 1 else None


class OfficialPosting(ContractModel):
    title: str
    url: str
    company_name: str | None = None
    expires: str | None = None
    salary_min_vnd: int | None = None
    salary_max_vnd: int | None = None


class OfficialPage(HTMLParser):
    """Read visible links and JobPosting JSON-LD only, without script execution."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self.json_blocks: list[str] = []
        self._script = False
        self._json = False
        self._data: list[str] = []
        self._href: str | None = None
        self._label: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script":
            self._script = True
            self._json = attributes.get("type") == "application/ld+json"
            self._data = []
        if tag == "a" and not self._script:
            self._href = attributes.get("href")
            self._label = []

    def handle_data(self, data: str) -> None:
        if self._script and self._json:
            self._data.append(data)
        elif not self._script and self._href:
            self._label.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            if self._json:
                self.json_blocks.append("".join(self._data))
            self._script, self._json = False, False
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join(self._label).strip()))
            self._href = None

    def postings(self, page_url: str) -> list[OfficialPosting]:
        result: list[OfficialPosting] = []

        def walk(node: object, depth: int = 0) -> None:
            if depth > 5 or len(result) >= 30:
                return
            if isinstance(node, list):
                for item in node[:50]:
                    walk(item, depth + 1)
            elif isinstance(node, dict):
                kind = node.get("@type")
                is_posting = kind == "JobPosting" or (
                    isinstance(kind, list) and "JobPosting" in kind
                )
                if is_posting and isinstance(node.get("title"), str):
                    title, url = node["title"], node.get("url", page_url)
                    organization = node.get("hiringOrganization")
                    company = organization.get("name") if isinstance(organization, dict) else None
                    expires = node.get("validThrough")
                    salary = node.get("baseSalary", {})
                    value = salary.get("value", {}) if isinstance(salary, dict) else {}
                    low, high = None, None
                    if (
                        isinstance(salary, dict)
                        and salary.get("currency") == "VND"
                        and isinstance(value, dict)
                        and value.get("unitText") == "MONTH"
                    ):
                        low = value.get("minValue", value.get("value"))
                        high = value.get("maxValue", value.get("value"))
                        if type(low) is int and type(high) is int and low > high:
                            low, high = None, None
                    if isinstance(url, str):
                        result.append(
                            OfficialPosting(
                                title=title[:160],
                                url=urljoin(page_url, url),
                                company_name=company if isinstance(company, str) else None,
                                expires=expires if isinstance(expires, str) else None,
                                salary_min_vnd=low
                                if type(low) is int and 0 <= low <= 10**12
                                else None,
                                salary_max_vnd=high
                                if type(high) is int and 0 <= high <= 10**12
                                else None,
                            )
                        )
                walk(node.get("@graph"), depth + 1)

        for block in self.json_blocks[:20]:
            try:
                walk(json.loads(block))
            except (ValueError, TypeError, RecursionError):
                continue
        return result


def _hosts(text: str) -> list[str]:
    """Hosts of links in the text; a link on an official domain identifies the company."""
    hosts = []
    for match in URLS.finditer(text[:10_000]):
        value = match.group(0).rstrip(".,;:!?)]}")
        if value.lower().startswith("http://"):
            value = "https://" + value[len("http://") :]
        try:
            hosts.append(public_host(value if "://" in value else "https://" + value))
        except SourceFailure:
            continue
    return hosts


def _within(host: str, domains: set[str]) -> bool:
    """Exact registered domain or one of its subdomains; only the domain owner controls those.

    "jobs.employer.vn" matches "employer.vn"; "employer.vn.evil.com" and "xemployer.vn" do not.
    """
    host = host.removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in domains)


def _signal(code: str, message: str, evidence: str) -> Signal:
    return Signal(
        module="job_scam",
        code=code,
        severity="medium",
        hard=False,
        message_vi=message,
        evidence=mask_text(evidence)[:320],
        source="reputation",
        confidence="medium",
    )


VN_TZ = timezone(timedelta(hours=7))  # Asia/Ho_Chi_Minh, no DST.


async def verify(
    facts: JobFacts,
    catalog: ReferenceCatalog,
    client: OfficialSourceClient | None,
    *,
    today: date | None = None,
) -> tuple[VerificationCheck, VerificationCheck, list[Signal]]:
    # checked_at is a Vietnam calendar date; a UTC "today" is one day behind before 07:00 VN.
    current_date = today or datetime.now(VN_TZ).date()
    company = VerificationCheck(summary_vi="Chưa có nguồn chính thức đủ để đối chiếu doanh nghiệp.")
    job = VerificationCheck(summary_vi="Chưa xác minh được tin tuyển dụng chính thức tương ứng.")
    signals: list[Signal] = []
    profile = catalog.find(facts.company_name)
    if profile is None:
        company.limitations_vi.append(
            "Doanh nghiệp chưa có trong danh mục nguồn tin cậy đang hỗ trợ."
        )
        return company, job, signals
    age = (current_date - date.fromisoformat(profile.checked_at)).days
    if age < 0 or age > 30:
        company.limitations_vi.append(
            "Tham chiếu đã quá hạn 30 ngày hoặc ngày kiểm tra không hợp lệ."
        )
        return company, job, signals
    company.status = "CORROBORATED"
    company.summary_vi = "Tên doanh nghiệp đối chiếu được với tham chiếu kênh chính thức."
    company.sources = [
        SourceEvidence(
            url=profile.source_url,
            checked_at=profile.checked_at,
            note_vi=profile.note_vi,
            mode="CURATED",
        )
    ]
    company.limitations_vi = [
        profile.scope_vi,
        "Chưa tra cứu trạng thái đăng ký pháp lý doanh nghiệp.",
    ]
    for domain in facts.email_domains:
        if profile.email_domains and not _within(domain.casefold(), set(profile.email_domains)):
            signals.append(
                _signal(
                    "JOB_CONTACT_DOMAIN_MISMATCH",
                    "Email trong tin khác tên miền liên hệ chính thức.",
                    f"Tên miền email: {domain}; tham chiếu: {', '.join(profile.email_domains)}",
                )
            )
            company.status = "MISMATCH"
    allowed = set(profile.official_domains) | {public_host(u) for u in profile.careers_urls}
    for candidate in facts.application_urls + (
        [facts.company_website] if facts.company_website else []
    ):
        try:
            # HTTP in a claim does not itself mean the hostname differs; fetching stays HTTPS.
            comparable = candidate if "://" in candidate else "https://" + candidate
            if comparable.startswith("http://"):
                comparable = "https://" + comparable[len("http://") :]
            host = public_host(comparable)
        except SourceFailure:
            host = "[URL không hợp lệ/không hỗ trợ]"
        if not _within(host, allowed):
            signals.append(
                _signal(
                    "JOB_APPLICATION_DOMAIN_MISMATCH",
                    "Tên miền ứng tuyển/website khác các kênh chính thức đã đối chiếu.",
                    f"Tên miền trong tin: {host}; kênh đối chiếu: {', '.join(sorted(allowed))}",
                )
            )
            company.status = "MISMATCH"
    if company.status == "MISMATCH":
        company.summary_vi = "Thông tin liên hệ trong tin khác kênh chính thức đã đối chiếu."
    if client is None or not facts.job_title:
        job.limitations_vi.append(
            "Cần tên vị trí và bật đọc nguồn chính thức để đối chiếu từng tin."
        )
        return company, job, signals
    source_mode: Literal["LIVE", "MOCK"] = "MOCK" if client.mode == "MOCK" else "LIVE"
    failures = False
    checked_pages: set[str] = set()
    queue = list(profile.careers_urls)
    if client.search_key:
        try:
            queue += await client.search(profile.name, facts.job_title, public_host(queue[0]))
        except SourceFailure:
            failures = True
    for url in queue:
        if len(checked_pages) >= 4 or url in checked_pages:
            continue
        checked_pages.add(url)
        try:
            html = await client.fetch(url)
            page = OfficialPage()
            page.feed(html)
            company.sources.append(
                SourceEvidence(
                    url=url,
                    checked_at=current_date.isoformat(),
                    mode=source_mode,
                    note_vi="Đã đọc trang thuộc cổng tuyển dụng trong danh mục nguồn chính thức.",
                )
            )
            for posting in page.postings(url):
                if normalize(posting.title).strip() != normalize(facts.job_title).strip():
                    continue
                if not posting.company_name or normalize(posting.company_name) not in {
                    normalize(a) for a in profile.aliases
                }:
                    continue
                if posting.expires:
                    try:
                        if date.fromisoformat(posting.expires[:10]) < current_date:
                            continue
                    except ValueError:
                        continue
                try:
                    posting_host = public_host(posting.url)
                except SourceFailure:
                    continue  # One malformed posting must not hide the rest of the page.
                if posting_host not in {public_host(u) for u in profile.careers_urls}:
                    continue
                job.status = "CORROBORATED"
                job.summary_vi = "Tìm thấy vị trí tương ứng trên nguồn tuyển dụng chính thức."
                job.posting_url = posting.url
                job.sources = [
                    SourceEvidence(
                        url=url,
                        checked_at=current_date.isoformat(),
                        mode=source_mode,
                        note_vi="Tên vị trí/doanh nghiệp khớp JobPosting trên trang đã đọc.",
                    )
                ]
                job.limitations_vi = [
                    "Tin chính thức tồn tại chưa xác minh người gửi bài đang được kiểm tra."
                ]
                if (
                    facts.salary_min_vnd is not None
                    and facts.salary_max_vnd is not None
                    and posting.salary_min_vnd is not None
                    and posting.salary_max_vnd is not None
                    and (
                        facts.salary_min_vnd > posting.salary_max_vnd
                        or facts.salary_max_vnd < posting.salary_min_vnd
                    )
                ):
                    job.status = "MISMATCH"
                    job.summary_vi = "Khoảng lương VND/tháng không giao với tin chính thức."
                    signals.append(
                        _signal(
                            "JOB_OFFICIAL_SALARY_MISMATCH",
                            "Mức lương khác dữ liệu tin chính thức.",
                            f"Trong tin: {facts.salary_min_vnd}–{facts.salary_max_vnd} VND/tháng; "
                            f"nguồn: {posting.salary_min_vnd}–{posting.salary_max_vnd} VND/tháng",
                        )
                    )
                if company.status == "MISMATCH":
                    job.status = "MISMATCH"
                    job.summary_vi = (
                        "Vị trí có trên nguồn chính thức nhưng kênh liên hệ không khớp."
                    )
                return company, job, signals
            # Follow only links whose label exactly matches the job title, on the registered host.
            for href, label in page.links[:100]:
                candidate = urljoin(url, href)
                try:
                    if normalize(label) == normalize(facts.job_title) and public_host(
                        candidate
                    ) == public_host(url):
                        queue.append(candidate)
                except SourceFailure:
                    continue
        except (SourceFailure, ValueError):
            failures = True
    job.limitations_vi.append(
        "Nguồn không đọc được/không đủ dữ liệu; không kết luận tin giả."
        if failures
        else "Chưa tìm thấy tin khớp trong các trang đã đọc; không kết luận tin giả."
    )
    return company, job, signals
