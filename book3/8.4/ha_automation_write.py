#!/usr/bin/env python3
"""ha_automation_write.py: a safe write loop for one Home Assistant automation.

Agents for Your Hand-Me-Down Lab, section 8.4. Read fresh, hash, diff, (dry run stops here),
save a rollback copy, re-check the hash, write, reload, read back, verify, and
print the way back.

  ha_automation_write.py <automation_id> <new_config.json|.yaml>           # dry run: show the diff
  ha_automation_write.py <automation_id> <new_config.json|.yaml> --apply   # write it
  ha_automation_write.py <automation_id> --show                            # print current config + hash

Environment (the token never goes on the command line):
  HA_URL         e.g. http://10.20.3.172:8123
  HA_TOKEN_FILE  path to a file holding a long-lived token (mode 600), or
  HA_TOKEN       the token itself (less good: environments leak; see Chapter 11)
  HA_ROLLBACK_DIR  where rollback copies go (default ~/.ha-rollback)

Honest limit: Home Assistant's REST API has no compare-and-swap. The re-check in
step 5 narrows the stale-write window to milliseconds; it doesn't close it. ha-mcp's
server-side hash check doesn't have this window; prefer it where you can.

Exit codes: 0 ok (or no change), 1 error, 3 stale (changed since read), 4 verify failed.
Standard library only; PyYAML is used for .yaml input if installed.
"""
import argparse, datetime, difflib, hashlib, json, os, sys, urllib.error, urllib.request
from pathlib import Path

def token():
    f = os.environ.get("HA_TOKEN_FILE")
    if f:
        return Path(f).expanduser().read_text().strip()
    t = os.environ.get("HA_TOKEN")
    if not t:
        sys.exit("Set HA_TOKEN_FILE (preferred) or HA_TOKEN.")
    return t

BASE = os.environ.get("HA_URL", "").rstrip("/")

def call(method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + token(),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:300]
        raise SystemExit(f"HTTP {e.code} from {method} {path}: {msg}") from None
    except urllib.error.URLError as e:   # DNS failure, refused, timeout: no traceback, no token
        raise SystemExit(f"Could not reach Home Assistant for {method} {path}: {e.reason}") from None

def canonical(cfg) -> str:
    return json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def sha(cfg) -> str:
    return hashlib.sha256(canonical(cfg).encode()).hexdigest()

def pretty(cfg) -> list[str]:
    return json.dumps(cfg, sort_keys=True, indent=2, ensure_ascii=False).splitlines(keepends=True)

def read_config(aid):
    return call("GET", f"/api/config/automation/config/{aid}")

def automation_count():
    return sum(1 for s in call("GET", "/api/states") if s.get("entity_id", "").startswith("automation."))

def load_new(path: Path):
    text = path.read_text()
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            sys.exit("PyYAML isn't installed; give the new config as JSON instead.")
        return yaml.safe_load(text)
    return json.loads(text)

def field_diffs(want, got, prefix=""):
    """List every field where the read-back differs from what we meant to write."""
    out = []
    if isinstance(want, dict) and isinstance(got, dict):
        for k in sorted(set(want) | set(got)):
            if k not in got:
                out.append(f"{prefix}{k}: missing after write")
            elif k not in want:
                continue   # HA may add defaults; extra keys aren't a failure
            else:
                out += field_diffs(want[k], got[k], f"{prefix}{k}.")
    elif isinstance(want, list) and isinstance(got, list):
        if len(want) != len(got):
            out.append(f"{prefix.rstrip('.')}: list length {len(want)} -> {len(got)}")
        for i, (w, g) in enumerate(zip(want, got, strict=False)):
            out += field_diffs(w, g, f"{prefix}{i}.")
    elif want != got:
        out.append(f"{prefix.rstrip('.')}: wanted {want!r}, got {got!r}")
    return out

def removed_but_present(old, want, got, prefix=""):
    """Fields the change removes (in old, not in want) that are still there after the
    write. field_diffs skips extra keys, because HA adds defaults; this catches the
    case that matters, e.g. a rollback that should take a field away."""
    out = []
    if isinstance(old, dict) and isinstance(want, dict) and isinstance(got, dict):
        for k in old:
            if k not in want and k in got:
                out.append(f"{prefix}{k}: should have been removed, still present")
            elif k in want and k in got:
                out += removed_but_present(old[k], want[k], got[k], f"{prefix}{k}.")
    elif isinstance(old, list) and isinstance(want, list) and isinstance(got, list):
        for i, (o, w, g) in enumerate(zip(old, want, got, strict=False)):
            out += removed_but_present(o, w, g, f"{prefix}{i}.")
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 allow_abbrev=False)  # "--app" must not mean --apply
    ap.add_argument("automation_id")
    ap.add_argument("new_config", nargs="?")
    ap.add_argument("--apply", action="store_true", help="actually write (default is a dry run)")
    ap.add_argument("--show", action="store_true", help="print the current config and its hash")
    a = ap.parse_args()
    if not BASE:
        sys.exit("Set HA_URL.")
    aid = a.automation_id

    # 1. fresh read + hash
    current = read_config(aid)
    h0 = sha(current)
    if a.show or not a.new_config:
        print("".join(pretty(current)) + f"\nsha256: {h0}")
        return 0
    new = load_new(Path(a.new_config))
    if not isinstance(new, dict):
        sys.exit("The new config must be one automation (a mapping).")
    new.setdefault("id", current.get("id", aid))
    if str(new["id"]) != str(current.get("id", aid)):
        sys.exit(f"Refusing: new config has id {new['id']!r}, but you're writing automation {aid!r}.")

    # 2. diff
    diff = list(difflib.unified_diff(pretty(current), pretty(new), f"current ({h0[:12]})", "proposed"))
    if not diff:
        print("No change: the proposed config is identical to the current one.")
        return 0
    sys.stdout.write("".join(diff))

    # 3. dry run stops here
    if not a.apply:
        print(f"\nDry run. Nothing written. Re-run with --apply to write (current sha256 {h0[:12]}).")
        return 0

    count0 = automation_count()
    # 4. rollback copy
    rb_dir = Path(os.environ.get("HA_ROLLBACK_DIR", "~/.ha-rollback")).expanduser()
    rb_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    rb = rb_dir / f"automation-{aid}-{stamp}-{h0[:12]}.json"
    rb.write_text(json.dumps(current, indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    # 5. re-check the hash right before writing
    h1 = sha(read_config(aid))
    if h1 != h0:
        print(f"\nSTALE: automation {aid} changed since it was read ({h0[:12]} -> {h1[:12]}). "
              "Nothing written. Read it again and redo the change.", file=sys.stderr)
        return 3

    # 6. write + reload
    call("POST", f"/api/config/automation/config/{aid}", new)
    call("POST", "/api/services/automation/reload", {})

    # 7. read back and verify
    got = read_config(aid)
    problems = field_diffs(new, got) + removed_but_present(current, new, got)
    if str(got.get("id")) != str(new["id"]):
        problems.append(f"id: wanted {new['id']!r}, got {got.get('id')!r}")
    if got.get("alias") != new.get("alias", current.get("alias")):
        problems.append(f"alias: wanted {new.get('alias')!r}, got {got.get('alias')!r}")
    count1 = automation_count()
    if count1 != count0:
        problems.append(f"automation count changed: {count0} -> {count1}")

    # 8. the way back
    back = f"{sys.argv[0]} {aid} {rb} --apply"
    if problems:
        print("\nVERIFY FAILED after write:", *problems, sep="\n  ", file=sys.stderr)
        print(f"\nTo roll back:\n  {back}", file=sys.stderr)
        return 4
    print(f"\nWritten and read back: {len(new)} top-level fields match; "
          f"{count1} automations before and after; id {got.get('id')!r}, alias {got.get('alias')!r}.")
    print(f"New sha256 {sha(got)[:12]}. Previous version saved to {rb}")
    print(f"To roll back:\n  {back}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
