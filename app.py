#!/usr/bin/env python3
"""Switch 2 Deal Finder: tiny stdlib server.

Serves index.html + data.json from this folder, plus:
  GET  /api/health    -> {"ok": true}
  POST /api/refresh   -> re-runs build_data.py (Nintendo eShop prices are pulled live)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("TOOL_PORT", json.loads((ROOT / "config.json").read_text()).get("port", 4343)))
HOST = os.environ.get("TOOL_HOST", "127.0.0.1")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _json(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/health"):
            return self._json(200, {"ok": True})
        if self.path.startswith(("/raw/", "/.", "/server.log")):
            return self._json(404, {"error": "not found"})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith("/api/refresh"):
            return self._json(404, {"error": "not found"})
        p = subprocess.run([sys.executable, str(ROOT / "build_data.py")], cwd=ROOT,
                           capture_output=True, text=True, timeout=180)
        ok = p.returncode == 0
        return self._json(200 if ok else 500, {"ok": ok, "output": (p.stdout + p.stderr)[-2000:]})


if __name__ == "__main__":
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Switch 2 Deal Finder on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()
