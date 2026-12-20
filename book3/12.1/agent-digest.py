#!/usr/bin/env python3
"""agent-digest.py: a daily "what did my agents do" digest (Agents for Your Hand-Me-Down Lab, 12.1).

Reads, for the last N hours:
  - far-end guard logs (5.1): CALL / REJECT / RAW-EXEC lines, per host
  - the PreToolUse hook log (6.3): BLOCK / WARN lines
  - optionally Suricata eve.json flow records, for new destinations from agent machines
  - optionally a memory folder's git history (12.5)
and prints a short plain-text digest, silent about nothing: every section says
"none" rather than disappearing, and a missing input is reported as missing.

  agent-digest.py --guard ids=/var/tmp/guard-ids.log --guard lmstudio=/var/tmp/guard-lms.log \
                  --hook-log ~/.claude/pretool-guard.log \
                  --eve /var/log/suricata/eve.json --agent-host 10.20.0.65 --state ~/.agent-digest \
                  --memory ~/.claude/memory --hours 24 [--mail you@example.invalid]

Getting guard logs: with the Chapter 4 server's key, `tail_log /home/tom/.mcp-guard.log 5000`
is an allowed verb, so a cron job can fetch each host's log over SSH before this runs.
New destinations: the state folder keeps one file per agent host, every destination
seen with the date first seen; seed it with expected.txt so day one shows only surprises.
Standard library only.
"""
import argparse, collections, datetime as dt, gzip, json, re, subprocess
from pathlib import Path

def since(hours):
    return dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)

def parse_ts(s):
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return t if t.tzinfo else t.astimezone()
    except ValueError:
        return None

def read_lines(path):
    p = Path(path).expanduser()
    if not p.exists():
        return None
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rt", errors="replace") as f:
        return f.readlines()

def guard_section(specs, cutoff):
    out = ["GUARD (far end)"]
    for spec in specs:
        host, _, path = spec.partition("=")
        lines = read_lines(path)
        if lines is None:
            out.append(f"  {host}: LOG MISSING ({path}) - find out why before trusting the rest"); continue
        calls, rejects, raws, keys = 0, [], [], collections.Counter()
        for l in lines:
            parts = l.rstrip("\n").split(" ", 3)
            if len(parts) < 3 or not (t := parse_ts(parts[0])) or t < cutoff:
                continue
            keys[parts[1]] += 1
            rest = parts[2] + (" " + parts[3] if len(parts) > 3 else "")
            if rest.startswith("CALL"): calls += 1
            elif rest.startswith("REJECT"): rejects.append(f"{parts[0][11:16]} {rest[7:][:160]}")
            elif rest.startswith("RAW-EXEC"): raws.append(f"{parts[0][11:16]} {rest[9:][:200]}")
        out.append(f"  {host}: {calls} calls, {len(rejects)} refused, {len(raws)} raw"
                   + (f"  (keys: {', '.join(f'{k}={n}' for k, n in keys.items())})" if len(keys) > 1 else ""))
        out += [f"    REFUSED {r}" for r in rejects[:20]] + [f"    RAW     {r}" for r in raws[:20]]
    return out

def hook_section(path, cutoff):
    out = ["HOOK (workstation)"]
    lines = read_lines(path) if path else None
    if lines is None:
        return out + [f"  LOG MISSING ({path})" if path else "  (no hook log given)"]
    blocks, warns = [], []
    for l in lines:
        parts = l.rstrip("\n").split(" ", 2)
        if len(parts) < 3 or not (t := parse_ts(parts[0])) or t < cutoff:
            continue
        (blocks if parts[1] == "BLOCK" else warns if parts[1] == "WARN" else []).append(f"{parts[0][11:16]} {parts[2][:160]}")
    out.append(f"  {len(blocks)} blocks, {len(warns)} warnings (a warning means a check didn't run)")
    out += [f"    BLOCK {b}" for b in blocks[:20]] + [f"    WARN  {w}" for w in warns[:20]]
    return out

def dest_section(eve, hosts, state_dir, cutoff):
    out = ["NEW DESTINATIONS"]
    if not eve:
        return out + ["  (no eve.json given)"]
    lines = read_lines(eve)
    if lines is None:
        return out + [f"  EVE LOG MISSING ({eve})"]
    state = Path(state_dir).expanduser(); state.mkdir(parents=True, exist_ok=True)
    names = {}   # dest ip -> best name seen (tls sni / dns answer)
    seen_today = collections.defaultdict(lambda: collections.Counter())
    up = collections.Counter()
    for l in lines:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        t = parse_ts(e.get("timestamp", ""))
        if not t or t < cutoff:
            continue
        if e.get("event_type") == "tls" and e.get("tls", {}).get("sni"):
            names[e.get("dest_ip")] = e["tls"]["sni"]
        if e.get("event_type") == "dns":
            d = e.get("dns") or {}
            # Suricata 7/8 (DNS log v2/v3): answers in dns.answers[]; v1: top-level rdata.
            for ans in (d.get("answers") or []) + ([d] if d.get("rdata") else []):
                if isinstance(ans, dict) and ans.get("rrname") and ans.get("rdata"):
                    names.setdefault(ans["rdata"], ans["rrname"])
        if e.get("event_type") == "flow" and e.get("src_ip") in hosts:
            dest = e.get("dest_ip")
            seen_today[e["src_ip"]][dest] += 1
            up[(e["src_ip"], dest)] += e.get("flow", {}).get("bytes_toserver", 0)
    today = dt.date.today().isoformat()
    for h in hosts:
        f = state / f"{h}.seen"
        known = {}
        for l in (f.read_text().splitlines() if f.exists() else []):
            if l.strip() and not l.startswith("#"):
                d, _, first = l.partition(" ")
                known[d] = first
        exp = state / "expected.txt"
        for l in (exp.read_text().splitlines() if exp.exists() else []):
            if l.strip() and not l.startswith("#"):
                known.setdefault(l.split()[0], "expected")
        new = []
        for dest, n in seen_today[h].most_common():
            label = names.get(dest, dest)
            if dest in known or label in known:
                continue
            new.append(f"    {h} -> {label} ({dest}), {n} flows, {up[(h, dest)] // 1024} KB up")
            known[label if label != dest else dest] = today
        f.write_text("".join(f"{d} {first}\n" for d, first in sorted(known.items()) if first != "expected"))
        out.append(f"  {h}: {len(seen_today[h])} destinations today, {len(new)} new")
        out += new[:25]
    return out

def memory_section(repo, cutoff):
    out = ["MEMORY CHANGES"]
    if not repo:
        return out + ["  (no memory folder given)"]
    r = subprocess.run(["git", "-C", str(Path(repo).expanduser()), "log", f"--since={cutoff.isoformat()}",
                        "--pretty=format:%h %ad %s", "--date=format:%H:%M", "--stat=72"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return out + [f"  COULD NOT READ ({r.stderr.strip()[:120]})"]
    commits = [l for l in r.stdout.splitlines() if re.match(r"^[0-9a-f]{7,} ", l)]
    out.append(f"  {len(commits)} commits" + ("" if commits else " (none)"))
    out += [f"    {c[:150]}" for c in commits[:20]]
    if commits:
        out.append("  Check: does any change grant permission, change who approves, or skip a check?")
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--guard", action="append", default=[], metavar="HOST=PATH")
    ap.add_argument("--hook-log")
    ap.add_argument("--eve"); ap.add_argument("--agent-host", action="append", default=[])
    ap.add_argument("--state", default="~/.agent-digest")
    ap.add_argument("--memory"); ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--mail", help="send with sendmail to this address instead of printing")
    a = ap.parse_args()
    cutoff = since(a.hours)
    body = [f"Agent digest, last {a.hours:g} h (since {cutoff.astimezone():%Y-%m-%d %H:%M})", ""]
    for sec in (guard_section(a.guard, cutoff), hook_section(a.hook_log, cutoff),
                dest_section(a.eve, a.agent_host, a.state, cutoff), memory_section(a.memory, cutoff)):
        body += sec + [""]
    text = "\n".join(body)
    attention = any(k in text for k in ("REFUSED", "RAW ", "WARN ", "MISSING", "COULD NOT", " -> "))
    subject = f"Agent digest: {'WORTH A LOOK' if attention else 'nothing unusual'}"
    if a.mail:
        msg = f"To: {a.mail}\nSubject: {subject}\nContent-Type: text/plain; charset=utf-8\n\n{text}\n"
        subprocess.run(["/usr/sbin/sendmail", "-t"], input=msg, text=True, check=True)
    else:
        print(subject + "\n\n" + text)

if __name__ == "__main__":
    main()
