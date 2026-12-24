"""Phase 4B SSRF-safe URL validation and optional bounded streaming remote retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpcore
import httpx

_ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}
_MAX_REDIRECTS = 3
_MAX_REMOTE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class UrlCheckResult:
    valid: bool
    normalized_url: str | None
    domain: str | None
    status: str  # verified | unreachable | blocked | invalid | unverified
    http_status: int | None = None
    redirect_count: int = 0
    mime_type: str | None = None
    content_hash: str | None = None
    error: str | None = None
    retrieved_at: datetime | None = None


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped is not None and _is_forbidden_ip(str(addr.ipv4_mapped)):
            return True
        if addr.sixtofour is not None and _is_forbidden_ip(str(addr.sixtofour)):
            return True
        if addr.teredo is not None:
            client_ip, server_ip = addr.teredo
            if _is_forbidden_ip(str(client_ip)) or _is_forbidden_ip(str(server_ip)):
                return True
    if (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_unspecified
    ):
        return True
    return not addr.is_global


def validate_public_url(url: str) -> tuple[bool, str | None, str | None, str | None]:
    """Validate URL syntax and block SSRF targets (unsafe schemes, localhost, private/link-local IPs).

    Returns (is_valid, canonical_url, domain, error_reason).
    Note: DNS resolution is checked prior to outbound requests; if a remote DNS server
    changes records between validation and socket connect (DNS rebinding TOCTOU), an
    external network boundary/egress proxy is still recommended in production.
    """
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        return False, None, None, "URL must be between 1 and 2048 characters."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return False, None, None, "URL contains disallowed control characters."

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        return False, None, None, f"Unsupported URL scheme '{scheme or 'none'}'; only http and https are allowed."

    if parsed.username or parsed.password:
        return False, None, None, "Embedded URL credentials are not permitted."

    try:
        port = parsed.port
    except ValueError:
        return False, None, None, "URL contains an invalid port."
    if port is not None and not (1 <= port <= 65535):
        return False, None, None, "URL port is out of valid range (1-65535)."

    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False, None, None, "URL must include a valid hostname."

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".localhost") or hostname.endswith(".local"):
        return False, None, hostname, f"Blocked local/internal hostname '{hostname}'."

    # Check literal IP first
    try:
        ipaddress.ip_address(hostname)
        if _is_forbidden_ip(hostname):
            return False, None, hostname, f"Blocked non-public IP address '{hostname}'."
    except ValueError:
        # Domain name: resolve DNS and block any private/loopback/link-local IP
        try:
            infos = socket.getaddrinfo(hostname, port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
            for info in infos:
                resolved_ip = info[4][0]
                if _is_forbidden_ip(resolved_ip):
                    return False, None, hostname, f"Hostname '{hostname}' resolved to non-public IP '{resolved_ip}'."
        except socket.gaierror:
            # Allow syntactic canonicalization; live fetch will report unreachable if DNS fails
            pass

    netloc = hostname
    if port:
        if not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
            netloc = f"{hostname}:{port}"
    canonical = urlunparse((scheme, netloc, parsed.path or "/", parsed.params, parsed.query, ""))
    return True, canonical, hostname, None


class PinnedIPNetworkBackend(httpcore.SyncBackend):
    """Connects directly to pre-validated public IPs without a second DNS lookup."""

    def __init__(self, expected_host: str, expected_port: int, pinned_ips: tuple[str, ...]) -> None:
        super().__init__()
        self._expected_host = expected_host.lower().rstrip(".")
        self._expected_port = expected_port
        self._pinned_ips = pinned_ips

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.NetworkStream:
        if host.lower().rstrip(".") != self._expected_host or port != self._expected_port:
            raise httpcore.ConnectError("Pinned transport rejected unexpected host or port.")
        if not self._pinned_ips:
            raise httpcore.ConnectError("No validated public IP addresses available.")
        last_exc: Exception | None = None
        for pinned_ip in self._pinned_ips:
            if _is_forbidden_ip(pinned_ip):
                raise httpcore.ConnectError("Pinned IP failed safety check.")
            try:
                return super().connect_tcp(
                    pinned_ip,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:
                last_exc = exc
        raise last_exc or httpcore.ConnectError("Failed to connect to validated IP.")


class PinnedIPHTTPTransport(httpx.HTTPTransport):
    """HTTP/HTTPS transport pinning socket connections to validated IPs while preserving TLS SNI/Host."""

    def __init__(self, expected_host: str, expected_port: int, pinned_ips: tuple[str, ...]) -> None:
        super().__init__(verify=True, trust_env=False, http1=True, http2=False, retries=0)
        ssl_context = httpx.create_ssl_context(verify=True, trust_env=False)
        self._pool = httpcore.ConnectionPool(
            ssl_context=ssl_context,
            max_connections=10,
            max_keepalive_connections=0,
            http1=True,
            http2=False,
            retries=0,
            network_backend=PinnedIPNetworkBackend(expected_host, expected_port, pinned_ips),
        )


def _resolve_validated_ips(url: str) -> tuple[str, int, tuple[str, ...]]:
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower().rstrip(".")
    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        ipaddress.ip_address(host)
        if _is_forbidden_ip(host):
            raise ValueError(f"Blocked non-public IP address '{host}'.")
        return host, port, (host,)
    except ValueError as exc:
        if "Blocked non-public" in str(exc):
            raise
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        ip_str = str(info[4][0])
        if _is_forbidden_ip(ip_str):
            raise ValueError(f"Hostname '{host}' resolved to non-public IP '{ip_str}'.")
        if ip_str not in ips:
            ips.append(ip_str)
    if not ips:
        raise ValueError(f"Hostname '{host}' resolved to no addresses.")
    return host, port, tuple(ips)


def _validate_url_syntax(url: str) -> tuple[bool, str | None, str | None, str | None]:
    """Validate URL syntax without resolving DNS (used internally when _resolve_validated_ips runs)."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        return False, None, None, "URL must be between 1 and 2048 characters."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return False, None, None, "URL contains disallowed control characters."
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _ALLOWED_SCHEMES:
        return False, None, None, f"Unsupported URL scheme '{scheme or 'none'}'; only http and https are allowed."
    if parsed.username or parsed.password:
        return False, None, None, "Embedded URL credentials are not permitted."
    try:
        port = parsed.port
    except ValueError:
        return False, None, None, "URL contains an invalid port."
    if port is not None and not (1 <= port <= 65535):
        return False, None, None, "URL port is out of valid range (1-65535)."
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if not hostname:
        return False, None, None, "URL must include a valid hostname."
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".localhost") or hostname.endswith(".local"):
        return False, None, hostname, f"Blocked local/internal hostname '{hostname}'."
    netloc = hostname
    if port:
        if not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
            netloc = f"{hostname}:{port}"
    canonical = urlunparse((scheme, netloc, parsed.path or "/", parsed.params, parsed.query, ""))
    return True, canonical, hostname, None


def verify_url_target(
    url: str,
    *,
    fetch_remote: bool = False,
    timeout_seconds: float = 5.0,
    client: httpx.Client | None = None,
) -> UrlCheckResult:
    """Validate URL for SSRF safety and optionally perform a bounded streaming HTTP GET verification."""
    if not fetch_remote:
        ok, canonical, domain, err = validate_public_url(url)
        if not ok:
            status = "blocked" if (err and ("Blocked" in err or "credentials" in err)) else "invalid"
            return UrlCheckResult(
                valid=False,
                normalized_url=canonical,
                domain=domain,
                status=status,
                error=err,
            )
        return UrlCheckResult(
            valid=True,
            normalized_url=canonical,
            domain=domain,
            status="unverified",
            error="Syntax and SSRF safety validated; remote fetch was not requested.",
        )

    ok, canonical, domain, err = _validate_url_syntax(url)
    if not ok:
        status = "blocked" if (err and ("Blocked" in err or "credentials" in err)) else "invalid"
        return UrlCheckResult(
            valid=False,
            normalized_url=canonical,
            domain=domain,
            status=status,
            error=err,
        )

    current_url = canonical or url
    visited: set[str] = {current_url}
    redirects = 0
    owns_client = client is None
    try:
        while True:
            if owns_client:
                try:
                    hop_host, hop_port, hop_ips = _resolve_validated_ips(current_url)
                except ValueError as exc:
                    return UrlCheckResult(
                        valid=False,
                        normalized_url=current_url,
                        domain=domain,
                        status="blocked",
                        redirect_count=redirects,
                        error=str(exc),
                    )
                except OSError:
                    return UrlCheckResult(
                        valid=False,
                        normalized_url=current_url,
                        domain=domain,
                        status="unreachable",
                        redirect_count=redirects,
                        error="Hostname could not be resolved.",
                    )
                hop_transport = PinnedIPHTTPTransport(hop_host, hop_port, hop_ips)
                hop_client = httpx.Client(
                    transport=hop_transport,
                    follow_redirects=False,
                    timeout=timeout_seconds,
                    trust_env=False,
                )
            else:
                hop_transport = None
                hop_client = client

            try:
                with hop_client.stream("GET", current_url) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308):
                        redirects += 1
                        if redirects > _MAX_REDIRECTS:
                            return UrlCheckResult(
                                valid=False,
                                normalized_url=current_url,
                                domain=domain,
                                status="blocked",
                                http_status=resp.status_code,
                                redirect_count=redirects,
                                error=f"Exceeded maximum redirect limit ({_MAX_REDIRECTS}).",
                            )
                        location = resp.headers.get("location")
                        if not location:
                            return UrlCheckResult(
                                valid=False,
                                normalized_url=current_url,
                                domain=domain,
                                status="invalid",
                                http_status=resp.status_code,
                                redirect_count=redirects,
                                error="Redirect response missing Location header.",
                            )
                        resolved_target = urljoin(current_url, location.strip())
                        next_ok, next_canon, next_domain, next_err = validate_public_url(resolved_target)
                        if not next_ok:
                            return UrlCheckResult(
                                valid=False,
                                normalized_url=current_url,
                                domain=next_domain or domain,
                                status="blocked",
                                http_status=resp.status_code,
                                redirect_count=redirects,
                                error=f"Redirect target blocked: {next_err}",
                            )
                        next_url = next_canon or resolved_target
                        if next_url in visited:
                            return UrlCheckResult(
                                valid=False,
                                normalized_url=next_url,
                                domain=next_domain or domain,
                                status="blocked",
                                http_status=resp.status_code,
                                redirect_count=redirects,
                                error="Redirect loop detected.",
                            )
                        visited.add(next_url)
                        current_url = next_url
                        domain = next_domain or domain
                        continue

                    hasher = hashlib.sha256()
                    total_bytes = 0
                    for chunk in resp.iter_bytes(chunk_size=16384):
                        total_bytes += len(chunk)
                        if total_bytes > _MAX_REMOTE_BYTES:
                            return UrlCheckResult(
                                valid=False,
                                normalized_url=current_url,
                                domain=domain,
                                status="invalid",
                                http_status=resp.status_code,
                                redirect_count=redirects,
                                error="Remote response exceeded 2 MB verification cap.",
                            )
                        hasher.update(chunk)

                    content_hash = hasher.hexdigest() if total_bytes > 0 else None
                    mime = resp.headers.get("content-type", "").split(";")[0].strip() or None
                    now = datetime.now(timezone.utc)
                    if 200 <= resp.status_code < 400:
                        return UrlCheckResult(
                            valid=True,
                            normalized_url=current_url,
                            domain=domain,
                            status="verified",
                            http_status=resp.status_code,
                            redirect_count=redirects,
                            mime_type=mime,
                            content_hash=content_hash,
                            retrieved_at=now,
                        )
                    return UrlCheckResult(
                        valid=False,
                        normalized_url=current_url,
                        domain=domain,
                        status="unreachable",
                        http_status=resp.status_code,
                        redirect_count=redirects,
                        mime_type=mime,
                        error=f"Remote server returned HTTP {resp.status_code}.",
                        retrieved_at=now,
                    )
            finally:
                if owns_client and hop_client is not None:
                    hop_client.close()
    except httpx.TimeoutException:
        return UrlCheckResult(
            valid=False,
            normalized_url=current_url,
            domain=domain,
            status="unreachable",
            redirect_count=redirects,
            error="Remote verification timed out.",
        )
    except httpx.HTTPError as exc:
        return UrlCheckResult(
            valid=False,
            normalized_url=current_url,
            domain=domain,
            status="unreachable",
            redirect_count=redirects,
            error=f"Network error: {type(exc).__name__}",
        )
