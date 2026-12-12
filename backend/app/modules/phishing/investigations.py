"""Request-scoped URL relationships; no network or history mining."""

from __future__ import annotations

from itertools import combinations
from typing import Any

from app.modules.phishing.rules import _PSL, URLValidationError, validate_url


def request_graph(urls: list[str]) -> dict[str, Any]:
    """Edges prove shared registrable domain only, never common ownership/crime.

    Collapse paths/queries into masked origins before creating public identifiers.
    Do not connect separate users, cases, masked phone numbers or bank accounts.
    """
    nodes: list[dict[str, str]] = []
    groups: dict[str, str] = {}
    seen: set[str] = set()
    for raw in urls[:10]:
        try:
            parsed = validate_url(raw)
        except URLValidationError:
            continue
        origin = parsed.public_url
        # Numeric hostname redaction can collide: omit it rather than fabricate a relation.
        if origin in seen or "[redacted]" in origin:
            continue
        seen.add(origin)
        node_id = f"u{len(nodes)}"
        nodes.append({"id": node_id, "origin": origin})
        domain = _PSL(parsed.hostname).top_domain_under_public_suffix
        if domain and not parsed.is_ip:
            groups[node_id] = domain
    edges = [
        {"source": a, "target": b, "relation": "SAME_REGISTERED_DOMAIN"}
        for a, b in combinations(groups, 2)
        if groups[a] == groups[b]
    ]
    return {"scope": "CURRENT_INPUT", "nodes": nodes, "edges": edges}
