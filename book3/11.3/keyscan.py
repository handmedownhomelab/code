#!/usr/bin/env python3
"""keyscan.py: find secrets where AI agents can read them, without ever printing one.

Agents for Your Hand-Me-Down Lab, section 11.3. Walks MCP configs, agent settings, .env files,
transcripts, shell history and any extra folders you name, and reports each hit as:
file, line, kind, file permissions, and a fingerprint (first 12 hex characters of
the value's SHA-256). Never the value. The same fingerprint in several files means
the same secret in several places.

  python3 keyscan.py                    # default locations
  python3 keyscan.py ~/wiki ~/projects  # plus extra folders
  python3 keyscan.py --json             # machine-readable
  python3 keyscan.py --no-entropy       # only known shapes and suspicious names

Exit 0 if nothing found, 1 if anything was found. Standard library only.
"""
import argparse, hashlib, json, math, os, re, stat, sys
from pathlib import Path

HOME = Path.home()
DEFAULT_PATHS = [
    HOME / "Library/Application Support/Claude/claude_desktop_config.json",
    HOME / ".config/Claude/claude_desktop_config.json",
    HOME / ".claude.json", HOME / ".claude/settings.json", HOME / ".claude/settings.local.json",
    HOME / ".claude/projects",            # Claude Code transcripts
    HOME / ".gemini", HOME / ".codex", HOME / ".cursor",
    HOME / ".bash_history", HOME / ".zsh_history", HOME / ".local/share/fish/fish_history",
    HOME / ".env", HOME / ".config",
]
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "Cache", "Caches", "GPUCache",
             "Code Cache", "IndexedDB", "Local Storage", "blob_storage"}
MAX_BYTES = 20_000_000
TEXT_SUFFIX_SKIP = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".zip", ".gz", ".sqlite", ".db",
                    ".woff", ".woff2", ".ttf", ".mp4", ".mov", ".heic", ".dylib", ".so", ".bin"}

SHAPES = [
    ("jwt (e.g. Home Assistant token)", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("private key", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai-style key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("aws access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("password in url", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:([^@\s/]{4,})@")),
]
NAME_RE = re.compile(r"""(?ix)["']?([A-Z0-9_.-]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API[_-]?KEY|PRIVATE[_-]?KEY|AUTH)[A-Z0-9_.-]*)["']?
                         \s*[:=]\s*["']?([^"'\s,}]{6,})""")
ENTROPY_RE = re.compile(r"[A-Za-z0-9+/=_-]{32,}")
PLACEHOLDERS = re.compile(r"(?i)^(<.*>|\$\{?\w+\}?|x+|\*+|changeme|example|your[_-].*|none|null|true|false|set|bearer|basic|token|redacted.*|\[.*\])$")

def fingerprint(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()[:12]

def entropy(s: str) -> float:
    counts = {c: s.count(c) for c in set(s)}
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())

def perms(p: Path) -> str:
    m = p.stat().st_mode
    flag = " (readable by others!)" if m & (stat.S_IRGRP | stat.S_IROTH) else ""
    return stat.filemode(m) + flag

def scan_line(line: str, use_entropy: bool):
    hits, seen = [], set()
    for kind, rx in SHAPES:
        for m in rx.finditer(line):
            v = m.group(1) if m.groups() else m.group(0)
            hits.append((kind, v)); seen.add(v)
    for m in NAME_RE.finditer(line):
        name, v = m.group(1), m.group(2)
        if v in seen or PLACEHOLDERS.match(v) or any(v in s for s in seen):
            continue
        hits.append((f"value of {name}", v)); seen.add(v)
    if use_entropy:
        for m in ENTROPY_RE.finditer(line):
            v = m.group(0)
            if any(v in s or s in v for s in seen) or v.startswith(("http", "/")):
                continue
            if entropy(v) >= 4.3 and not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", v):  # skip git/sha hashes
                hits.append(("high-entropy string", v)); seen.add(v)
    return hits

def files_under(p: Path):
    if p.is_file():
        yield p
    elif p.is_dir():
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                yield Path(root) / f

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-entropy", action="store_true")
    a = ap.parse_args()
    targets = [p for p in DEFAULT_PATHS if p.exists()] + [p.expanduser() for p in a.paths]
    findings, scanned = [], 0
    done = set()   # real paths already scanned: ~/.config and a file inside it overlap
    for t in targets:
        for f in files_under(t):
            try:
                rp = f.resolve()
                if rp in done:
                    continue
                done.add(rp)
                if f.suffix.lower() in TEXT_SUFFIX_SKIP or f.is_symlink() or f.stat().st_size > MAX_BYTES:
                    continue
                with f.open("r", errors="replace") as fh:
                    scanned += 1
                    for n, line in enumerate(fh, 1):
                        for kind, v in scan_line(line, not a.no_entropy):
                            findings.append({"file": str(f).replace(str(HOME), "~"), "line": n, "kind": kind,
                                             "perms": perms(f), "fingerprint": fingerprint(v)})
            except (OSError, UnicodeError):
                continue
    if a.json:
        print(json.dumps({"scanned_files": scanned, "findings": findings}, indent=2))
    else:
        for h in findings:
            print(f"{h['file']}:{h['line']}  {h['kind']}  fp={h['fingerprint']}  {h['perms']}")
        by_fp = {}
        for h in findings:
            by_fp.setdefault(h["fingerprint"], set()).add(h["file"])
        multi = {fp: fs for fp, fs in by_fp.items() if len(fs) > 1}
        print(f"\n{scanned} files scanned, {len(findings)} possible secrets, {len(by_fp)} distinct.")
        for fp, fs in multi.items():
            print(f"  fp={fp} appears in {len(fs)} files: {', '.join(sorted(fs))}")
        if findings:
            print("For each: should this file hold a secret at all? Is it readable by others? Could it move behind a broker (11.2)?")
    return 1 if findings else 0

if __name__ == "__main__":
    sys.exit(main())
