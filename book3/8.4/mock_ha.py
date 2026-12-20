#!/usr/bin/env python3
"""mock_ha.py: a tiny stand-in for Home Assistant's REST API, for testing 8.4 offline.
Serves /api/config/automation/config/<id> (GET/POST), /api/states, and
/api/services/automation/reload. Token: "test-token". Port: argv[1] (default 8123).
Set MOCK_MANGLE=1 to make writes store a different trigger (to test verify failure),
MOCK_DRIFT=1 to change the automation between reads (to test the stale check), or
MOCK_MERGE=1 to merge writes into the stored config instead of replacing it, so a
removed field survives (to test that verify notices)."""
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

AUTOS = {"porch_lights": {"id": "porch_lights", "alias": "Porch lights at sunset",
                          "triggers": [{"trigger": "sun", "event": "sunset"}],
                          "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.porch"}}],
                          "mode": "single"},
         "other": {"id": "other", "alias": "Other", "triggers": [], "actions": []}}
READS = {"n": 0}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _auth(self):
        if self.headers.get("Authorization") != "Bearer test-token":
            self.send_response(401); self.end_headers(); return False
        return True
    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if not self._auth(): return
        if self.path.startswith("/api/config/automation/config/"):
            aid = self.path.rsplit("/", 1)[1]
            READS["n"] += 1
            if os.environ.get("MOCK_DRIFT") and READS["n"] == 2 and aid in AUTOS:
                AUTOS[aid]["mode"] = "restart"
            return self._json(AUTOS[aid]) if aid in AUTOS else self._json({"message": "not found"}, 404)
        if self.path == "/api/states":
            return self._json([{"entity_id": f"automation.{k}"} for k in AUTOS] + [{"entity_id": "light.porch"}])
        self._json({"message": "not found"}, 404)
    def do_POST(self):
        if not self._auth(): return
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path.startswith("/api/config/automation/config/"):
            aid = self.path.rsplit("/", 1)[1]
            if os.environ.get("MOCK_MANGLE"):
                body = dict(body, triggers=[{"trigger": "sun", "event": "sunrise"}])
            AUTOS[aid] = dict(AUTOS.get(aid, {}), **body) if os.environ.get("MOCK_MERGE") else body
            return self._json({"result": "ok"})
        if self.path == "/api/services/automation/reload":
            return self._json([])
        self._json({"message": "not found"}, 404)

HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8123), H).serve_forever()
