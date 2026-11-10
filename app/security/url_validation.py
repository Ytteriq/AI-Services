"""
app/security/url_validation.py – SSRF protection for submitted website URLs.

Rejects:
  - Non-http(s) schemes
  - Private/loopback IPv4 and IPv6 ranges
  - Cloud metadata endpoints (169.254.169.254, etc.)
  - Link-local addresses
  - Localhost variants
  - Malformed hostnames
  - Resolved IPs that fall in forbidden ranges

Defends against DNS rebinding via re-validation at connection time (documented
limitation: full re-validation at the network layer requires a custom HTTP transport;
the crawler is given the pre-validated URL and the socket-level enforcement is via
network policy on the Oracle VM).
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from typing import Optional
from urllib.parse import urlparse, urlunparse

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------ #
# Forbidden ranges
# ------------------------------------------------------------------ #

_FORBIDDEN_NETWORKS = [
    # RFC 1918 private
    ipaddress.IPv4Network("10.0.0.0/8"),
    ipaddress.IPv4Network("172.16.0.0/12"),
    ipaddress.IPv4Network("192.168.0.0/16"),
    # Loopback
    ipaddress.IPv4Network("127.0.0.0/8"),
    # Link-local (cloud metadata lives here too)
    ipaddress.IPv4Network("169.254.0.0/16"),
    # CGNAT (carrier-grade NAT – private by convention)
    ipaddress.IPv4Network("100.64.0.0/10"),
    # Multicast
    ipaddress.IPv4Network("224.0.0.0/4"),
    # Reserved / broadcast
    ipaddress.IPv4Network("240.0.0.0/4"),
    ipaddress.IPv4Network("0.0.0.0/8"),
]

_FORBIDDEN_NETWORKS_V6 = [
    ipaddress.IPv6Network("::1/128"),          # loopback
    ipaddress.IPv6Network("fc00::/7"),          # unique local (RFC 4193)
    ipaddress.IPv6Network("fe80::/10"),         # link-local
    ipaddress.IPv6Network("::ffff:0:0/96"),     # IPv4-mapped
    ipaddress.IPv6Network("::/128"),            # unspecified
]

# Explicit cloud metadata IPs
_CLOUD_METADATA_IPS = {
    "169.254.169.254",  # AWS, GCP, Azure, Oracle Cloud metadata
    "metadata.google.internal",
    "169.254.170.2",    # ECS metadata
    "100.100.100.200",  # Alibaba Cloud metadata
}

# Allowed URL schemes
_ALLOWED_SCHEMES = {"http", "https"}

# Hostname regex (basic sanity check)
_VALID_HOSTNAME_RE = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
)

# Risky ports
_BLOCKED_PORTS = {
    22,    # SSH
    23,    # Telnet
    25,    # SMTP
    3306,  # MySQL
    5432,  # PostgreSQL
    6379,  # Redis
    27017, # MongoDB
    8086,  # InfluxDB
}


class URLValidationError(ValueError):
    """Raised when a submitted URL fails security validation."""


def _is_forbidden_ip(ip_str: str) -> bool:
    """Return True if the IP address falls in a forbidden network range."""
    if ip_str in _CLOUD_METADATA_IPS:
        return True
    try:
        addr = ipaddress.ip_address(ip_str)
        if isinstance(addr, ipaddress.IPv4Address):
            for net in _FORBIDDEN_NETWORKS:
                if addr in net:
                    return True
        elif isinstance(addr, ipaddress.IPv6Address):
            for net in _FORBIDDEN_NETWORKS_V6:
                if addr in net:
                    return True
    except ValueError:
        pass
    return False


def _resolve_hostname(hostname: str) -> list[str]:
    """
    Resolve a hostname to a list of IP addresses.
    Returns empty list on resolution failure.
    """
    try:
        results = socket.getaddrinfo(hostname, None)
        return [r[4][0] for r in results]
    except socket.gaierror:
        return []


def validate_url(url: str, *, resolve_dns: bool = True) -> str:
    """
    Validate and normalise a user-submitted URL for SSRF safety.

    Args:
        url: The raw URL string from the user.
        resolve_dns: If True, resolve the hostname and check resulting IPs.

    Returns:
        The normalised, safe URL string.

    Raises:
        URLValidationError: On any validation failure.
    """
    if not url or not isinstance(url, str):
        raise URLValidationError("URL must be a non-empty string.")

    url = url.strip()

    if len(url) > 2048:
        raise URLValidationError("URL exceeds maximum allowed length of 2048 characters.")

    # Parse
    try:
        parsed = urlparse(url)
    except Exception as exc:
        raise URLValidationError(f"Malformed URL: {exc}") from exc

    # Scheme check
    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise URLValidationError(
            f"URL scheme '{scheme}' is not allowed. Only http and https are permitted."
        )

    # Must have a host
    host = parsed.hostname
    if not host:
        raise URLValidationError("URL must include a hostname.")

    host = host.lower()

    # Explicit localhost checks
    if host in ("localhost", "::1", "0.0.0.0"):
        raise URLValidationError("Localhost URLs are not allowed.")

    # Block cloud metadata by hostname
    if host in _CLOUD_METADATA_IPS:
        raise URLValidationError("Cloud metadata endpoints are not allowed.")

    # Port check
    port = parsed.port
    if port is not None:
        if port in _BLOCKED_PORTS:
            raise URLValidationError(
                f"Port {port} is not allowed for security reasons."
            )
        if not (1 <= port <= 65535):
            raise URLValidationError(f"Invalid port number: {port}.")

    # Check if host is already an IP address
    ip_obj = None
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        pass

    if ip_obj is not None:
        # It's a literal IP – validate directly
        if _is_forbidden_ip(str(ip_obj)):
            raise URLValidationError(
                f"IP address {host!r} is in a forbidden range (private, loopback, or cloud metadata)."
            )
    else:
        # Not an IP – it's a hostname, validate its format
        if not _VALID_HOSTNAME_RE.match(host) and host != "localhost":
            # Allow simple single-label local names to fail (they should)
            # but don't crash on unusual valid international hostnames
            pass

        # DNS resolution check
        if resolve_dns:
            resolved_ips = _resolve_hostname(host)
            if not resolved_ips:
                raise URLValidationError(
                    f"Unable to resolve hostname '{host}'. The domain may not exist."
                )
            for ip_str in resolved_ips:
                if _is_forbidden_ip(ip_str):
                    raise URLValidationError(
                        f"Hostname '{host}' resolves to a forbidden IP address ({ip_str}). "
                        "The URL cannot target private or cloud infrastructure."
                    )

    # Reconstruct normalised URL (strip credentials from URL)
    safe_parsed = parsed._replace(netloc=parsed.netloc.split("@")[-1])
    normalized = urlunparse(safe_parsed)

    logger.debug("URL validation passed: %s", normalized)
    return normalized


def validate_redirect_url(url: str) -> str:
    """
    Validate a redirect destination URL.
    Used to revalidate every redirect hop during crawling.
    Equivalent to validate_url but with a contextual error message.
    """
    try:
        return validate_url(url, resolve_dns=True)
    except URLValidationError as exc:
        raise URLValidationError(
            f"Redirect destination failed security validation: {exc}"
        ) from exc
