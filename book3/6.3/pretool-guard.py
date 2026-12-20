#!/usr/bin/env python3
"""pretool-guard.py: a Claude Code PreToolUse hook that enforces three rules.

Agents for Your Hand-Me-Down Lab, section 6.3. Register in ~/.claude/settings.json:

  "hooks": { "PreToolUse": [ { "matcher": "*", "hooks": [
      { "type": "command", "command": "~/.claude/hooks/pretool-guard.py" } ] } ] }

Rules (edit the settings below to make them yours):
  1. Edits and writes inside a LOCKED_DIRS folder need this session's lock:
     a file <folder>/.agent-lock whose first line is the session id.
  2. `git commit` in a LOG_REPOS repository needs log.md (at the repo's top) among the
     changes, and, if the repo is also in LOCKED_DIRS, this session's lock.
  3. Never `sudo -n` / `sudo --non-interactive`: hand the human a command instead.

Exit codes (Claude Code's contract): 0 allow; 2 block, and stderr goes to the model
as the reason; any other non-zero is a non-blocking warning shown to the user.

Never silent: if a check can't run, the hook says so (WARN in the log, a warning
on stderr, exit 1) instead of quietly allowing. Set FAIL_CLOSED = True to block instead.

Known limits, written down on purpose:
  - An edit made by a shell command (sed -i, echo >) is not seen as an edit;
    rule 2 catches it at commit time for LOG_REPOS.
  - Content copied out of a protected folder first can't be traced by path.
  - Rule 2 follows `cd`/`pushd` within one command line; a `cd` it can't follow
    ($VAR, `cd -`, `popd`) before a git command gets a warning, not a silent allow.
    A `cd` in an earlier, separate Bash call is covered because Claude Code sends
    the session's current directory as `cwd`.
"""
import datetime, json, os, re, shlex, subprocess, sys
from pathlib import Path

# ---- settings ---------------------------------------------------------------
LOCKED_DIRS = [Path("~/wiki").expanduser()]
LOG_REPOS = [Path("~/wiki").expanduser()]
LOG_FILE = Path("~/.claude/pretool-guard.log").expanduser()
FAIL_CLOSED = False
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
EDIT_TOOL_SUFFIXES = ("__write_file", "__edit_file", "__create_directory", "__move_file", "__append_file")
# -----------------------------------------------------------------------------

def log(kind, msg):
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a") as f:
            f.write(f"{datetime.datetime.now().isoformat(timespec='seconds')} {kind} {msg}\n")
    except OSError:
        pass

def block(msg):
    log("BLOCK", msg.splitlines()[0])
    print(f"BLOCKED by pretool-guard: {msg}", file=sys.stderr)
    sys.exit(2)

def cannot_check(msg):
    log("WARN", msg)
    print(f"pretool-guard could not check this call: {msg}", file=sys.stderr)
    sys.exit(2 if FAIL_CLOSED else 1)

def real(p) -> Path:
    return Path(os.path.expanduser(str(p))).resolve()

def inside(path: Path, roots):
    for r in roots:
        r = r.resolve()
        if path == r or r in path.parents:
            return r
    return None

# ---- rule 1: edits need the lock ---------------------------------------------
def edit_paths(tool, args):
    if tool in EDIT_TOOLS or tool.endswith(EDIT_TOOL_SUFFIXES):
        for k in ("file_path", "path", "notebook_path", "source", "destination"):
            if isinstance(args.get(k), str):
                yield args[k]

def check_lock(root, session, what):
    lock = root / ".agent-lock"
    try:
        lines = lock.read_text().splitlines() if lock.exists() else []
    except OSError as e:
        cannot_check(f"could not read {lock}: {e}")
        return
    holder = lines[0].strip() if lines else ""      # an empty lock file holds nothing
    if not holder:
        block(f"{what} inside {root} without the lock. Take it first: write your session id "
              f"({session or 'see the hook input'}) as the first line of {lock}, and remove it when done.")
    if holder != session:
        block(f"{what} inside {root}, but the lock is held by another session ({holder[:12]}…). "
              "Wait for it to be released; don't remove someone else's lock.")

def rule_lock(tool, args, session):
    for p in edit_paths(tool, args):
        root = inside(real(p), LOCKED_DIRS)
        if root:
            check_lock(root, session, "edit")

# ---- shell parsing helpers ---------------------------------------------------
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\s*(?:\n|$)", re.S)

def strip_heredocs(cmd: str) -> str:
    return HEREDOC.sub("\n", cmd)

def segments(cmd: str):
    """Split a command line into simple commands at ; & | and newlines, respecting quotes.
    Returns a list of argv lists, or None if the line can't be parsed."""
    try:
        lex = shlex.shlex(strip_heredocs(cmd), posix=True, punctuation_chars=";&|\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return None
    out, seg = [], []
    for t in toks:
        if t and set(t) <= set(";&|\n"):
            if seg:
                out.append(seg)
            seg = []
        else:
            seg.append(t)
    if seg:
        out.append(seg)
    return out

ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PREFIXES = {"time", "nice", "nohup", "exec", "command", "builtin", "env"}

def command_words(seg):
    """Drop leading VAR=val and wrapper words; return the real argv."""
    i = 0
    while i < len(seg) and (ENV_ASSIGN.match(seg[i]) or seg[i] in PREFIXES):
        i += 1
    return seg[i:]

# ---- rule 2: commits need a log entry ----------------------------------------
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                       "--super-prefix", "--exec-path", "--list-cmds", "--attr-source"}

def git_call(seg, cwd):
    """For a git argv, return (repo_dir, subcommand, args), else None.
    Walks git's global options the way git does: -C (cumulative), -c k=v,
    --git-dir and --work-tree (with = or as a separate word), and the rest."""
    argv = command_words(seg)
    if not argv or Path(argv[0]).name != "git":
        return None
    base, git_dir, work_tree, i = Path(cwd), None, None, 1
    while i < len(argv) and argv[i].startswith("-"):
        a = argv[i]
        name, eq, val = a.partition("=")
        if not eq and a in GIT_OPTS_WITH_VALUE:
            val = argv[i + 1] if i + 1 < len(argv) else ""
            i += 1
        if name == "-C" and val:
            base = real(base / val)
        elif name == "--git-dir" and val:
            git_dir = real(base / val)
        elif name == "--work-tree" and val:
            work_tree = real(base / val)
        i += 1
    if i >= len(argv):
        return None
    if work_tree:
        repo = work_tree
    elif git_dir:
        repo = git_dir.parent if git_dir.name == ".git" else git_dir
    else:
        repo = base
    return repo, argv[i], argv[i + 1:]

def porcelain_path(line):
    p = line[3:]
    return p.split(" -> ", 1)[1] if " -> " in p else p

def track_cd(argv, cur):
    """Follow `cd`/`pushd` so `cd ~/wiki && git commit` is checked in ~/wiki.
    Returns the new directory, or None when it can't be known ($VAR, cd -, popd)."""
    args = [a for a in argv[1:] if a != "--" and a not in ("-L", "-P", "-e", "-LP", "-PL", "-Pe")]
    if argv[0] == "popd" or (args and (args[0] == "-" or "$" in args[0] or "`" in args[0])):
        return None
    if not args:
        return Path.home()
    target = os.path.expanduser(args[0])
    return real(Path(target) if os.path.isabs(target) else Path(cur) / target) if cur else None

def git_calls(cmd, cwd):
    """(repo, subcommand, args) for each git command, with the directory each one runs in."""
    calls, cur = [], Path(cwd)
    for s in segments(cmd) or []:
        argv = command_words(s)
        if argv and argv[0] in ("cd", "pushd", "popd"):
            cur = track_cd(argv, cur)
            continue
        if argv and Path(argv[0]).name == "git":
            if cur is None:
                calls.append((None, argv, None))
                continue
            c = git_call(s, cur)
            if c:
                calls.append(c)
    return calls

def rule_commit_log(cmd, cwd, session):
    calls = git_calls(cmd, cwd)
    for repo, sub, _ in calls:
        if repo is None and "commit" in sub:
            cannot_check("a `cd` before this git command goes somewhere the hook can't follow "
                         f"($VAR, cd -, popd): {' '.join(sub)}")
            return
    calls = [c for c in calls if c[0] is not None]
    for repo, sub, _ in calls:
        if sub != "commit":
            continue
        root = inside(real(repo), LOG_REPOS)
        if not root:
            continue
        if inside(root, LOCKED_DIRS):
            check_lock(inside(root, LOCKED_DIRS), session, "commit")
        log_md = root / "log.md"
        staged_log = any(sub2 == "add" and any(not a.startswith("-") and real(repo2 / a) == log_md for a in args2)
                         for repo2, sub2, args2 in calls)
        try:
            out = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                                 capture_output=True, text=True, timeout=10)
        except Exception as e:
            cannot_check(f"git status failed in {root}: {e}")
            return
        if out.returncode != 0:
            cannot_check(f"git status failed in {root}: {out.stderr.strip()[:200]}")
            return
        changed = [porcelain_path(l) for l in out.stdout.splitlines() if l.strip()]
        if changed and not staged_log and "log.md" not in changed:
            block(f"commit in {root.name} with no log.md entry. Changed: {', '.join(changed[:5])}. "
                  "Add the log.md entry (what changed and why) to log.md at the top of the repo, then commit.")

# ---- rule 3: never sudo -n ---------------------------------------------------
SUDO_OPTS_WITH_VALUE = set("CDghpRrTUu")   # short options that take a value

def sudo_is_noninteractive(argv):
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--":
            return False
        if a == "--non-interactive":
            return True
        if a.startswith("--"):
            if "=" not in a and a in ("--user", "--group", "--host", "--prompt", "--chdir",
                                       "--close-from", "--other-user", "--role", "--type", "--command-timeout"):
                i += 1
            i += 1; continue
        if a.startswith("-") and len(a) > 1:
            for j, ch in enumerate(a[1:]):
                if ch == "n":
                    return True
                if ch in SUDO_OPTS_WITH_VALUE:
                    if j == len(a) - 2:   # value is the next word
                        i += 1
                    break                 # rest of this word is the value
            i += 1; continue
        return False   # first non-option word is the command
    return False

def rule_no_sudo_n(cmd):
    segs = segments(cmd)
    if segs is None:
        cannot_check("could not parse the shell command (unbalanced quotes?)")
    for s in segs:
        argv = command_words(s)
        if argv and Path(argv[0]).name == "sudo" and sudo_is_noninteractive(argv):
            block("sudo -n (non-interactive). Don't try to run sudo where nobody can answer it. "
                  "Give the user the exact command to run themselves, e.g. ssh -t host 'sudo …'.")

def main():
    try:
        call = json.load(sys.stdin)
    except Exception as e:
        cannot_check(f"could not parse hook input as JSON: {e}")
    if not isinstance(call, dict):
        cannot_check(f"hook input is JSON but not an object ({type(call).__name__})")
    tool = call.get("tool_name", "") or ""
    args = call.get("tool_input", {}) or {}
    session = str(call.get("session_id", "") or "")
    cwd = call.get("cwd") or os.getcwd()
    rule_lock(tool, args, session)
    if tool == "Bash" and isinstance(args.get("command"), str):
        rule_no_sudo_n(args["command"])
        rule_commit_log(args["command"], cwd, session)
    sys.exit(0)

if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:   # a crash must speak, never pass silently (6.5)
        cannot_check(f"hook crashed: {type(e).__name__}: {e}")
