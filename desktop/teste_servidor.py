"""Painel de mentira para teste-instalador.ps1: registra os sinais do aplicativo e serve a atualização."""
import json
import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

SITE, LOG = Path(sys.argv[1]), Path(sys.argv[2])


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=str(SITE))

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{self.path} {self.headers.get('authorization')} {body.get('event')}\n")
        answer = json.dumps({"command": None, "since": None}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)


HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
