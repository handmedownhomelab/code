#!/usr/bin/env bash
# test-sbx-gate.sh: check every branch of sbx-gate without a VM (Agents for Your Hand-Me-Down Lab, 10.5).
# "Open" is simulated with a local listener, "blocked" with a closed port (an
# immediate refusal, like the table's reject), and "timed out" with a listener
# whose queue is full, so new connections hang.
set -u
G="$(cd "$(dirname "$0")" && pwd)/sbx-gate"; pass=0; fail=0
ok()  { pass=$((pass+1)); }
bad() { fail=$((fail+1)); echo "FAIL: $1"; }

# 1. open egress -> refuse
PORT=18443
python3 -c "import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',$PORT)); s.listen(); time.sleep(8)" &
L=$!; sleep 0.5
out=$(SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=$PORT SBX_LOOP_PORT=2 SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"egress is OPEN"* && "$out" != *ran* ]] && ok || bad "open egress should refuse ($rc: $out)"
kill $L 2>/dev/null; wait $L 2>/dev/null

# 2. probe times out -> refuse
PORT=18444
python3 -c "
import socket,time
s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',$PORT)); s.listen(0)
cs=[]
for i in range(4):
    c=socket.socket(); c.setblocking(False)
    try: c.connect(('127.0.0.1',$PORT))
    except BlockingIOError: pass
    cs.append(c)
time.sleep(8)" &
L=$!; sleep 0.5
out=$(SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=$PORT SBX_PROBE_TIMEOUT=1 SBX_LOOP_PORT=2 SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"timed out"* && "$out" != *ran* ]] && ok || bad "timed-out probe should refuse ($rc: $out)"
kill $L 2>/dev/null; wait $L 2>/dev/null

# 3. refused at once (the table's reject) -> run the command
out=$(SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=1 SBX_LOOP_PORT=2 SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 0 && "$out" == "ran" ]] && ok || bad "blocked egress should run the command ($rc: $out)"

# 4. internet refused, but loopback connects (table not loaded; probe 1 saw an
#    unreachable network, not the table) -> refuse
PORT=18445
python3 -c "import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',$PORT)); s.listen(); time.sleep(8)" &
L=$!; sleep 0.5
out=$(SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=1 SBX_LOOP_PORT=$PORT SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"egress is OPEN (loopback"* && "$out" != *ran* ]] && ok || bad "open loopback should refuse ($rc: $out)"
kill $L 2>/dev/null; wait $L 2>/dev/null

# 5. the probe can't run at all (no `timeout` binary: exit 127) -> refuse
E=$(mktemp -d)
out=$(PATH="$E" SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=1 SBX_LOOP_PORT=2 SSH_ORIGINAL_COMMAND="echo ran" /bin/bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"exit 127"* && "$out" != *ran* ]] && ok || bad "a probe that can't run should refuse ($rc: $out)"
rmdir "$E"

# 6. sshd on a non-22 port: the loopback probe must aim at the port the session came in on
#    (SSH_CONNECTION), which is open when the table isn't loaded -> refuse
PORT=18446
python3 -c "import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(('127.0.0.1',$PORT)); s.listen(); time.sleep(8)" &
L=$!; sleep 0.5
out=$(SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=1 SSH_CONNECTION="127.0.0.1 50000 127.0.0.1 $PORT" SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"egress is OPEN (loopback 127.0.0.1:$PORT"* && "$out" != *ran* ]] && ok || bad "non-22 sshd, table not loaded, should refuse ($rc: $out)"
kill $L 2>/dev/null; wait $L 2>/dev/null

# 7. no SSH_CONNECTION and no override: nothing to aim the control at -> refuse
out=$(env -u SSH_CONNECTION SBX_PROBE_HOST=127.0.0.1 SBX_PROBE_PORT=1 SSH_ORIGINAL_COMMAND="echo ran" bash "$G" 2>&1); rc=$?
[[ $rc -eq 1 && "$out" == *"can't be aimed"* && "$out" != *ran* ]] && ok || bad "missing SSH_CONNECTION should refuse ($rc: $out)"

echo "$pass passed, $fail failed"; exit $(( fail > 0 ))
