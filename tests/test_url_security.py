"""tests/test_url_security.py – SSRF and URL validation tests."""

import pytest
from app.security.url_validation import URLValidationError, validate_url


def test_valid_http_url():
    url = validate_url("http://example.com", resolve_dns=False)
    assert url.startswith("http://example.com")


def test_valid_https_url():
    url = validate_url("https://example.com", resolve_dns=False)
    assert url.startswith("https://example.com")


def test_rejects_file_scheme():
    with pytest.raises(URLValidationError, match="scheme"):
        validate_url("file:///etc/passwd", resolve_dns=False)


def test_rejects_ftp_scheme():
    with pytest.raises(URLValidationError, match="scheme"):
        validate_url("ftp://example.com", resolve_dns=False)


def test_rejects_javascript_scheme():
    with pytest.raises(URLValidationError):
        validate_url("javascript:alert(1)", resolve_dns=False)


def test_rejects_localhost_hostname():
    with pytest.raises(URLValidationError, match="[Ll]ocalhost"):
        validate_url("http://localhost/admin", resolve_dns=False)


def test_rejects_127_0_0_1():
    with pytest.raises(URLValidationError):
        validate_url("http://127.0.0.1/", resolve_dns=False)


def test_rejects_127_anything():
    with pytest.raises(URLValidationError):
        validate_url("http://127.100.200.50/", resolve_dns=False)


def test_rejects_10_x_x_x():
    with pytest.raises(URLValidationError, match="forbidden"):
        validate_url("http://10.0.0.1/internal", resolve_dns=False)


def test_rejects_172_16_x_x():
    with pytest.raises(URLValidationError, match="forbidden"):
        validate_url("http://172.16.0.1/", resolve_dns=False)


def test_rejects_192_168_x_x():
    with pytest.raises(URLValidationError, match="forbidden"):
        validate_url("http://192.168.1.1/", resolve_dns=False)


def test_rejects_169_254_169_254_cloud_metadata():
    """AWS/GCP/Azure/Oracle Cloud metadata endpoint must be blocked."""
    with pytest.raises(URLValidationError):
        validate_url("http://169.254.169.254/latest/meta-data/", resolve_dns=False)


def test_rejects_ipv6_loopback():
    with pytest.raises(URLValidationError):
        validate_url("http://[::1]/", resolve_dns=False)


def test_rejects_0_0_0_0():
    with pytest.raises(URLValidationError):
        validate_url("http://0.0.0.0/", resolve_dns=False)


def test_rejects_blocked_port_22():
    with pytest.raises(URLValidationError, match="[Pp]ort"):
        validate_url("http://example.com:22/", resolve_dns=False)


def test_rejects_blocked_port_3306():
    with pytest.raises(URLValidationError, match="[Pp]ort"):
        validate_url("http://example.com:3306/", resolve_dns=False)


def test_rejects_too_long_url():
    url = "https://example.com/" + "a" * 3000
    with pytest.raises(URLValidationError, match="length"):
        validate_url(url, resolve_dns=False)


def test_strips_url_credentials():
    """Credentials in URL should be stripped out."""
    url = validate_url("http://user:pass@example.com/path", resolve_dns=False)
    assert "user" not in url or "pass" not in url


def test_rejects_empty_url():
    with pytest.raises(URLValidationError):
        validate_url("", resolve_dns=False)


def test_rejects_none_url():
    with pytest.raises((URLValidationError, TypeError)):
        validate_url(None, resolve_dns=False)
