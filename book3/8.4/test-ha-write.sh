#!/usr/bin/env bash
# test-ha-write.sh: run ha_automation_write.py against mock_ha.py (Agents for Your Hand-Me-Down Lab, 8.4).
set -u
D="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"; P=18123
export HA_URL="http://127.0.0.1:$P" HA_TOKEN_FILE="$T/token" HA_ROLLBACK_DIR="$T/rb" NO_PROXY="127.0.0.1,localhost"
echo test-token > "$T/token"
cat > "$T/new.json" <<'J'
{"id": "porch_lights", "alias": "Porch lights at sunset",
 "triggers": [{"trigger": "sun", "event": "sunset", "offset": "-00:15:00"}],
 "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.porch"}}], "mode": "single"}
J
pass=0; fail=0
start() { pkill -f "mock_ha.py $P" 2>/dev/null; sleep 0.3; env "$@" python3 "$D/mock_ha.py" $P & sleep 0.7; }
expect() { local want=$1; shift; "$@" >"$T/out" 2>&1; local got=$?
  if [[ $got == "$want" ]]; then pass=$((pass+1)); else fail=$((fail+1)); echo "FAIL ($got, wanted $want): $*"; sed 's/^/    /' "$T/out"; fi; }
W="python3 $D/ha_automation_write.py"
start
expect 0 $W porch_lights "$T/new.json";              grep -q "Dry run. Nothing written" "$T/out" || { fail=$((fail+1)); echo "FAIL: dry run text"; }
expect 0 $W porch_lights "$T/new.json" --apply;      grep -q "Written and read back" "$T/out" || { fail=$((fail+1)); echo "FAIL: apply text"; }
RB=$(ls "$T"/rb/*.json | head -1)
expect 0 $W porch_lights "$T/new.json";              grep -q "No change" "$T/out" || { fail=$((fail+1)); echo "FAIL: no-change"; }
expect 0 $W porch_lights "$RB" --apply;              grep -q '"event": "sunset"' "$RB" || { fail=$((fail+1)); echo "FAIL: rollback copy"; }
expect 1 $W other "$T/new.json" --apply              # id mismatch refused
start MOCK_DRIFT=1
expect 3 $W porch_lights "$T/new.json" --apply       # stale: changed between read and write
start MOCK_MANGLE=1
expect 4 $W porch_lights "$T/new.json" --apply;      grep -q "To roll back" "$T/out" || { fail=$((fail+1)); echo "FAIL: rollback hint"; }
start MOCK_MERGE=1
jq '. + {"description": "added, then rolled back"}' "$RB" > "$T/new2.json"
expect 0 $W porch_lights "$T/new2.json" --apply      # adds a top-level field
RB2=$(ls -t "$T"/rb/*.json | head -1)
expect 4 $W porch_lights "$RB2" --apply;              grep -q "should have been removed" "$T/out" || { fail=$((fail+1)); echo "FAIL: removed field not noticed"; }
pkill -f "mock_ha.py $P"; rm -rf "$T"
echo "$pass passed, $fail failed"; exit $(( fail > 0 ))
