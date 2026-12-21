"""Deterministic local-only email text features for baseline models and rules."""

from __future__ import annotations

import re

EMAIL_FEATURES = ["char_count", "word_count", "url_count", "ip_url_count", "email_address_count", "digit_ratio", "uppercase_ratio", "exclamation_count", "html_tag_count", "html_form_count", "hidden_input_count", "password_terms", "urgency_terms", "credential_terms", "attachment_terms", "shortener_count"]

URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"']+")
IP_URL_RE = re.compile(r"(?i)(?:https?://)?(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?/")
SHORTENER_RE = re.compile(r"(?i)\b(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|ow\.ly|is\.gd|cutt\.ly|rb\.gy)\b")
TERM_GROUPS = {
    "password_terms": ("password", "passcode", "one-time code", "otp"),
    "urgency_terms": ("urgent", "immediately", "within 24 hours", "account suspended", "final warning", "act now"),
    "credential_terms": ("verify your account", "login", "sign in", "bank details", "security code"),
    "attachment_terms": ("attachment", "attached file", ".zip", ".exe", ".html"),
}


def extract_email_features(text: str) -> dict[str, float]:
    if not isinstance(text, str) or not text.strip(): raise ValueError("email text must be a non-empty string")
    letters = sum(character.isalpha() for character in text)
    uppercase = sum(character.isupper() for character in text)
    digits = sum(character.isdigit() for character in text)
    words = re.findall(r"\b\w+\b", text)
    lowered = text.lower()
    output = {"char_count": len(text), "word_count": len(words), "url_count": len(URL_RE.findall(text)), "ip_url_count": len(IP_URL_RE.findall(text)), "email_address_count": len(re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)), "digit_ratio": digits / max(1, len(text)), "uppercase_ratio": uppercase / max(1, letters), "exclamation_count": text.count("!"), "html_tag_count": len(re.findall(r"<\s*/?\s*[A-Za-z][^>]*>", text)), "html_form_count": len(re.findall(r"(?i)<form\b", text)), "hidden_input_count": len(re.findall(r"(?i)<input[^>]+type\s*=\s*['\"]?hidden", text)), "shortener_count": len(SHORTENER_RE.findall(text))}
    for name, terms in TERM_GROUPS.items(): output[name] = sum(lowered.count(term) for term in terms)
    return output
