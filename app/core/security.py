"""URL validation, domain allowlist enforcement, and SSRF protection."""

import ipaddress
import socket
from collections.abc import Callable, Sequence
from urllib.parse import urlparse

from app.core.exceptions import (
    DomainNotAllowedError,
    InvalidURLError,
    UnsafeDestinationError,
)

ALLOWED_SCHEMES = frozenset({"http", "https"})

# Well-known cloud metadata hostnames and IPs
BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "metadata.google.internal",
        "metadata.goog",
    }
)

CLOUD_METADATA_NETWORKS = (
    ipaddress.ip_network("169.254.169.254/32"),
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba metadata
)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
ResolverFunc = Callable[[str], list[str]]


def default_dns_resolver(hostname: str) -> list[str]:
    """Resolve a hostname to all unique IPv4/IPv6 addresses."""
    try:
        addr_info = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeDestinationError(f"Could not resolve hostname '{hostname}'.") from exc

    ips: list[str] = []
    for entry in addr_info:
        ip_str = entry[4][0]
        if ip_str not in ips:
            ips.append(ip_str)

    if not ips:
        raise UnsafeDestinationError(f"Hostname '{hostname}' resolved to no addresses.")
    return ips


def is_ip_blocked(ip_str: str) -> bool:
    """Return True if the IP is private, loopback, link-local, multicast, or reserved."""
    try:
        addr: IPAddress = ipaddress.ip_address(ip_str)
    except ValueError:
        return True

    # Unwrap IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped

    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return True

    return any(addr in net for net in CLOUD_METADATA_NETWORKS)


def is_host_allowed(hostname: str, allowed_domains: Sequence[str]) -> bool:
    """Check whether hostname matches an entry in allowed_domains (exact or subdomain)."""
    normalized_host = hostname.strip().lower().rstrip(".")
    for domain in allowed_domains:
        normalized_domain = domain.strip().lower().rstrip(".")
        if not normalized_domain:
            continue
        if normalized_host == normalized_domain or normalized_host.endswith(
            f".{normalized_domain}"
        ):
            return True
    return False


def validate_url(
    url: str,
    allowed_domains: Sequence[str],
    *,
    resolver: ResolverFunc = default_dns_resolver,
    check_dns: bool = True,
    require_allowlist: bool = True,
) -> str:
    """Validate URL syntax, scheme, allowlist (when required), and resolved IP safety.

    Returns the normalized URL string if safe; raises a WebPilotError subclass otherwise.
    """
    if not isinstance(url, str) or not url.strip():
        raise InvalidURLError("URL must be a non-empty string.")

    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise InvalidURLError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are allowed."
        )

    if not parsed.netloc or not parsed.hostname:
        raise InvalidURLError("URL must include a valid hostname.")

    if parsed.username is not None or parsed.password is not None:
        raise InvalidURLError("URLs with embedded credentials are not allowed.")

    hostname = parsed.hostname.strip().lower().rstrip(".")

    if hostname in BLOCKED_HOSTNAMES:
        raise UnsafeDestinationError(f"Hostname '{hostname}' is blocked by security policy.")

    # Reject raw IP literals that are non-public before allowlist checks
    try:
        ipaddress.ip_address(hostname)
        is_literal_ip = True
    except ValueError:
        is_literal_ip = False

    if is_literal_ip and is_ip_blocked(hostname):
        raise UnsafeDestinationError(f"IP address '{hostname}' is blocked by security policy.")

    if require_allowlist and not is_host_allowed(hostname, allowed_domains):
        raise DomainNotAllowedError(f"Domain '{hostname}' is not in the allowed domains list.")

    if check_dns:
        resolved_ips = resolver(hostname)
        for ip_str in resolved_ips:
            if is_ip_blocked(ip_str):
                raise UnsafeDestinationError(
                    f"Hostname '{hostname}' resolved to a blocked IP address."
                )

    return cleaned
