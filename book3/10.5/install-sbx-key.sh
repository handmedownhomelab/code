#!/bin/bash
# install-sbx-key.sh - move the sandbox user's SSH key into a root-owned file (Book 3, 10.5)
#
# Usage (as root):  bash install-sbx-key.sh /path/to/agent-user-key.pub
#
# Order matters, so a failure never leaves sshd broken:
#   1. write /etc/ssh/authorized_keys/agent-sbx (root:root 644) with one key line;
#   2. install the sshd drop-in and check the whole config with `sshd -t`;
#      if the check fails, the drop-in is removed again and nothing is reloaded;
#   3. reload ssh;
#   4. only then park the sandbox's own ~/.ssh/authorized_keys (renamed, not
#      deleted, so you can see if anything was ever planted there).
# Prints nothing secret: only the key's fingerprint.
#
# SBX_USER, SBX_GATE and SBX_DROPIN can be overridden; ROOT= prefixes every path
# (for a dry run into a scratch folder; sshd -t and the reload are skipped then).
set -euo pipefail

SBX_USER="${SBX_USER:-agent-sbx}"
SBX_GATE="${SBX_GATE:-/usr/local/sbin/sbx-gate}"
SBX_DROPIN="${SBX_DROPIN:-$(dirname "$0")/10-agent-sbx.conf}"
ROOT="${ROOT:-}"

die() { echo "install-sbx-key: $*" >&2; exit 1; }

pub="${1:-}"
[ -n "$pub" ] && [ -r "$pub" ] || die "usage: $0 <agent-user-key.pub>"
[ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || die "run as root"
[ -r "$SBX_DROPIN" ] || die "drop-in not found: $SBX_DROPIN"
[ -n "$ROOT" ] || [ -x "$SBX_GATE" ] || die "gate not installed or not executable: $SBX_GATE"

read -r ktype kbody _ < "$pub" || die "can't read $pub"
case "$ktype" in ssh-ed25519|ecdsa-sha2-*|ssh-rsa) ;; *) die "not a public key: $pub" ;; esac
[ "$(grep -c '[^[:space:]]' "$pub")" -eq 1 ] || die "$pub must hold exactly one public key"

home=$(getent passwd "$SBX_USER" | cut -d: -f6) || die "no user $SBX_USER"
[ -n "$home" ] || die "no home for $SBX_USER"

keydir="$ROOT/etc/ssh/authorized_keys"
install -d -o root -g root -m 755 "$keydir"
line="restrict,pty,from=\"127.0.0.1,::1\",command=\"$SBX_GATE\" $ktype $kbody $SBX_USER"
tmp=$(mktemp "$keydir/.$SBX_USER.XXXXXX")
printf '%s\n' "$line" > "$tmp"
chown root:root "$tmp"; chmod 644 "$tmp"
mv -f "$tmp" "$keydir/$SBX_USER"
echo "key file: $keydir/$SBX_USER ($(ssh-keygen -lf "$keydir/$SBX_USER" | awk '{print $2}'))"

dropin="$ROOT/etc/ssh/sshd_config.d/10-agent-sbx.conf"
install -d -o root -g root -m 755 "$ROOT/etc/ssh/sshd_config.d"
install -o root -g root -m 644 "$SBX_DROPIN" "$dropin"

old="$ROOT$home/.ssh/authorized_keys"
park_old() {
    if [ -e "$old" ] || [ -L "$old" ]; then
        parked="$old.parked-$(date +%Y%m%d-%H%M%S)"
        mv "$old" "$parked"
        echo "parked: $parked (look inside before deleting it)"
    fi
}

if [ -n "$ROOT" ]; then
    park_old
    echo "dry run into $ROOT: skipped sshd -t and reload"
    exit 0
fi
if ! sshd -t; then
    rm -f "$dropin"
    die "sshd -t failed; removed $dropin again and did NOT reload ssh. The key file is in place; fix the config and rerun."
fi
systemctl reload ssh || die "reload failed; the drop-in is installed and passed sshd -t. Check 'systemctl status ssh' before closing this terminal."
park_old
echo "ssh reloaded. Test from the agent user: ssh $SBX_USER@127.0.0.1 true"
