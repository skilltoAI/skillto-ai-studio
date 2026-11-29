"""One-time loopback form for choosing a certificate address."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs
import webbrowser


def ask_address(port, validate):
    address = None

    class Form(BaseHTTPRequestHandler):
        def reply(self, status, body):
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/" or self.headers.get("Host") != authority:
                self.reply(404, "Unknown address")
                return
            self.reply(200, f'''<!doctype html><html lang="en"><title>Set up Studio relay</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:1rem/1.6 system-ui;max-width:32rem;margin:8vh auto;padding:1rem}}
input,button{{font:inherit;padding:.4rem}}</style><h1>Set up Studio relay</h1>
<p>Enter the host address your Studio PC can reach on TCP port {port}.</p>
<form method="post"><label>Hostname or IPv4 address<br><input name="host" maxlength="253" required autofocus></label>
<button>Use address</button></form></html>''')

        def do_POST(self):
            nonlocal address
            if self.path != "/" or self.headers.get("Host") != authority or self.headers.get("Origin") != origin:
                self.reply(403, "Invalid form origin")
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 2048:
                    raise ValueError
                address = validate(parse_qs(self.rfile.read(size).decode()).get("host", [""])[0].strip())
            except ValueError:
                self.reply(400, 'Enter a valid IPv4 address or DNS hostname. <a href="/">Try again</a>')
                return
            self.reply(200, "Address saved for setup. Return to the installer for the status page and device package.")

        def log_request(self, *args):
            pass

        def setup(self):
            self.request.settimeout(5)
            super().setup()

    with HTTPServer(("127.0.0.1", 0), Form) as server:
        authority = f"127.0.0.1:{server.server_port}"
        origin = "http://" + authority
        print(f"Relay address setup: {origin} (or pass --relay-host on the command line)", flush=True)
        webbrowser.open(origin)
        while address is None:
            server.handle_request()
    return address
