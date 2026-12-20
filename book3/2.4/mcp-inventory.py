#!/usr/bin/env python3
"""mcp-inventory.py: list every MCP server each AI client on this machine can load.

Agents for Your Hand-Me-Down Lab, section 2.4. Prints one line per server: tier, client,
server name, transport, command or URL, and the NAMES of environment variables.
It never prints a value. Token-looking strings in commands and URLs are masked.

  python3 mcp-inventory.py                 # print the table
  python3 mcp-inventory.py --json          # machine-readable
  python3 mcp-inventory.py --sanitize DIR  # also write copies with env values replaced by <set>

Tiers: 1 desktop app, 2 Claude Code, 3 other agent apps, 4 account connectors (not on disk).
Standard library only. Python 3.11+ (tomllib).
"""
import argparse, json, re, sys, tomllib
from pathlib import Path

HOME = Path.home()
MAC = sys.platform == "darwin"
DESKTOP = (HOME / "Library/Application Support/Claude/claude_desktop_config.json") if MAC \
    else (HOME / ".config/Claude/claude_desktop_config.json")

# (tier, client, path, format). Add your own clients here.
SOURCES = [
    (1, "claude-desktop", DESKTOP, "json"),
    (2, "claude-code", HOME / ".claude.json", "claude-code"),
    (2, "claude-code", Path.cwd() / ".mcp.json", "json"),
    (3, "gemini", HOME / ".gemini/settings.json", "json"),
    (3, "codex", HOME / ".codex/config.toml", "toml"),
    (3, "cursor", HOME / ".cursor/mcp.json", "json"),
]

# Each pattern keeps an optional prefix group named "keep" and masks the rest.
TOKEN_PATTERNS = [
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),        # JWT
    re.compile(r"\b(?:sk|pk|ghp|gho|ghs|xox[abpr]|glpat|AKIA)[-_A-Za-z0-9]{12,}"),      # vendor keys
    re.compile(r"(?i)(?P<keep>(?:token|key|secret|password|passwd|auth)=)[^&\s]+"),     # ?token=...
    re.compile(r"(?i)(?P<keep>bearer\s+)[A-Za-z0-9._~+/=-]{12,}"),                      # Bearer ...
    re.compile(r"(?P<keep>https?://[^/\s:@]+:)[^@\s]+(?=@)"),                           # user:pass@
]

def mask(text: str) -> str:
    for p in TOKEN_PATTERNS:
        text = p.sub(lambda m: (m.groupdict().get("keep") or "") + "<masked>", text)
    return text

def load(path: Path, fmt: str):
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if fmt == "toml":
        return tomllib.loads(raw.decode())
    return json.loads(raw or b"{}")

def servers_from(data, fmt):
    """Yield (scope, name, spec) for each server in a loaded config."""
    if data is None:
        return
    if fmt == "toml":
        for name, spec in (data.get("mcp_servers") or {}).items():
            yield "", name, spec
        return
    for name, spec in (data.get("mcpServers") or {}).items():
        yield "", name, spec
    if fmt == "claude-code":
        for proj, pdata in (data.get("projects") or {}).items():
            for name, spec in ((pdata or {}).get("mcpServers") or {}).items():
                yield proj, name, spec

def describe(spec: dict):
    url = spec.get("url") or spec.get("httpUrl") or spec.get("serverUrl")
    if url:
        kind = spec.get("type") or "http"
        runs = mask(url)
    else:
        kind = spec.get("type") or "stdio"
        cmd = [str(spec.get("command", ""))] + [str(a) for a in spec.get("args", [])]
        runs = mask(" ".join(c for c in cmd if c)).replace(str(HOME), "~")
    env = sorted((spec.get("env") or {}).keys())
    headers = sorted((spec.get("headers") or {}).keys())
    return kind, runs, env, headers

def sanitize(data, fmt):
    def scrub(spec):
        spec = dict(spec)
        for k in ("env", "headers"):
            if isinstance(spec.get(k), dict):
                spec[k] = {n: "<set>" for n in spec[k]}
        if "args" in spec:
            spec["args"] = [mask(str(a)) for a in spec["args"]]
        for k in ("url", "httpUrl", "serverUrl"):
            if k in spec:
                spec[k] = mask(spec[k])
        return spec
    if fmt == "toml":
        return {"mcp_servers": {n: scrub(s) for n, s in (data.get("mcp_servers") or {}).items()}}
    out = {"mcpServers": {n: scrub(s) for n, s in (data.get("mcpServers") or {}).items()}}
    if fmt == "claude-code":
        out["projects"] = {p: {"mcpServers": {n: scrub(s) for n, s in ((d or {}).get("mcpServers") or {}).items()}}
                           for p, d in (data.get("projects") or {}).items() if (d or {}).get("mcpServers")}
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sanitize", metavar="DIR")
    a = ap.parse_args()
    rows, errors = [], []
    for tier, client, path, fmt in SOURCES:
        try:
            data = load(path, fmt)
        except Exception as e:
            errors.append(f"{path}: could not parse ({e.__class__.__name__})")
            continue
        if data is None:
            continue
        for scope, name, spec in servers_from(data, fmt):
            kind, runs, env, headers = describe(spec or {})
            rows.append(dict(tier=tier, client=client, file=str(path).replace(str(HOME), "~"),
                             scope=scope.replace(str(HOME), "~"), server=name, type=kind,
                             runs=runs, env=env, headers=headers))
        if a.sanitize:
            out = Path(a.sanitize); out.mkdir(parents=True, exist_ok=True)
            dest = out / f"{client}--{path.name}.sanitized.json"
            dest.write_text(json.dumps(sanitize(data, fmt), indent=2, sort_keys=True) + "\n")
    if a.json:
        print(json.dumps({"servers": rows, "errors": errors}, indent=2))
        return
    print(f"{'TIER':<5} {'CLIENT':<15} {'SERVER':<22} {'TYPE':<6} RUNS")
    for r in rows:
        extra = ""
        if r["env"]:
            extra += "   env: " + ", ".join(r["env"])
        if r["headers"]:
            extra += "   headers: " + ", ".join(r["headers"])
        scope = f" [{r['scope']}]" if r["scope"] else ""
        print(f"{r['tier']:<5} {r['client']:<15} {r['server'][:22]:<22} {r['type']:<6} {r['runs']}{extra}{scope}")
    print(f"{4:<5} {'(account)':<15} {'—':<22} {'—':<6} not on disk: list them in the client")
    for e in errors:
        print("WARN", e, file=sys.stderr)

if __name__ == "__main__":
    main()
