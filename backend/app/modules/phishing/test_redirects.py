"""Offline DNS/connect/redirect security and lifecycle evidence; no real target fetch."""

import asyncio
import socket
from unittest.mock import AsyncMock

import pytest

from app.modules.phishing.redirect_worker import probe, public_address
from app.modules.phishing.redirects import inspect_redirects


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.1.1",
        "192.168.0.1",
        "169.254.169.254",
        "0.0.0.0",
        "224.0.0.1",
        "100.64.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::7f00:1",
    ],
)
def test_blocks_special_destinations(ip):
    assert not public_address(ip)


def test_worker_rejects_mixed_dns_before_any_connection(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ],
    )
    monkeypatch.setattr(
        socket, "socket", lambda *a, **kw: pytest.fail("Connected before validation")
    )
    assert probe("https://example.com/")["error"] == "BLOCKED_ADDRESS"


def test_worker_pins_connection_and_does_not_read_body_or_reuse_cookies(monkeypatch):
    from app.modules.phishing import redirect_worker as worker

    calls = []

    def dns(*args, **kwargs):
        calls.append("dns")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]

    class Transport:
        def __init__(self, *args):
            pass

        def settimeout(self, timeout):
            assert timeout == 4

        def connect(self, destination):
            assert destination == ("93.184.216.34", 80)
            calls.append("connect_pinned")

        def close(self):
            pass

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, target, *, headers):
            assert method == "HEAD" and target == "/"
            assert set(headers) == {"Host", "User-Agent", "Connection"}
            assert headers["Host"] == "example.com"

        def getresponse(self):
            from email.message import Message
            from types import SimpleNamespace

            headers = Message()
            headers.add_header("Location", "https://example.org/")
            return SimpleNamespace(status=301, headers=headers)

        def close(self):
            pass

    monkeypatch.setattr(socket, "getaddrinfo", dns)
    monkeypatch.setattr(socket, "socket", Transport)
    monkeypatch.setattr(worker.http.client, "HTTPConnection", Connection)
    assert probe("http://example.com/") == {"status_code": 301, "location": "https://example.org/"}
    assert calls == ["dns", "connect_pinned"]


def test_docker_command_has_bounded_disposable_worker_and_cleanup(monkeypatch):
    from types import SimpleNamespace

    from app.modules.phishing import redirects

    commands = []

    async def spawn(*args, **kwargs):
        commands.append(args)
        if args[1] == "run":
            assert kwargs["stderr"] == asyncio.subprocess.DEVNULL
            return SimpleNamespace(
                returncode=0,
                communicate=AsyncMock(return_value=(b'{"status_code":200}', b"")),
            )
        return SimpleNamespace(returncode=0, wait=AsyncMock(return_value=0))

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    assert asyncio.run(redirects.docker_probe("https://example.com/")) == {"status_code": 200}
    command, cleanup = commands
    assert command[:3] == ("docker", "run", "--rm")
    assert "--pull=never" in command and "--read-only" in command and "--cap-drop=ALL" in command
    assert "--security-opt=no-new-privileges" in command and "--user=65534:65534" in command
    assert "--memory=64m" in command and "--pids-limit=16" in command
    assert all(
        option not in command for option in ("--privileged", "-v", "--volume", "-e", "--env")
    )
    assert cleanup == ("docker", "rm", "-f", command[command.index("--name") + 1])


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://[::1]/",
        "https://x:password@example.com/",
        "file:///etc/passwd",
        "https://example.com/path",
        "https://example.com/?secret=x",
        "https://example.com/#secret",
        "https://example.com:8443/",
    ],
)
def test_worker_rejects_private_input_without_dns(monkeypatch, url):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: pytest.fail("Unexpected DNS"))
    assert probe(url)["error"] in {"BLOCKED_ADDRESS", "BLOCKED_INPUT"}


def test_opt_in_privacy_and_every_redirect_revalidated():
    async def run():
        fake = AsyncMock(return_value={"status_code": 302, "location": "http://169.254.169.254/"})
        assert (await inspect_redirects("https://example.com/", probe=fake))["status"] == "DISABLED"
        fake.assert_not_awaited()
        report = await inspect_redirects("https://example.com/", enabled=True, probe=fake)
        assert report["status"] == "SKIPPED_SENSITIVE" and len(report["hops"]) == 1
        assert fake.await_count == 1
        assert "169.254" not in str(report)
        for url in (
            "https://example.com/?token=SECRET",
            "https://token.example.com/",
            "https://example.com/path",
        ):
            fake.reset_mock()
            report = await inspect_redirects(url, enabled=True, probe=fake)
            fake.assert_not_awaited()
            assert report["status"] == "SKIPPED_SENSITIVE" and "SECRET" not in str(report)

    asyncio.run(run())


def test_cross_domain_loop_hop_limit_and_upstream_failure():
    async def run():
        fake = AsyncMock(
            side_effect=[
                {"status_code": 301, "location": "https://example.org/"},
                {"status_code": 200, "location": None},
            ]
        )
        report = await inspect_redirects("https://example.com/", enabled=True, probe=fake)
        assert report["status"] == "COMPLETE" and report["cross_domain"]
        fake = AsyncMock(return_value={"status_code": 302, "location": "/"})
        assert (await inspect_redirects("https://example.com/", enabled=True, probe=fake))[
            "status"
        ] == "LOOP"
        fake = AsyncMock(
            side_effect=[{"status_code": 302, "location": f"https://d{i}.com/"} for i in range(4)]
        )
        assert (await inspect_redirects("https://example.com/", enabled=True, probe=fake))[
            "status"
        ] == "HOP_LIMIT"
        fake = AsyncMock(return_value={"status_code": True, "location": None})
        assert (await inspect_redirects("https://example.com/", enabled=True, probe=fake))[
            "status"
        ] == "INVALID_RESPONSE"
        fake = AsyncMock(side_effect=TimeoutError)
        assert (await inspect_redirects("https://example.com/", enabled=True, probe=fake))[
            "status"
        ] == "TIMEOUT"

    asyncio.run(run())
