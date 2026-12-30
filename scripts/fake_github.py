import json
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, ".")
from marley.apps.gateway import Unreachable
from marley.journal import Journal
from marley.practice import Practice

P = Practice(Journal(tempfile.mkdtemp() + "/p.db"))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            code, out = (
                200,
                P.github(self.command, self.path, json.loads(self.rfile.read(n)) if n else None),
            )
        except Unreachable as e:
            code, out = e.status, {}
        b = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    do_GET = do_POST = do_PATCH = do_DELETE = do


HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
