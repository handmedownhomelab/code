#!/usr/bin/env bash
# test-pretool-guard.sh: regression tests for pretool-guard.py (Agents for Your Hand-Me-Down Lab, 6.3/6.4).
# Uses a throwaway HOME, so your real wiki, lock and log are untouched.
# Run it after every change to the hook.
set -u
HOOK="$(cd "$(dirname "$0")" && pwd)/pretool-guard.py"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
export HOME="$T"
mkdir -p "$T/wiki" "$T/elsewhere" && git -C "$T/wiki" init -q && git -C "$T/wiki" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
ln -s "$T/wiki" "$T/wiki-link"
pass=0; fail=0

run() {  # run <expected-exit> <description> <json>
    local want="$1" what="$2" json="$3" got
    printf '%s' "$json" | python3 "$HOOK" >/dev/null 2>"$T/err"; got=$?
    if [[ "$got" == "$want" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL ($got, wanted $want): $what"; sed 's/^/    /' "$T/err"; fi
}
bash_call() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","session_id":"S1","cwd":sys.argv[2],"tool_input":{"command":sys.argv[1]}}))' "$1" "${2:-$T}"; }
edit_call() { python3 -c 'import json,sys; print(json.dumps({"tool_name":sys.argv[2],"session_id":"S1","tool_input":{"file_path":sys.argv[1]}}))' "$1" "${2:-Edit}"; }

# ---- rule 3: sudo -n: must block ----
for c in "sudo -n true" "sudo -n -u root ls" "sudo -u root -n ls" "sudo -nu root ls" \
         "sudo --non-interactive id" "echo hi && sudo -n id" "ls; sudo -n id" "true || sudo -n id" \
         "FOO=1 sudo -n id" "env sudo -n id" "/usr/bin/sudo -n id" "echo x | sudo -n tee /etc/x"; do
    run 2 "block: $c" "$(bash_call "$c")"
done
# ---- rule 3: must NOT block ----
for c in "sudo -u nobody ls" "sudo -u n ls" "sudo -un ls" "sudo ls -n" "sudo -- -n" "echo 'never use sudo -n'" \
         "sed -i 's/\`sudo -n\`/x/' notes.md" "git commit -m 'no-sudo-n rule documented'" \
         "grep -r 'sudo -n' ." "ls -n"; do
    run 0 "allow: $c" "$(bash_call "$c")"
done
run 0 "allow: heredoc that mentions the rule" "$(bash_call $'cat > note.md <<\'EOF\'\nNever use sudo -n.\nEOF')"
run 2 "block: sudo -n after a heredoc" "$(bash_call $'cat > note.md <<EOF\nhello\nEOF\nsudo -n true')"
run 1 "warn: unparseable command is not silently allowed" "$(bash_call "echo 'unbalanced")"
run 1 "warn: JSON null is not a call (and does not crash the hook)" "null"
run 1 "warn: a JSON list is not a call" "[]"

# ---- rule 1: lock ----
run 2 "block: edit in wiki without lock" "$(edit_call "$T/wiki/page.md")"
run 2 "block: edit through a symlinked path without lock" "$(edit_call "$T/wiki-link/page.md")"
run 2 "block: MCP write_file in wiki without lock" "$(edit_call "$T/wiki/page.md" mcp__filesystem__write_file)"
run 0 "allow: edit outside the wiki" "$(edit_call "$T/elsewhere/x.md")"
echo "OTHER" > "$T/wiki/.agent-lock"
run 2 "block: lock held by another session" "$(edit_call "$T/wiki/page.md")"
: > "$T/wiki/.agent-lock"
run 2 "block: empty lock file holds nothing (and doesn't crash the hook)" "$(edit_call "$T/wiki/page.md")"
echo "S1" > "$T/wiki/.agent-lock"
run 0 "allow: edit with our lock" "$(edit_call "$T/wiki/page.md")"

# ---- rule 2: commit needs log.md ----
echo x > "$T/wiki/page.md"
run 2 "block: commit without log.md" "$(bash_call "git commit -am 'x'" "$T/wiki")"
run 2 "block: git -C commit without log.md" "$(bash_call "git -C $T/wiki commit -am 'x'")"
run 2 "block: git -c k=v -C commit without log.md" "$(bash_call "git -c user.name=Tom -C $T/wiki commit -am 'x'" "$T/elsewhere")"
run 2 "block: --git-dir/--work-tree as separate words" "$(bash_call "git --git-dir $T/wiki/.git --work-tree $T/wiki commit -am 'x'" "$T/elsewhere")"
run 2 "block: cd into the wiki, then commit" "$(bash_call "cd $T/wiki && git commit -am 'x'" "$T/elsewhere")"
run 2 "block: cd ~/wiki; git commit" "$(bash_call "cd ~/wiki; git commit -am 'x'" "$T/elsewhere")"
run 2 "block: cd -P into the wiki, then commit" "$(bash_call "cd -P ~/wiki && git commit -am 'x'" "$T/elsewhere")"
run 2 "block: relative cd into the wiki" "$(bash_call "cd ../wiki && git commit -am 'x'" "$T/elsewhere")"
run 1 "warn: cd the hook can't follow, then commit" "$(bash_call 'cd "$REPO" && git commit -am x' "$T/elsewhere")"
run 0 "allow: cd out of the wiki, then commit elsewhere" "$(bash_call "cd $T/elsewhere && git commit -am x" "$T/wiki")"
run 0 "allow: cd the hook can't follow, then git status" "$(bash_call 'cd "$REPO" && git status' "$T/elsewhere")"
echo z > "$T/elsewhere/log.md"
run 2 "block: staging some other log.md doesn't count" "$(bash_call "git add $T/elsewhere/log.md && git -C $T/wiki commit -am 'x'" "$T/elsewhere")"
echo "OTHER" > "$T/wiki/.agent-lock"
run 2 "block: commit while another session holds the lock" "$(bash_call "git add log.md && git commit -m x" "$T/wiki")"
echo "S1" > "$T/wiki/.agent-lock"
run 0 "allow: commit that stages log.md in the same command" "$(bash_call "git add log.md page.md && git commit -m x" "$T/wiki")"
echo y > "$T/wiki/log.md"
run 0 "allow: commit with log.md changed" "$(bash_call "git commit -am 'x'" "$T/wiki")"
run 0 "allow: commit in another repo" "$(bash_call "git commit -am x" "$T/elsewhere")"

# ---- input problems are never silent ----
run 1 "warn: bad JSON" "not json"
grep -q " WARN " "$T/.claude/pretool-guard.log" && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL: WARN not logged"; }
grep -q " BLOCK " "$T/.claude/pretool-guard.log" && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL: BLOCK not logged"; }
echo "$pass passed, $fail failed"
exit $(( fail > 0 ))
