"""Phase 2 backend (Lost Packets CN project).

Replaces the Phase 1 Node.js backend: the lab Macs are college-managed and the
macOS application firewall blocks inbound connections to `node` (setting locked),
while Python is allowed.

Run:
    Mac 3 (Nitanshu):  python3 backend.py A 3001
    Mac 4 (Krish):     python3 backend.py B 3002

Every GET/HEAD returns JSON naming the backend, plus an X-Backend header,
so the client can see which backend nginx chose (Ext D).
"""
import json, sys, socket, time
from http.server import HTTPServer, BaseHTTPRequestHandler

NAME, PORT = sys.argv[1], int(sys.argv[2])


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"backend": NAME, "port": PORT, "host": socket.gethostname(),
                           "path": self.path, "time": time.strftime("%H:%M:%S")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Backend", NAME)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()


print(f"Backend {NAME} on 0.0.0.0:{PORT}")
# 0.0.0.0 = listen on all interfaces so the edge (Mac 2 / Mac 1) can reach it
HTTPServer(("0.0.0.0", PORT), H).serve_forever()
