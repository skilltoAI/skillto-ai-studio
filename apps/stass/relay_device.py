"""Outbound connector for one explicitly paired STASS instance."""
import argparse
import asyncio
import getpass
import json
from pathlib import Path
import socket
import ssl
import sys
import time

from client import execute
from relay_protocol import operation, receive, send


def diagnostic(exc):
    # SDKs may nest HTTP errors inside task-group exceptions. Send only fixed
    # diagnostics across the relay, never URLs, tokens or exception bodies.
    if isinstance(exc, ConnectionError) and str(exc) == "STASS health check failed":
        return "STASS health check failed"
    if isinstance(exc, PermissionError) and str(exc) == "STASS authorization failed":
        return "STASS authorization failed"
    if getattr(getattr(exc, "response", None), "status_code", None) in (401, 403):
        return "STASS authorization failed"
    if isinstance(exc, ValueError) and any(word in str(exc) for word in ("identity", "protocol", "identified", "instanceId")):
        return "STASS instance or protocol mismatch"
    if isinstance(exc, (FileNotFoundError, PermissionError)):
        return "STASS profile or credential unavailable"
    for nested in getattr(exc, "exceptions", ()):
        message = diagnostic(nested)
        if message != "STASS MCP unavailable":
            return message
    return "STASS MCP unavailable"


def session(sock, profile_path, device_name, token):
    with sock.makefile("rb") as stream:
        send(sock, {"version": 1, "name": device_name, "token": token})
        if receive(stream).get("ok") is not True:
            raise ValueError("Relay rejected device or another device is connected")
        print("Connected to relay", flush=True)
        while True:
            request = receive(stream)
            op, name, arguments = operation(request)
            try:
                profile = json.loads(profile_path.read_text(encoding="utf-8"))
                if not profile.get("instanceId"):
                    raise ValueError("Missing paired instanceId")
                identity, result = asyncio.run(execute(profile, op, name, arguments))
                reply = {"result": result, "instance": identity["instanceId"]}
            except Exception as exc:
                reason = diagnostic(exc)
                if op == "call" and reason == "STASS MCP unavailable":
                    reason += "; execution outcome unknown"
                reply = {"error": reason}
            send(sock, {"id": request["id"], **reply})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True, help="Existing paired STASS host profile")
    parser.add_argument("--token-file", type=Path, help="Private device credential; otherwise prompt once")
    parser.add_argument("--name", default=socket.gethostname())
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    context = ssl.create_default_context(cafile=str(args.config.parent / config["ca"]))
    token = args.token_file.read_text().strip() if args.token_file else getpass.getpass("Device token: ")
    while True:
        try:
            with socket.create_connection((config["host"], config["port"]), timeout=10) as raw:
                raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                with context.wrap_socket(raw, server_hostname=config["host"]) as sock:
                    sock.settimeout(90)
                    session(sock, args.profile, args.name, token)
        except (OSError, EOFError, ValueError) as exc:
            print(f"Disconnected ({exc}); retry in 3 seconds", file=sys.stderr, flush=True)
            time.sleep(3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
