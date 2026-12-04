"""One authenticated Studio PC, one local host endpoint. No request replay."""
import argparse
from concurrent.futures import Future, TimeoutError
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import queue
import socket
import ssl
import threading
import time
import uuid

from relay_protocol import MAX_FRAME, operation, receive, send


class Hub:
    def __init__(self, config):
        self.config = config
        self.lock = threading.Lock()
        self.jobs = None
        self.device = None
        self.health = "Waiting for device"
        self.instance = None
        self.last = None
        self.active = False
        self.stopping = threading.Event()

    def snapshot(self):
        with self.lock:
            return {"runtime": Path(__file__).resolve().parent.name, "relayId": self.config["relayId"], "host": self.config["host"], "port": self.config["port"],
                    "device": self.device, "health": self.health, "instance": self.instance,
                    "last": self.last}

    def submit(self, message):
        operation(message)
        job = Future()
        with self.lock:
            if self.jobs is None or self.stopping.is_set():
                raise ValueError("Studio PC offline")
            try:
                self.jobs.put_nowait((message, job))
            except queue.Full:
                raise ValueError("Relay busy; request was not sent") from None
        try:
            return job.result(timeout=145)
        except TimeoutError:
            if job.cancel():
                raise ValueError("Relay timed out before dispatch") from None
            raise ValueError("Relay timed out; execution outcome unknown") from None

    def session(self, sock, stream, name):
        jobs = queue.Queue(maxsize=1)
        ip, port = sock.getpeername()[:2]
        with self.lock:
            if self.jobs is not None or self.stopping.is_set():
                send(sock, {"ok": False})
                return
            self.jobs = jobs
            self.device = {"name": name, "ip": ip, "port": port}
            self.health = "Checking STASS"
        future = None
        try:
            send(sock, {"ok": True})
            probe = True
            while not self.stopping.is_set():
                if probe:
                    request, future = {"op": "list"}, None
                else:
                    try:
                        request, future = jobs.get(timeout=10)
                    except queue.Empty:
                        probe = True
                        continue
                if future:
                    with self.lock:
                        if not future.set_running_or_notify_cancel():
                            continue
                        if self.stopping.is_set():
                            future.set_exception(ValueError("Relay stopped before dispatch"))
                            return
                        self.active = True
                started = time.monotonic()
                request_id = uuid.uuid4().hex
                send(sock, {**request, "id": request_id})
                reply = receive(stream)
                if reply.get("id") != request_id:
                    raise ValueError("Unexpected relay reply")
                error = reply.get("error")
                result = reply.get("result")
                if not error and (not isinstance(result, dict) or not isinstance(reply.get("instance"), str)):
                    raise ValueError("Invalid STASS reply")
                with self.lock:
                    if error:
                        self.health = error
                    elif request["op"] == "list" and isinstance(result.get("tools"), list):
                        self.health = "Remote MCP ready"
                    self.instance = reply.get("instance")
                    if future:
                        failed = error or result.get("isError") or result.get("is_error")
                        self.active = False
                        self.last = {"tool": request.get("name", "tools/list"),
                                     "elapsedMs": round((time.monotonic() - started) * 1000),
                                     "status": "failed" if failed else "ok"}
                if future:
                    future.set_result(reply)
                    future = None
                probe = False
        finally:
            with self.lock:
                self.active = False
                self.jobs = self.device = self.instance = None
                self.health = "Waiting for device"
                if future and future.running():
                    self.last = {"tool": request.get("name", "tools/list"), "status": "outcome unknown",
                                 "elapsedMs": round((time.monotonic() - started) * 1000)}
                    future.set_exception(ValueError("Connection lost; execution outcome unknown"))
                while not jobs.empty():
                    _, waiting = jobs.get_nowait()
                    if not waiting.cancelled():
                        waiting.set_exception(ValueError("Device disconnected before dispatch"))


def local_handler(hub, host_secret, archive):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=True).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.local():
                self.reply(403, {})
            elif self.path == "/":
                self.reply(200, Path(__file__).with_name("relay_status.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/studio-device.zip" and archive.is_file():
                self.reply(200, archive.read_bytes(), "application/zip")
            elif self.path == "/status":
                self.reply(200, hub.snapshot())
            else:
                self.reply(404, {})

        def do_POST(self):
            auth = self.headers.get("Authorization", "").encode()
            if not self.local() or self.headers.get("Origin") or not hmac.compare_digest(auth, b"Bearer " + host_secret):
                self.reply(403, {})
                return
            if self.path == "/stop":
                with hub.lock:
                    if hub.active or (hub.jobs is not None and not hub.jobs.empty()):
                        self.reply(409, {"error": "Relay has an active request"})
                        return
                    hub.stopping.set()
                self.reply(200, {"stopping": True})
                return
            if self.path != "/rpc":
                self.reply(404, {})
                return
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= MAX_FRAME - 128:
                    raise ValueError("Invalid request size")
                message = json.loads(self.rfile.read(size))
                if not isinstance(message, dict):
                    raise ValueError("Invalid request")
                reply = hub.submit(message)
            except ValueError as exc:
                self.reply(400, {"error": str(exc)})
                return
            self.reply(200, reply)

        def log_request(self, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory
    cfg = json.loads((directory / "device.json").read_text())
    host = json.loads((directory / "host.json").read_text())
    hub = Hub({**cfg, "relayId": host["relayId"]})
    token = (directory / "device.token").read_bytes().strip()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / cfg["ca"], directory / "relay.key")
    http = ThreadingHTTPServer(("127.0.0.1", host["uiPort"]), local_handler(hub, (directory / "host.token").read_bytes().strip(), directory.parent / "studio-device.zip"))

    def handle(raw):
        try:
            with raw:
                raw.settimeout(10)
                with context.wrap_socket(raw, server_side=True) as sock, sock.makefile("rb") as stream:
                    hello = receive(stream)
                    name, secret = hello.get("name"), hello.get("token")
                    if hello.get("version") != 1 or not isinstance(name, str) or not name.isprintable() or len(name) > 100:
                        return
                    if not isinstance(secret, str) or not hmac.compare_digest(secret.encode(), token):
                        send(sock, {"ok": False})
                        return
                    sock.settimeout(65)
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                    hub.session(sock, stream, name)
        except (OSError, EOFError, ValueError):
            pass
        finally:
            slots.release()

    slots = threading.BoundedSemaphore(8)
    bind_host = "127.0.0.1" if cfg["host"] == "127.0.0.1" else "0.0.0.0"
    with http, socket.create_server((bind_host, cfg["port"])) as listener:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        print(f"Studio MCP relay {cfg['host']}:{cfg['port']} | http://127.0.0.1:{http.server_port}", flush=True)
        listener.settimeout(.5)
        while not hub.stopping.is_set():
            try:
                raw, _ = listener.accept()
            except socket.timeout:
                continue
            if slots.acquire(blocking=False):
                threading.Thread(target=handle, args=(raw,), daemon=True).start()
            else:
                raw.close()
        listener.close()
        http.shutdown()


if __name__ == "__main__":
    main()
