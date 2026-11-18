#!/usr/bin/env python3
"""Generates self-signed TLS certificates for DevForge AI Nginx HTTPS termination."""

from __future__ import annotations

import datetime
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import NameOID

REPO_ROOT = Path(__file__).resolve().parent.parent
CERTS_DIR = REPO_ROOT / "deploy" / "nginx" / "certs"


def generate_self_signed_cert(
    certs_dir: Path = CERTS_DIR,
    hostname: str = "localhost",
    valid_days: int = 365,
) -> tuple[Path, Path]:
    """Generates an RSA private key and self-signed X.509 certificate."""
    certs_dir.mkdir(parents=True, exist_ok=True)
    privkey_path = certs_dir / "privkey.pem"
    cert_path = certs_dir / "fullchain.pem"

    if privkey_path.exists() and cert_path.exists():
        print(f"Certificates already exist in {certs_dir}. Skipping generation.")
        return cert_path, privkey_path

    # Generate RSA Private Key
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    # Write private key
    with open(privkey_path, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )

    # Build certificate
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DevForge AI"),
            x509.NameAttribute(NameOID.COMMON_NAME, hostname),
        ]
    )

    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=valid_days))
        .add_extension(
            x509.SubjectAlternativeName(
                [
                    x509.DNSName(hostname),
                    x509.DNSName("devforge.local"),
                    x509.IPAddress(datetime.ip_address("127.0.0.1") if hasattr(datetime, "ip_address") else __import__("ipaddress").ip_address("127.0.0.1")),
                ]
            ),
            critical=False,
        )
        .sign(private_key, hashes.SHA256())
    )

    with open(cert_path, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))

    print(f"✓ Generated self-signed TLS certificate:\n  Cert: {cert_path}\n  Key:  {privkey_path}")
    return cert_path, privkey_path


if __name__ == "__main__":
    generate_self_signed_cert()
