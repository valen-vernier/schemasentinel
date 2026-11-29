"""Scan every blob in git history for secrets using the repository gitleaks rules."""

from __future__ import annotations

import math
import re
import subprocess
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / ".gitleaks.toml"
MAX_BLOB_BYTES = 1_000_000


@dataclass(frozen=True)
class Rule:
    """A compiled secret detection rule loaded from .gitleaks.toml."""

    rule_id: str
    description: str
    pattern: re.Pattern[str]
    secret_group: int
    entropy: float
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class Allowlist:
    """Path and secret-value exclusions loaded from .gitleaks.toml."""

    description: str
    paths: tuple[re.Pattern[str], ...]
    regexes: tuple[re.Pattern[str], ...]


@dataclass(frozen=True)
class Finding:
    """A secret-like match in a historical blob."""

    commit: str
    path: str
    line: int
    rule_id: str
    description: str


def git_bytes(*args: str) -> bytes:
    """Run a git command in the repository and return its raw stdout."""
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return result.stdout


def git_text(*args: str) -> str:
    """Run a git command in the repository and decode its stdout."""
    return git_bytes(*args).decode("utf-8", errors="replace")


def shannon_entropy(value: str) -> float:
    """Return the Shannon entropy in bits per character for a value."""
    counts = Counter(value)
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def load_config() -> tuple[list[Rule], list[Allowlist]]:
    """Load detection rules and allowlists from the shared gitleaks config."""
    with CONFIG_PATH.open("rb") as handle:
        config = tomllib.load(handle)

    rules: list[Rule] = []
    for raw in config.get("rules", []):
        rules.append(
            Rule(
                rule_id=str(raw["id"]),
                description=str(raw.get("description", raw["id"])),
                pattern=re.compile(str(raw["regex"])),
                secret_group=int(raw.get("secretGroup", 0)),
                entropy=float(raw.get("entropy", 0)),
                keywords=tuple(str(keyword).lower() for keyword in raw.get("keywords", [])),
            )
        )

    raw_global = config.get("allowlist", {})
    blocks = [raw_global] if isinstance(raw_global, dict) else list(raw_global)
    blocks.extend(config.get("allowlists", []))
    allowlists: list[Allowlist] = []
    for raw in blocks:
        allowlists.append(
            Allowlist(
                description=str(raw.get("description", "")),
                paths=tuple(re.compile(str(item)) for item in raw.get("paths", [])),
                regexes=tuple(re.compile(str(item)) for item in raw.get("regexes", [])),
            )
        )
    return rules, allowlists


def collect_history() -> dict[str, tuple[str, set[str]]]:
    """Map each historical blob to its introduction commit and every path it used."""
    commits = git_text("rev-list", "--all", "--reverse").splitlines()
    history: dict[str, tuple[str, set[str]]] = {}
    for commit in commits:
        for entry in git_bytes("ls-tree", "-r", "-z", commit).split(b"\0"):
            if not entry:
                continue
            metadata, raw_path = entry.split(b"\t", 1)
            _mode, kind, raw_oid = metadata.split()
            if kind != b"blob":
                continue
            oid = raw_oid.decode("ascii")
            path = raw_path.decode("utf-8", errors="replace")
            if oid not in history:
                history[oid] = (commit, set())
            history[oid][1].add(path)
    return history


def read_blobs(oids: list[str]) -> dict[str, bytes]:
    """Read blob contents in one git cat-file batch."""
    if not oids:
        return {}
    stdout = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "--batch"],
        input=("\n".join(oids) + "\n").encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout
    blobs: dict[str, bytes] = {}
    offset = 0
    while offset < len(stdout):
        end = stdout.index(b"\n", offset)
        header = stdout[offset:end].decode("ascii").split()
        offset = end + 1
        if len(header) != 3:
            continue
        oid, kind, raw_size = header
        size = int(raw_size)
        content = stdout[offset : offset + size]
        offset += size + 1
        if kind == "blob":
            blobs[oid] = content
    return blobs


def path_is_allowlisted(path: str, allowlists: list[Allowlist]) -> bool:
    """Return True when a path is explicitly allowlisted."""
    return any(pattern.search(path) for item in allowlists for pattern in item.paths)


def secret_is_allowlisted(secret: str, allowlists: list[Allowlist]) -> bool:
    """Return True when a matched value is a documented placeholder."""
    return any(pattern.search(secret) for item in allowlists for pattern in item.regexes)


def scan() -> list[Finding]:
    """Scan all historical blobs and return de-duplicated findings."""
    rules, allowlists = load_config()
    history = collect_history()
    blobs = read_blobs(list(history))
    findings: list[Finding] = []
    seen: set[tuple[str, str, int, str]] = set()

    for oid, (commit, paths) in history.items():
        content = blobs.get(oid)
        if content is None or b"\0" in content or len(content) > MAX_BLOB_BYTES:
            continue
        reportable = sorted(path for path in paths if not path_is_allowlisted(path, allowlists))
        if not reportable:
            continue
        path = reportable[0]
        text = content.decode("utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), 1):
            lowered = line.lower()
            for rule in rules:
                if rule.keywords and not any(keyword in lowered for keyword in rule.keywords):
                    continue
                for match in rule.pattern.finditer(line):
                    secret = match.group(rule.secret_group) if rule.secret_group else match.group(0)
                    if rule.entropy and shannon_entropy(secret) < rule.entropy:
                        continue
                    if secret_is_allowlisted(secret, allowlists):
                        continue
                    key = (rule.rule_id, path, line_number, secret)
                    if key in seen:
                        continue
                    seen.add(key)
                    findings.append(
                        Finding(commit, path, line_number, rule.rule_id, rule.description)
                    )
    return sorted(findings, key=lambda finding: (finding.path, finding.line, finding.rule_id))


def main() -> int:
    """Print findings without secret values and return a CI-friendly exit code."""
    findings = scan()
    if not findings:
        print("No secrets found in full git history.")
        return 0
    print(f"Found {len(findings)} potential secret(s) in full git history:")
    for finding in findings:
        print(
            f"{finding.commit[:12]} {finding.path}:{finding.line} "
            f"[{finding.rule_id}] {finding.description} secret=<redacted>"
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
