"""Versioned, reviewed reference material. No network, blacklist or new risk score."""

from functools import lru_cache
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from app.schemas.analysis import ContractModel

from .catalog import PATTERNS
from .contracts import Signal

_SOURCE_HOSTS = frozenset(
    {
        "vietcombank.com.vn",
        "digibankm5.vietcombank.com.vn",
        "vkist.mst.gov.vn",
        "bocongan.gov.vn",
        "consumer.ftc.gov",
    }
)


class Source(ContractModel):
    title: str = Field(min_length=1, max_length=160)
    publisher: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=600)
    locator: str = Field(min_length=1, max_length=160)
    checked_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def check_url(self) -> Self:
        url = urlsplit(self.url)
        if (
            url.scheme != "https"
            or url.hostname not in _SOURCE_HOSTS
            or url.username
            or url.password
        ):
            raise ValueError("Reference URLs must be public HTTPS links")
        return self


class RuleKnowledge(ContractModel):
    title_vi: str = Field(min_length=1, max_length=120)
    condition_vi: str = Field(min_length=1, max_length=180)
    insufficient_alone_vi: str = Field(min_length=1, max_length=200)
    why_vi: str = Field(min_length=1, max_length=200)
    unverified_vi: str = Field(min_length=1, max_length=160)
    verify_vi: str = Field(min_length=1, max_length=200)
    source_ids: list[str] = Field(min_length=1, max_length=3)


class Scenario(ContractModel):
    id: str = Field(pattern=r"^SC-[A-Z-]+$")
    title_vi: str = Field(min_length=1, max_length=120)
    all_of: list[str] = Field(min_length=1, max_length=4)
    any_of: list[str] = Field(max_length=4)
    stages_vi: list[str] = Field(min_length=2, max_length=4)


class Knowledge(ContractModel):
    version: str = Field(pattern=r"^sa-knowledge-\d{4}\.\d{2}\.\d{2}\.\d+$")
    reviewed_at: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    scope_vi: str
    sources: dict[str, Source]
    rules: dict[str, RuleKnowledge]
    scenarios: list[Scenario]

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        if set(self.rules) != set(PATTERNS):
            raise ValueError("Every detector pattern needs exactly one reference entry")
        if any(set(rule.source_ids) - self.sources.keys() for rule in self.rules.values()):
            raise ValueError("Unknown reference source")
        if len({scenario.id for scenario in self.scenarios}) != len(self.scenarios):
            raise ValueError("Duplicate scenario ID")
        for scenario in self.scenarios:
            codes = scenario.all_of + scenario.any_of
            if set(codes) - self.rules.keys() or len(codes) != len(set(codes)):
                raise ValueError("Invalid scenario rule references")
        return self


@lru_cache(maxsize=1)
def load_knowledge() -> Knowledge:
    return Knowledge.model_validate_json(Path(__file__).with_name("knowledge.json").read_bytes())


def ranked_signals(signals: list[Signal]) -> list[Signal]:
    """One representative per code; repeats never become independent evidence."""
    ranks = {"critical": 3, "high": 2, "medium": 1, "low": 0}
    ordered = sorted(signals, key=lambda s: (s["hard"], ranks[s["severity"]]), reverse=True)
    selected: dict[str, Signal] = {}
    for signal in ordered:
        quote = signal["evidence"].strip()
        if (
            signal["module"] == "scam_assistant"
            and signal["code"] in PATTERNS
            and quote
            and quote != "[BẰNG CHỨNG ĐÃ CHE]"
        ):
            selected.setdefault(signal["code"], signal)
    return list(selected.values())


def matched_scenarios(signals: list[Signal]) -> list[Scenario]:
    """Reference similarity from already-grounded signals, never a second verdict.

    A rule/model signal is still only an observation. Matching a scenario does
    not establish that the sender is an impersonator or the request is a crime.
    """
    codes = {signal["code"] for signal in ranked_signals(signals)}
    matches = [
        s
        for s in load_knowledge().scenarios
        if set(s.all_of) <= codes and (not s.any_of or set(s.any_of) & codes)
    ]
    return sorted(matches, key=lambda s: len(s.all_of) + bool(s.any_of), reverse=True)[:2]


def browser_catalog() -> dict[str, object]:
    # A committed build artifact keeps web testing independent of Python/API
    # startup. Export validation prevents silent source drift; no secrets exist here.
    return load_knowledge().model_dump(mode="json")
