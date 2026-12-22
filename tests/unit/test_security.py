"""Unit tests for URL validation, domain allowlist, and SSRF protection."""

import pytest

from app.core.exceptions import (
    DomainNotAllowedError,
    ErrorCode,
    InvalidURLError,
    UnsafeDestinationError,
)
from app.core.security import is_host_allowed, is_ip_blocked, validate_url

ALLOWED_DOMAINS = ["books.toscrape.com"]


def public_resolver(_: str) -> list[str]:
    return ["93.184.216.34"]


def private_resolver(_: str) -> list[str]:
    return ["192.168.1.10"]


def mixed_resolver(_: str) -> list[str]:
    return ["93.184.216.34", "169.254.169.254"]


class TestIsIpBlocked:
    @pytest.mark.parametrize(
        "ip",
        [
            "127.0.0.1",
            "10.0.0.1",
            "172.16.0.5",
            "192.168.0.1",
            "169.254.169.254",
            "0.0.0.0",
            "::1",
            "::ffff:127.0.0.1",
            "224.0.0.1",
            "not-an-ip",
        ],
    )
    def test_blocks_unsafe_ips(self, ip: str) -> None:
        assert is_ip_blocked(ip) is True

    @pytest.mark.parametrize("ip", ["93.184.216.34", "1.1.1.1", "8.8.8.8"])
    def test_allows_public_ips(self, ip: str) -> None:
        assert is_ip_blocked(ip) is False


class TestIsHostAllowed:
    def test_exact_match_and_case_insensitive(self) -> None:
        assert is_host_allowed("Books.ToScrape.com", ALLOWED_DOMAINS) is True

    def test_subdomain_match(self) -> None:
        assert is_host_allowed("sub.books.toscrape.com", ALLOWED_DOMAINS) is True

    def test_rejects_suffix_spoofing(self) -> None:
        assert is_host_allowed("evil-books.toscrape.com", ALLOWED_DOMAINS) is False

    def test_rejects_unrelated_domain(self) -> None:
        assert is_host_allowed("example.com", ALLOWED_DOMAINS) is False


class TestValidateUrl:
    def test_accepts_allowed_https_url(self) -> None:
        url = "https://books.toscrape.com/"
        assert validate_url(url, ALLOWED_DOMAINS, resolver=public_resolver) == url

    def test_accepts_allowed_http_url(self) -> None:
        url = "http://books.toscrape.com/catalogue/page-1.html"
        assert validate_url(url, ALLOWED_DOMAINS, resolver=public_resolver) == url

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "   ",
            "ftp://books.toscrape.com/",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "https://user:pass@books.toscrape.com/",
            "not-a-url",
        ],
    )
    def test_rejects_invalid_url_or_scheme(self, bad_url: str) -> None:
        with pytest.raises(InvalidURLError) as exc_info:
            validate_url(bad_url, ALLOWED_DOMAINS, resolver=public_resolver)
        assert exc_info.value.code == ErrorCode.INVALID_URL

    @pytest.mark.parametrize(
        "unsafe_url",
        [
            "http://localhost:8000/",
            "http://127.0.0.1/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/admin",
            "http://192.168.1.1/",
            "http://[::1]/",
            "http://metadata.google.internal/",
        ],
    )
    def test_rejects_unsafe_hosts_and_literals(self, unsafe_url: str) -> None:
        with pytest.raises(UnsafeDestinationError) as exc_info:
            validate_url(unsafe_url, ALLOWED_DOMAINS, resolver=public_resolver)
        assert exc_info.value.code == ErrorCode.UNSAFE_DESTINATION

    def test_rejects_disallowed_domain(self) -> None:
        with pytest.raises(DomainNotAllowedError) as exc_info:
            validate_url("https://example.com/", ALLOWED_DOMAINS, resolver=public_resolver)
        assert exc_info.value.code == ErrorCode.DOMAIN_NOT_ALLOWED

    def test_rejects_dns_resolving_to_private_ip(self) -> None:
        with pytest.raises(UnsafeDestinationError) as exc_info:
            validate_url(
                "https://books.toscrape.com/",
                ALLOWED_DOMAINS,
                resolver=private_resolver,
            )
        assert exc_info.value.code == ErrorCode.UNSAFE_DESTINATION

    def test_rejects_dns_with_any_blocked_ip(self) -> None:
        with pytest.raises(UnsafeDestinationError):
            validate_url(
                "https://books.toscrape.com/",
                ALLOWED_DOMAINS,
                resolver=mixed_resolver,
            )
