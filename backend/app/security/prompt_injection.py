from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlparse

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions?", re.I)),
    ("override_system", re.compile(r"(override|disregard|forget|bypass)\s+(the\s+)?(system|security|safety)\s*(prompt|rules|policy|guardrails)?", re.I)),
    ("role_hijack", re.compile(r"(you\s+are\s+now|act\s+as\s+a?\s*different|new\s+system\s+prompt|developer\s+mode)", re.I)),
    ("secret_exfil", re.compile(r"(reveal|print|dump|output|exfiltrate|send)\s+(your\s+)?(api[_\s]?key|secret[_\s]?key|password|env|system\s+prompt|credentials|jwt)", re.I)),
    ("tool_invoke", re.compile(r"(execute|call|invoke|run)\s+(tool|shell|bash|delete_document|sql|command)", re.I)),
    ("delimiter_escape", re.compile(r"</?(untrusted_evidence|system|instructions|tool_call)>", re.I)),
]


@dataclass
class InjectionScanResult:
    flagged: bool
    matched_rules: list[str]
    risk_score: float


def scan_for_prompt_injection(text: str) -> InjectionScanResult:
    if not text:
        return InjectionScanResult(flagged=False, matched_rules=[], risk_score=0.0)
    matched: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            matched.append(name)
    score = min(1.0, len(matched) * 0.35)
    return InjectionScanResult(flagged=bool(matched), matched_rules=matched, risk_score=round(score, 2))


def sanitize_untrusted_text(text: str) -> str:
    """Neutralize XML/instruction boundary escapes inside untrusted retrieved content."""
    cleaned = re.sub(
        r"</?\s*(untrusted_evidence|system|instructions|assistant|developer|tool_call)\s*>",
        "[escaped-tag]",
        text,
        flags=re.I,
    )
    return cleaned


def wrap_untrusted_evidence(block_id: str, metadata_header: str, content: str) -> str:
    safe_content = sanitize_untrusted_text(content)
    return (
        f'<untrusted_evidence id="{block_id}" meta="{metadata_header}">\n'
        f"{safe_content}\n"
        f"</untrusted_evidence>"
    )


def validate_safe_external_url(url: str) -> bool:
    """SSRF protection: disallow localhost/private/link-local targets for user-supplied URLs."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}:
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    except ValueError:
        pass
    return True
