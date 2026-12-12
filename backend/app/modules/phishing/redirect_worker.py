"""One HEAD request per disposable container. Stdlib only, no env/secrets/mounts.

The parent validates root-URL privacy before EVERY hop. Defense in depth here:
reject userinfo/path/query/fragment/IP literals; resolve once; reject any nonpublic
answer; connect to the checked numeric address while retaining HTTPS SNI/Host.
Never follow redirects, read response bodies, execute JS or save cookies/files.
"""

import http.client
import ipaddress
import json
import socket
import ssl
import sys
from urllib.parse import urlsplit


def public_address(value: str) -> bool:
    address = ipaddress.ip_address(value)
    if not address.is_global or address.is_multicast:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        return not (address.ipv4_mapped or address.sixtofour or address.teredo) and not any(
            address in ipaddress.ip_network(network)
            for network in ("64:ff9b::/96", "64:ff9b:1::/48")
        )
    return True


def probe(url: str) -> dict[str, int | str | None]:
    parts = urlsplit(url)
    if (
        len(url) > 2048
        or parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.port is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
        or "?" in url
        or "#" in url
        or "\\" in url
        or any(ord(c) < 33 or ord(c) > 126 for c in url)
    ):
        return {"error": "BLOCKED_INPUT"}
    host = parts.hostname
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return {"error": "BLOCKED_ADDRESS"}
    port = 443 if parts.scheme == "https" else 80
    addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if (
        not addresses
        or len(addresses) > 32
        or any(not public_address(str(info[4][0])) for info in addresses)
    ):
        return {"error": "BLOCKED_ADDRESS"}
    family, kind, protocol, _, destination = addresses[0]
    connection = http.client.HTTPConnection(host, port, timeout=4)
    transport = socket.socket(family, kind, protocol)
    transport.settimeout(4)
    try:
        transport.connect(destination)  # checked sockaddr, never resolve hostname again
        if parts.scheme == "https":
            transport = ssl.create_default_context().wrap_socket(transport, server_hostname=host)
        connection.sock = transport
        connection.request(
            "HEAD",
            "/",
            headers={
                "Host": host,
                "User-Agent": "ShipCODE-Sentinal-Redirect/1.0",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        locations = response.headers.get_all("Location", [])
        if len(locations) > 1 or (locations and len(locations[0]) > 2048):
            return {"error": "INVALID_RESPONSE"}
        return {"status_code": response.status, "location": locations[0] if locations else None}
    finally:
        connection.close()
        transport.close()


if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(2050)
        if len(data) > 2048:
            raise ValueError()
        result = probe(data.decode("ascii"))
    except TimeoutError:
        result = {"error": "TIMEOUT"}
    except Exception:
        result = {"error": "UNAVAILABLE"}
    print(json.dumps(result))
