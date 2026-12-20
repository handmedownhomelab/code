#!/usr/bin/env bash
# suricata-flow.sh: pull the flow behind a Suricata alert, read-only (Agents for Your Hand-Me-Down Lab, 13.2 / 12.4).
#
#   suricata-flow.sh <sid> [YYYY-MM-DD] [--all]
#
# For each alert with that signature id on that day (default: today), prints the
# flow's direction and byte counts, TLS server name and DNS name if logged, and
# the destination's owner from whois. The Heartbleed recipe in 12.4 reads this:
# a lopsided bulk upload to a big cloud is a false positive; many small round
# trips are not. --all prints every matching alert, not just the first five.
# Needs jq. Reads eve.json (or eve.json.1.gz etc.) from $EVE_DIR (default /var/log/suricata).
# Every slice ("first five", "first match") happens inside jq, which reads its whole
# input: a `head` on a live pipe would SIGPIPE the reader on a real multi-MB eve.json
# and, under pipefail, abort the script with no output.
set -euo pipefail
SID="${1:?usage: suricata-flow.sh <sid> [date] [--all]}"
DAY="${2:-$(date +%F)}"; [[ "$DAY" == --all ]] && DAY="$(date +%F)"
LIMIT=5; [[ " $* " == *" --all "* ]] && LIMIT=100000
EVE_DIR="${EVE_DIR:-/var/log/suricata}"
command -v jq >/dev/null || { echo "needs jq" >&2; exit 1; }

cat_eve() { for f in "$EVE_DIR"/eve.json*; do [ -e "$f" ] || continue; case "$f" in *.gz) zcat -- "$f";; *) cat -- "$f";; esac; done 2>/dev/null; }

ALERTS="$(cat_eve | jq -cn --argjson sid "$SID" --arg day "$DAY" --argjson n "$LIMIT" \
  '[inputs | select(.event_type=="alert" and .alert.signature_id==$sid and (.timestamp|startswith($day)))] | .[:$n][]')"
[[ -n "$ALERTS" ]] || { echo "No alerts for sid $SID on $DAY in $EVE_DIR."; exit 0; }

FLOWIDS="$(jq -r '.flow_id' <<<"$ALERTS" | sort -u)"
ALL="$(cat_eve | jq -c --arg ids "$(echo $FLOWIDS)" 'select((.flow_id|tostring) as $f | ($ids|split(" ")|index($f)))')"
declare -A DNS_SEEN=()
while read -r a; do
  fid=$(jq -r .flow_id <<<"$a"); src=$(jq -r .src_ip <<<"$a"); dst=$(jq -r .dest_ip <<<"$a")
  echo "== $(jq -r .timestamp <<<"$a")  $(jq -r .alert.signature <<<"$a")"
  echo "   $src -> $dst:$(jq -r .dest_port <<<"$a")"
  jq -rn --argjson f "$fid" 'first(inputs | select(.flow_id==$f and .event_type=="flow")) |
     "   flow: \(.flow.bytes_toserver) B to server, \(.flow.bytes_toclient) B back, \(.flow.pkts_toserver)+\(.flow.pkts_toclient) packets, \(.flow.start) to \(.flow.end)"' <<<"$ALL"
  jq -rn --argjson f "$fid" 'first(inputs | select(.flow_id==$f and .event_type=="tls")) | "   tls sni: \(.tls.sni // "none")"' <<<"$ALL"
  # Suricata 7/8 (DNS log v2/v3) put answers in dns.answers[]; v1 used top-level dns.rdata.
  if [[ -z "${DNS_SEEN[$dst]+x}" ]]; then   # one pass over eve.json per destination, not per alert
  DNS_SEEN[$dst]=$(cat_eve | jq -rn --arg ip "$dst" '[inputs | select(.event_type=="dns") | .dns as $d |
            ((($d.answers // [])[] | select(.rdata==$ip) | .rrname),
             (if $d.rdata == $ip then $d.rrname else empty end))] | unique | .[:3] | join(" ")')
  fi
  name="${DNS_SEEN[$dst]}"
  echo "   dns names for $dst: ${name:-none logged}"
  if command -v whois >/dev/null; then
    owner=$(whois "$dst" 2>/dev/null | grep -i -E '^(OrgName|org-name|descr|netname):' | sed -n '1s/^[^:]*:[[:space:]]*//p' || true)
    echo "   owner: ${owner:-unknown}"
  fi
done <<<"$ALERTS"
echo
echo "Recipe (12.4): lopsided upload (MB up, little back) to a large cloud = false positive; many small round trips = investigate."
