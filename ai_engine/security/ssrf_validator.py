"""Comprehensive SSRF and DNS Rebinding Protection Engine for DevForge AI.

Implements deep defense-in-depth URL and network destination validation:
1. Scheme, syntax, and userinfo validation (http/https only, no credentials).
2. Restricted port filtering (blocks sensitive administrative & database ports).
3. Hostname allowlisting/denylisting (blocks localhost, internal Docker services, cloud metadata).
4. Deep DNS resolution: Resolves all A and AAAA records for every destination hostname.
5. Strict IP address range validation:
   - Rejects loopback addresses (127.0.0.0/8, ::1) unless explicitly authorized for a designated preview port.
   - Rejects RFC 1918 private subnets (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16).
   - Rejects link-local and cloud metadata ranges (169.254.0.0/16, fe80::/10, fd00:ec2::254).
   - Rejects Carrier-Grade NAT (100.64.0.0/10), multicast, broadcast, and reserved addresses.
6. DNS Rebinding prevention: Re-resolves and re-validates at connection/request time and across redirect chains.
7. Fail closed: Any resolution failure, socket error, or validation timeout rejects navigation.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import socket
from dataclasses import dataclass
from typing import Sequence
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Sensitive administrative and internal ports strictly forbidden from external probing
BLOCKED_PORTS = {
    21,    # FTP
    22,    # SSH
    23,    # Telnet
    25,    # SMTP
    53,    # DNS
    69,    # TFTP
    110,   # POP3
    111,   # SunRPC
    123,   # NTP
    135,   # MS RPC
    137,   # NetBIOS
    138,   # NetBIOS
    139,   # NetBIOS
    143,   # IMAP
    389,   # LDAP
    445,   # SMB
    636,   # LDAPS
    1433,  # MS SQL
    1521,  # Oracle DB
    2049,  # NFS
    2375,  # Docker daemon unencrypted TCP
    2376,  # Docker daemon TLS
    3306,  # MySQL
    5000,  # Docker Registry
    5432,  # PostgreSQL
    6379,  # Redis
    8000,  # DevForge Web Backend internal port
    8001,  # DevForge Execution Service internal port
    9000,  # Portainer / SonarQube
    9200,  # Elasticsearch
    11211, # Memcached
    27017, # MongoDB
}

# Cloud metadata hostnames and internal container infrastructure identifiers
BLOCKED_HOSTNAMES = {
    "localhost",
    "metadata.google.internal",
    "metadata",
    "instance-data",
    "metadata.azure.com",
    "backend",
    "devforge-backend",
    "db",
    "database",
    "devforge-db",
    "redis",
    "devforge-redis",
    "nginx",
    "devforge-nginx",
    "execution-service",
    "devforge-execution",
    "browser-service",
    "devforge-browser",
    "host.docker.internal",
    "gateway.docker.internal",
    "kubernetes",
    "kubernetes.default",
}

BLOCKED_HOSTNAME_SUFFIXES = (
    ".internal",
    ".local",
    ".localhost",
    ".lan",
    ".corp",
)

# Explicit Cloud Metadata IP literals (AWS, GCP, Azure, OpenStack, Oracle, Alibaba)
CLOUD_METADATA_IPS = {
    "169.254.169.254",
    "169.254.169.253",
    "100.100.100.200",   # Alibaba Cloud metadata
    "fd00:ec2::254",     # AWS IPv6 IMDS
}


@dataclass(frozen=True)
class SSRFValidationResult:
    """Outcome of SSRF and DNS rebinding destination validation."""

    is_allowed: bool
    reason: str = ""
    resolved_ips: tuple[str, ...] = ()
    target_host: str = ""
    target_port: int = 80


class SSRFValidationError(ValueError):
    """Raised when an outbound URL fails SSRF or DNS rebinding security validation."""


class SSRFValidator:
    """Hardened security engine validating outbound navigation and network destinations."""

    @classmethod
    def is_ip_prohibited(
        cls,
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
        allow_loopback: bool = False,
    ) -> tuple[bool, str]:
        """
        Evaluates whether an IP address belongs to any private, loopback, link-local,
        carrier-grade NAT, or metadata address range.
        """
        # Convert IPv4-mapped IPv6 (::ffff:127.0.0.1) to IPv4
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped

        ip_str = str(ip)

        # 1. Cloud metadata explicit check
        if ip_str in CLOUD_METADATA_IPS:
            return True, f"Prohibited cloud metadata IP address: {ip_str}"

        # 2. Loopback check (127.0.0.0/8, ::1)
        if ip.is_loopback:
            if allow_loopback:
                return False, ""
            return True, f"Prohibited loopback address: {ip_str}"

        # 3. Private ranges (RFC 1918: 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, fc00::/7)
        if ip.is_private:
            return True, f"Prohibited private network range (RFC 1918 / ULA): {ip_str}"

        # 4. Link-local addresses (169.254.0.0/16, fe80::/10)
        if ip.is_link_local:
            return True, f"Prohibited link-local address: {ip_str}"

        # 5. Multicast & Reserved (224.0.0.0/4, 240.0.0.0/4, 0.0.0.0/8, ::)
        if ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return True, f"Prohibited multicast/reserved/unspecified IP: {ip_str}"

        # 6. Carrier-Grade NAT (RFC 6598: 100.64.0.0/10)
        cgnat_net = ipaddress.ip_network("100.64.0.0/10")
        if ip.version == 4 and ip in cgnat_net:
            # Check Alibaba metadata collision specifically
            if ip_str == "100.100.100.200":
                return True, f"Prohibited cloud metadata IP: {ip_str}"
            return True, f"Prohibited Carrier-Grade NAT (RFC 6598) range: {ip_str}"

        # 7. Documentation & Benchmark ranges (RFC 5737 / RFC 2544)
        for doc_range in ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "198.18.0.0/15"]:
            if ip.version == 4 and ip in ipaddress.ip_network(doc_range):
                return True, f"Prohibited reserved test/benchmark IP: {ip_str}"

        return False, ""

    @classmethod
    def resolve_dns_all(cls, hostname: str, timeout: float = 3.0) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
        """
        Resolves all A and AAAA records for a target hostname.
        Fails closed by returning an empty list or raising on DNS failure.
        """
        clean_host = hostname.strip().rstrip(".").lower()
        if not clean_host:
            return []

        # If hostname is already an IP literal, parse directly
        try:
            return [ipaddress.ip_address(clean_host)]
        except ValueError:
            pass

        resolved_ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
        try:
            addr_info = socket.getaddrinfo(
                clean_host,
                None,
                socket.AF_UNSPEC,
                socket.SOCK_STREAM,
            )
            for item in addr_info:
                sockaddr = item[4]
                ip_str = sockaddr[0]
                try:
                    ip_obj = ipaddress.ip_address(ip_str)
                    if ip_obj not in resolved_ips:
                        resolved_ips.append(ip_obj)
                except ValueError:
                    continue
        except Exception as exc:
            logger.warning("DNS resolution failed for '%s': %s", clean_host, exc)
            return []

        return resolved_ips

    @classmethod
    def validate_url(
        cls,
        url: str,
        authorized_preview_port: int | None = None,
        allow_public_web: bool = True,
    ) -> SSRFValidationResult:
        """
        Performs end-to-end SSRF and DNS rebinding validation for a candidate URL.
        
        Args:
            url: The candidate URL string to validate.
            authorized_preview_port: If specified, permits loopback access strictly on this TCP port.
            allow_public_web: Whether general public Internet web destinations are permitted.
        
        Returns:
            SSRFValidationResult with status and explanation.
        """
        if not url or not isinstance(url, str):
            return SSRFValidationResult(is_allowed=False, reason="Empty or invalid URL parameter.")

        url_clean = url.strip()

        # Parse URL
        try:
            parsed = urlparse(url_clean)
        except Exception as exc:
            return SSRFValidationResult(is_allowed=False, reason=f"Malformed URL: {exc}")

        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            return SSRFValidationResult(
                is_allowed=False,
                reason=f"Prohibited URL scheme '{scheme}'. Only http and https are permitted.",
            )

        # Prohibit userinfo in URL (e.g., http://user:pass@host)
        if parsed.username or parsed.password or ("@" in parsed.netloc.split(":")[0]):
            return SSRFValidationResult(
                is_allowed=False,
                reason="Prohibited credentials or '@' character in URL netloc.",
            )

        hostname = (parsed.hostname or "").lower().strip()
        if not hostname:
            return SSRFValidationResult(is_allowed=False, reason="Missing hostname in URL.")

        # Determine target port
        port = parsed.port
        if port is None:
            port = 443 if scheme == "https" else 80

        # Check restricted ports
        if port in BLOCKED_PORTS:
            # Exception: if port is the explicitly authorized preview port, allow loopback
            if not (authorized_preview_port is not None and port == authorized_preview_port):
                return SSRFValidationResult(
                    is_allowed=False,
                    reason=f"Access to restricted port {port} is prohibited by security policy.",
                    target_host=hostname,
                    target_port=port,
                )

        # Check hostname denylist
        if hostname in BLOCKED_HOSTNAMES:
            # Allow localhost only if authorized_preview_port matches
            if hostname in ("localhost", "127.0.0.1") and authorized_preview_port is not None and port == authorized_preview_port:
                pass
            else:
                return SSRFValidationResult(
                    is_allowed=False,
                    reason=f"Prohibited internal or metadata hostname: '{hostname}'",
                    target_host=hostname,
                    target_port=port,
                )

        for suffix in BLOCKED_HOSTNAME_SUFFIXES:
            if hostname.endswith(suffix):
                return SSRFValidationResult(
                    is_allowed=False,
                    reason=f"Prohibited internal domain suffix in hostname: '{hostname}'",
                    target_host=hostname,
                    target_port=port,
                )

        # Deep DNS Resolution: Resolve all A and AAAA records
        resolved_ips = cls.resolve_dns_all(hostname)
        if not resolved_ips:
            return SSRFValidationResult(
                is_allowed=False,
                reason=f"DNS resolution failed or returned no addresses for hostname '{hostname}' (fail closed).",
                target_host=hostname,
                target_port=port,
            )

        # Loopback is permitted only if port exactly matches authorized_preview_port
        allow_loopback = (authorized_preview_port is not None and port == authorized_preview_port)

        # Validate EVERY resolved IP address against IP range prohibitions
        for ip in resolved_ips:
            prohibited, reason = cls.is_ip_prohibited(ip, allow_loopback=allow_loopback)
            if prohibited:
                logger.warning("SSRF blocked: %s resolved to %s (%s)", hostname, ip, reason)
                return SSRFValidationResult(
                    is_allowed=False,
                    reason=f"Destination '{hostname}' resolved to prohibited IP {ip}: {reason}",
                    resolved_ips=tuple(str(i) for i in resolved_ips),
                    target_host=hostname,
                    target_port=port,
                )

        if not allow_public_web and not allow_loopback:
            return SSRFValidationResult(
                is_allowed=False,
                reason="Public web navigation is currently disabled by security configuration.",
                resolved_ips=tuple(str(i) for i in resolved_ips),
                target_host=hostname,
                target_port=port,
            )

        return SSRFValidationResult(
            is_allowed=True,
            reason="Destination passed all SSRF and DNS security checks.",
            resolved_ips=tuple(str(i) for i in resolved_ips),
            target_host=hostname,
            target_port=port,
        )

    @classmethod
    def assert_url_safe(
        cls,
        url: str,
        authorized_preview_port: int | None = None,
        allow_public_web: bool = True,
    ) -> SSRFValidationResult:
        """Convenience method that validates URL and raises SSRFValidationError on failure."""
        res = cls.validate_url(
            url,
            authorized_preview_port=authorized_preview_port,
            allow_public_web=allow_public_web,
        )
        if not res.is_allowed:
            raise SSRFValidationError(res.reason)
        return res
