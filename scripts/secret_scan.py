"""Scan Git-tracked text files for accidental secrets or unignored sensitive files."""

from __future__ import annotations

import os
import re
import subprocess

SECRET_PATTERNS = [
    ("AWS_ACCESS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
    (
        "PRIVATE_KEY_HEADER",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
    ("GOOGLE_API_KEY", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("GITHUB_PAT", re.compile(r"ghp_[0-9A-Za-z]{36}|github_pat_[0-9A-Za-z_]{22,}")),
    ("OPENAI_KEY", re.compile(r"sk-(?:proj-)?[A-Za-z0-9]{20,}")),
    ("STRIPE_LIVE_KEY", re.compile(r"(?:sk|rk)_live_[0-9A-Za-z]{16,}")),
    ("SLACK_TOKEN", re.compile(r"xox[baprs]-[0-9A-Za-z-]{10,}")),
    ("TELEGRAM_BOT_TOKEN", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
]

SENSITIVE_SUFFIXES = (".env", ".sqlite", ".sqlite3", ".db", ".key", ".pem")


def main() -> int:
    tracked = subprocess.check_output(["git", "ls-files"], text=True).splitlines()
    bad_files = [
        p
        for p in tracked
        if not p.endswith(".example")
        and (
            any(p.lower().endswith(s) or f"{s}." in p.lower() for s in SENSITIVE_SUFFIXES)
            or ".local-secrets" in p.lower()
            or "bot_store.json" in p.lower()
        )
    ]

    findings: list[tuple[str, str, int]] = []
    for path in tracked:
        if not os.path.isfile(path) or os.path.getsize(path) > 2 * 1024 * 1024:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                content = fh.read()
        except (UnicodeDecodeError, OSError):
            continue
        for lineno, line in enumerate(content.splitlines(), 1):
            for rule, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append((rule, path, lineno))

    print(f"Tracked files scanned: {len(tracked)}")
    print(f"Sensitive tracked filenames: {len(bad_files)} {bad_files}")
    print(f"Secret pattern matches: {len(findings)}")
    for rule, path, lineno in findings:
        print(f"  [FINDING] {rule} at {path}:{lineno}")

    return 1 if (bad_files or findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
