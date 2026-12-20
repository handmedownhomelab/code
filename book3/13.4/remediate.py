#!/usr/bin/env python3
"""remediate.py: propose, then apply on yes (Agents for Your Hand-Me-Down Lab, 13.4).

Takes a proposal as JSON, prints it as a readable block, waits for an explicit
"yes" typed by a person, runs the commands through the guarded path, runs the
verify step, and appends proposal + approval + result to a log. If verify fails
it prints the rollback and stops; it never runs the rollback on its own.

The runbook's "## Fix" section (host: and a commands: list, as in 13.3's template) is
read and compared with the proposal. A proposal marked "in" must name the same host
and exactly the same commands, in the same order; anything else is refused and has
to come back as "like", with "differs" saying what changed. For "like", the
runbook's fix is printed beside the proposal so the difference is in front of you.

  remediate.py proposal.json            # interactive: needs a person at a terminal
  remediate.py proposal.json --check    # validate and print only

Proposal:
  {
    "item": "ids: no agent digest this morning",     # the report item it answers
    "runbook": "digest-timer-stopped",               # a file in RUNBOOK_DIR (lowercase, digits, -)
    "bin": "in" | "like",                             # "like": "differs" is required
    "differs": "...",
    "host": "ids",                                    # must be in the ssh_mcp.py HOSTS table
    "commands": ["raw command 1", "..."],             # sent as the guarded raw verb, one per call
    "verify":   ["command", "..."],                   # each must exit 0
    "rollback": ["command", "..."]
  }

Environment: RUNBOOK_DIR (default ~/wiki/runbook), REMEDIATE_LOG (default ~/.remediate.log),
SSH_MCP_HOSTS (same table as 4.2). Commands go over SSH with the MCP key as the
guard's `raw` verb, so the far-end guard logs every one as RAW-EXEC.
"""
import argparse, base64, datetime, json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "4.2"))
try:
    from ssh_mcp import HOSTS, CONNECT_TIMEOUT, KNOWN_HOSTS, STRICT   # one host table for both
except Exception:
    HOSTS = json.loads(Path(os.environ["SSH_MCP_HOSTS"]).expanduser().read_text())
    CONNECT_TIMEOUT, KNOWN_HOSTS, STRICT = 10, "~/.ssh/known_hosts_mcp", "accept-new"

RUNBOOK_DIR = Path(os.environ.get("RUNBOOK_DIR", "~/wiki/runbook")).expanduser()
LOG = Path(os.environ.get("REMEDIATE_LOG", "~/.remediate.log")).expanduser()
REQUIRED = ("item", "runbook", "bin", "host", "commands", "verify", "rollback")
RUNBOOK_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")

def norm(cmd):
    return " ".join(str(cmd).split())

def runbook_fix(path):
    """(host, [commands]) from a runbook's '## Fix' section, or (None, []) if it has none."""
    m = re.search(r"^## Fix\s*$(.*?)(?=^## |\Z)", path.read_text(), re.M | re.S)
    if not m:
        return None, []
    sec = m.group(1)
    host = re.search(r"^\s*host:\s*(\S+)", sec, re.M)
    cmds, inlist = [], False
    for line in sec.splitlines():
        if re.match(r"^\s*commands:\s*$", line):
            inlist = True; continue
        if inlist:
            item = re.match(r"^\s*-\s+(.*\S)\s*$", line)
            if item:
                cmds.append(norm(item.group(1)))
            elif line.strip() and not line.strip().startswith("```"):
                inlist = False
    return (host.group(1) if host else None), cmds

def validate(p):
    if not isinstance(p, dict):
        return ["a proposal must be a JSON object"]
    errs = [f"missing {k}" for k in REQUIRED if k not in p]
    if errs:
        return errs
    if p["bin"] not in ("in", "like"):
        errs.append('bin must be "in" or "like" (not-in-a-runbook items are reported, not proposed)')
    if p["bin"] == "like" and not p.get("differs"):
        errs.append('bin "like" needs "differs": what is different from the runbook')
    rb = str(p["runbook"])
    if not RUNBOOK_NAME.match(rb):
        errs.append(f"runbook name {rb!r} must be lowercase letters, digits and dashes (no paths)")
    else:
        f = (RUNBOOK_DIR / f"{rb}.md").resolve()
        if f.parent != RUNBOOK_DIR.resolve() or not f.is_file():
            errs.append(f"runbook {rb!r} not found in {RUNBOOK_DIR}")
        else:
            fhost, fcmds = runbook_fix(f)
            if not fcmds:
                errs.append(f"runbook {rb!r} has no '## Fix' section with a commands: list")
            elif p.get("bin") == "in":
                if not fhost:
                    errs.append(f"runbook {rb!r} has no host: line in its Fix, so a proposal can't be checked against it")
                elif p.get("host") != fhost:
                    errs.append(f'bin "in" but host {p.get("host")!r} is not the runbook\'s host {fhost!r}: use "like" and say what differs')
                if isinstance(p.get("commands"), list) and [norm(c) for c in p["commands"]] != fcmds:
                    errs.append('bin "in" but the commands are not the runbook\'s Fix commands: use "like" and say what differs')
    if p["host"] not in HOSTS:
        errs.append(f"host {p['host']!r} not in the host table ({', '.join(HOSTS)})")
    for k in ("commands", "verify", "rollback"):
        if not isinstance(p[k], list) or not all(isinstance(c, str) and c.strip() for c in p[k]):
            errs.append(f"{k} must be a list of non-empty commands")
    for k in ("commands", "verify", "rollback"):
        if isinstance(p[k], list) and not p[k]:
            errs.append(f"{k} is empty: a proposal needs at least one" + (" (if there is no undo, say so in the runbook and don't automate it)" if k == "rollback" else ""))
    return errs

def show(p):
    print("=" * 72)
    print(f"ITEM     {p['item']}")
    print(f"RUNBOOK  {p['runbook']}  ({'in the runbook' if p['bin'] == 'in' else 'LIKE the runbook'})")
    if p["bin"] == "like":
        print(f"DIFFERS  {p['differs']}")
        fhost, fcmds = runbook_fix(RUNBOOK_DIR / f"{p['runbook']}.md")
        print(f"RUNBOOK FIX (host {fhost or '?'}):")
        for c in fcmds:
            print(f"   $ {c}")
    print(f"HOST     {p['host']}")
    for label in ("commands", "verify", "rollback"):
        print(label.upper())
        for c in p[label]:
            print(f"   $ {c}")
    print("=" * 72)

def run(host, cmd):
    h = HOSTS[host]
    argv = ["ssh", "-T", "-i", os.path.expanduser(h["key"]), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", f"ConnectTimeout={CONNECT_TIMEOUT}", "-o", f"StrictHostKeyChecking={STRICT}",
            "-o", f"UserKnownHostsFile={os.path.expanduser(KNOWN_HOSTS)}", "-p", str(h.get("port", 22)),
            f"{h['user']}@{h['host']}", "raw " + base64.b64encode(cmd.encode()).decode()]
    r = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr)[-4000:]

def log(entry):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("proposal"); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    p = json.loads(Path(a.proposal).read_text())
    errs = validate(p)
    if errs:   # refuse before showing: a broken proposal is never presented for a yes
        print("NOT VALID:", *errs, sep="\n  "); return 1
    show(p)
    if a.check:
        print("Valid. (--check: nothing run.)"); return 0
    if not sys.stdin.isatty():
        print("Refusing: approval must be typed by a person at a terminal, not piped in."); return 1
    answer = input('Type "yes" to apply, anything else to cancel: ').strip()
    entry = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "proposal": p,
             "approved": answer == "yes", "user": os.environ.get("USER", "?")}
    if answer != "yes":
        print("Cancelled. Nothing run."); log(entry); return 0
    results = []
    for c in p["commands"]:
        rc, out = run(p["host"], c)
        results.append({"cmd": c, "rc": rc, "out": out}); print(f"$ {c}\n{out}[exit {rc}]")
        if rc != 0:
            break
    ok_cmds = all(r["rc"] == 0 for r in results) and len(results) == len(p["commands"])
    verify = []
    if ok_cmds:
        for c in p["verify"]:
            rc, out = run(p["host"], c)
            verify.append({"cmd": c, "rc": rc, "out": out}); print(f"verify $ {c}\n{out}[exit {rc}]")
    ok = ok_cmds and all(v["rc"] == 0 for v in verify)
    entry.update(results=results, verify=verify, ok=ok); log(entry)
    if ok:
        print("\nApplied and verified. Logged to", LOG); return 0
    print("\nFAILED (a command or verify step did not exit 0). Nothing else was run.")
    print("Rollback, for you to decide on:")
    for c in p["rollback"]:
        print(f"   $ {c}")
    return 4

if __name__ == "__main__":
    sys.exit(main())
