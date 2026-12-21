"""Shared URL normalization and deterministic, offline-only indicators."""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlparse

SHORTENERS = frozenset({"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "buff.ly", "cutt.ly", "rb.gy"})
SUSPICIOUS_TLDS = frozenset({"zip", "mov", "top", "xyz", "click", "work", "gq", "tk"})
BRANDS = ("microsoft", "google", "apple", "amazon", "paypal", "facebook", "netflix", "whatsapp", "instagram")


def normalize_url(value: str):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("URL must be a non-empty string")
    raw = value.strip()
    candidate = raw if re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I) else "http://" + raw
    parsed = urlparse(candidate)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("only valid HTTP(S) URLs are supported")
    try:
        host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        port = parsed.port
    except (UnicodeError, ValueError) as exc:
        raise ValueError("invalid URL host or port") from exc
    netloc = host + (f":{port}" if port else "")
    return raw, parsed._replace(netloc=netloc), host


def analyze_url_rules(value: str) -> dict:
    raw, parsed, host = normalize_url(value)
    findings = []
    def add(rule_id, message, evidence=None, severity="medium"):
        findings.append({"rule_id": rule_id, "severity": severity, "message": message, "evidence": evidence or {}})
    if len(raw) > 200: add("url.long", "URL is unusually long", {"length": len(raw)}, "low")
    try:
        ipaddress.ip_address(host)
        add("url.ip_host", "URL uses an IP address as its host", {"host": host}, "high")
    except ValueError:
        pass
    if "xn--" in host: add("url.punycode", "Host contains punycode labels", {"host": host}, "high")
    labels = host.split(".")
    if len(labels) > 4: add("url.deep_subdomains", "Host has many subdomain labels", {"count": len(labels) - 2}, "medium")
    tld = labels[-1] if labels else ""
    if tld in SUSPICIOUS_TLDS: add("url.suspicious_tld", "Host uses a higher-risk TLD indicator", {"tld": tld}, "low")
    if host in SHORTENERS: add("url.shortener", "URL uses a known shortening service", {"host": host}, "medium")
    lowered = host.replace("-", "")
    for brand in BRANDS:
        if brand in lowered and not (lowered == brand or lowered.startswith(brand + ".")):
            add("url.brand_like_host", "Host contains a brand name in a non-canonical form", {"brand_indicator": brand, "host": host}, "high")
            break
    if re.search(r"%[0-9a-f]{2}|0x[0-9a-f]+|\\u[0-9a-f]{4}", raw, re.I): add("url.obfuscation", "URL contains encoded or obfuscated sequences", {}, "medium")
    if parsed.username is not None or parsed.password is not None: add("url.userinfo", "URL embeds user information before the host", {}, "high")
    if len(re.findall(r"\d", raw)) / max(1, len(raw)) > .25: add("url.digit_heavy", "URL has an unusually high digit ratio", {}, "low")
    return {"input": raw, "normalized_url": parsed.geturl(), "host": host, "findings": findings}
