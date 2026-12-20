#!/usr/bin/env bash
# mcp-guard.sh: forced-command guard for the SSH MCP key (Agents for Your Hand-Me-Down Lab, 5.1)
#
# Install on each target as ~/.mcp-guard.sh (mode 700, owned by the target user),
# and put the MCP key in ~/.ssh/authorized_keys like this (one line):
#   restrict,from="10.20.1.225,10.20.3.169",command="/home/tom/.mcp-guard.sh mcp-to-ids" ssh-ed25519 AAAA... mcp-to-ids
#
# sshd ignores whatever the client asked to run and runs this script instead.
# The request arrives in $SSH_ORIGINAL_COMMAND as a verb string, e.g.
#   journal_tail frigate.service 100
# Unknown verbs and bad arguments are refused with exit 2 and logged as REJECT.
#
# IMPORTANT: target-side enforcement does NOT constrain the `raw` verb. It is
# decoded, logged as RAW-EXEC and run. Its only defense is the per-call approval
# in the client. Set RAW_ENABLED=0 on any host where you can live without it.

set -u
umask 077

# ---- settings ---------------------------------------------------------------
ALLOWED_PATH_PREFIXES=("/var/log/" "/opt/" "$HOME/")
# Never readable, even inside an allowed prefix: keys, app configs and tokens, GPG, agent settings.
DENIED_PATHS=("$HOME/.ssh" "$HOME/.config" "$HOME/.gnupg" "$HOME/.claude")
RAW_ENABLED=1
LOG="$HOME/.mcp-guard.log"
MAX_JOURNAL=1000
MAX_TAIL=5000
# -----------------------------------------------------------------------------

KEY_NAME="${1:-unknown-key}"
REQ="${SSH_ORIGINAL_COMMAND:-}"

# The file log is for you to read; the journal copy is the one a raw command running as
# this user can't rewrite (12.1). logger is quiet and harmless where there is no journal.
log() { printf '%s %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$KEY_NAME" "$*" >> "$LOG"
        logger -t mcp-guard -- "$KEY_NAME $*" 2>/dev/null || true; }
die() { log "REJECT $1 :: ${REQ:0:300}"; echo "mcp-guard: refused: $1" >&2; exit 2; }

# a unit may not start with "-" or ".", so it can never be read as an option
valid_unit() { [[ "$1" =~ ^[A-Za-z0-9@_][A-Za-z0-9@._:-]*$ ]]; }
valid_count() { [[ "$1" =~ ^[0-9]{1,6}$ ]] && (( $1 >= 1 && $1 <= $2 )); }
# valid_path PATH: on success sets RESOLVED to the real path (symlinks followed).
# The prefix check runs on the resolved path, so a symlink inside an allowed
# folder that points outside it is refused.
RESOLVED=""
valid_path() {
    local p="$1" pre rp rpre
    [[ "$p" == /* ]] || return 1
    [[ "$p" == *..* ]] && return 1
    # no spaces or shell metacharacters at all
    [[ "$p" =~ ^[A-Za-z0-9_./@:+-]+$ ]] || return 1
    rp="$(realpath -e -- "$p" 2>/dev/null)" || return 1
    for pre in "${DENIED_PATHS[@]}"; do
        rpre="$(realpath -m -- "$pre")"
        [[ "$rp" == "$rpre" || "$rp" == "$rpre"/* ]] && return 1
    done
    for pre in "${ALLOWED_PATH_PREFIXES[@]}"; do
        rpre="$(realpath -e -- "$pre" 2>/dev/null)" || continue
        if [[ "$rp" == "$rpre" || "$rp" == "$rpre"/* ]]; then
            RESOLVED="$rp"; return 0
        fi
    done
    return 1
}

[[ -n "$REQ" ]] || die "empty request (interactive login is not allowed with this key)"
log "CALL ${REQ:0:300}"

# Split on whitespace into at most four fields; never evaluated by a shell.
read -r VERB A1 A2 EXTRA <<< "$REQ"
A1="${A1:-}"; A2="${A2:-}"; EXTRA="${EXTRA:-}"

case "$VERB" in
    disk_usage)     [[ -z "$A1" ]] || die "disk_usage takes no arguments"; exec df -h ;;
    mem)            [[ -z "$A1" ]] || die "mem takes no arguments"; exec free -h ;;
    uptime)         [[ -z "$A1" ]] || die "uptime takes no arguments"; exec uptime ;;
    docker_ps)      [[ -z "$A1" ]] || die "docker_ps takes no arguments"; exec docker ps ;;
    service_status) valid_unit "$A1" && [[ -z "$A2" ]] || die "bad unit: ${A1}"
                    systemctl status --no-pager -l -- "$A1" 2>&1 | head -n 200
                    exit "${PIPESTATUS[0]}" ;;
    journal_tail)   valid_unit "$A1" || die "bad unit: ${A1}"
                    valid_count "$A2" "$MAX_JOURNAL" || die "bad line count: ${A2}"
                    [[ -z "$EXTRA" ]] || die "too many arguments"
                    exec journalctl -u "$A1" -n "$A2" --no-pager ;;
    tail_log)       valid_path "$A1" || die "path not allowed: ${A1}"
                    valid_count "$A2" "$MAX_TAIL" || die "bad line count: ${A2}"
                    [[ -z "$EXTRA" ]] || die "too many arguments"
                    exec tail -n "$A2" -- "$RESOLVED" ;;
    list_dir)       valid_path "$A1" && [[ -z "$A2" ]] || die "path not allowed: ${A1}"
                    exec ls -la -- "$RESOLVED" ;;
    raw)            (( RAW_ENABLED )) || die "raw is disabled on this host"
                    [[ "$A1" =~ ^[A-Za-z0-9+/=]+$ && -z "$A2" ]] || die "raw payload must be one base64 word"
                    CMD="$(printf '%s' "$A1" | base64 -d 2>/dev/null)" || die "raw payload is not valid base64"
                    log "RAW-EXEC ${CMD}"
                    # a forced-command session may lack XDG_RUNTIME_DIR, and `systemctl --user` then can't
                    # find the user's bus; set it here so runbook Fix lines stay plain (13.3)
                    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
                    exec bash -c "$CMD" ;;
    *)              die "unknown verb: ${VERB}" ;;
esac
