#!/usr/bin/env bash
# test-mcp-guard.sh: exercise mcp-guard.sh locally without SSH (Agents for Your Hand-Me-Down Lab, 5.1).
# Runs the guard with a throwaway HOME so the real log is untouched.
set -u
GUARD="$(cd "$(dirname "$0")" && pwd)/mcp-guard.sh"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/logs"; echo "hello from a log" > "$T/logs/app.log"
O="$(mktemp -d)"; trap 'rm -rf "$T" "$O"' EXIT; echo "outside secret" > "$O/secret"
mkdir -p "$T/.ssh" "$T/.config/app" "$T/.gnupg" "$T/.claude"; echo key > "$T/.ssh/id_ed25519"; echo tok > "$T/.config/app/token"; echo x > "$T/.claude/settings.json"; ln -s "$T/.ssh/id_ed25519" "$T/logs/key.log"
ln -s "$O/secret" "$T/logs/link.log"; ln -s "$O" "$T/outdir"; ln -s "$T/logs/app.log" "$T/logs/inside.log"
pass=0; fail=0
check() {  # check <expected-exit> <request>
    local want="$1" req="$2" got
    HOME="$T" SSH_ORIGINAL_COMMAND="$req" bash "$GUARD" test-key >/dev/null 2>&1; got=$?
    if [[ "$got" == "$want" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL: [$req] exit $got, wanted $want"; fi
}
# refused
check 2 "rm -rf /"
check 2 "whoami"
check 2 "cat /etc/passwd"
check 2 ""
check 2 "tail_log /etc/shadow 10"
check 2 "tail_log $T/logs/../../etc/passwd 10"
check 2 "tail_log $T/logs/app.log;id 10"
check 2 "tail_log $T/logs/app.log 999999"
check 2 "journal_tail ssh;id 10"
check 2 "service_status a b"
check 2 "service_status -Htom@otherhost"
check 2 "service_status --version"
check 2 "journal_tail -Htom@otherhost 10"
check 2 "list_dir /etc"
check 2 "uptime now"
check 2 "raw not*base64"
check 2 "tail_log $T/logs/link.log 5"
check 2 "tail_log $T/outdir/secret 5"
check 2 "list_dir $T/outdir"
check 2 "tail_log $T/logs/missing.log 5"
# denied folders inside the allowed home, directly and through a link
check 2 "tail_log $T/.ssh/id_ed25519 5"
check 2 "list_dir $T/.ssh"
check 2 "tail_log $T/.config/app/token 5"
check 2 "list_dir $T/.gnupg"
check 2 "tail_log $T/.claude/settings.json 5"
check 2 "tail_log $T/logs/key.log 5"
# allowed (HOME is $T, so $T/ is an allowed prefix)
check 0 "uptime"
check 0 "tail_log $T/logs/app.log 5"
check 0 "list_dir $T/logs"
check 0 "tail_log $T/logs/inside.log 5"
check 0 "raw $(printf 'echo ok' | base64)"
grep -q "RAW-EXEC echo ok" "$T/.mcp-guard.log" && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL: RAW-EXEC not logged"; }
[[ "$(grep -c REJECT "$T/.mcp-guard.log")" -eq 26 ]] && pass=$((pass+1)) || { fail=$((fail+1)); echo "FAIL: expected 26 REJECT lines"; }
echo "$pass passed, $fail failed"
exit $(( fail > 0 ))
