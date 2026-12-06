"""Run a real STASS service and compare direct and relayed MCP calls."""
import asyncio
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

from client import execute
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from relay_setup import identity, stop_listener
from relay_protocol import receive, send
from runtime_state import atomic_json

HERE = Path(__file__).resolve().parent


def wait_for(read, accept, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            result = read()
            if accept(result):
                return result
        except OSError:
            pass
        time.sleep(.1)
    raise AssertionError("Timed out waiting for " + str(read))


class RelayTest(unittest.TestCase):
    def test_real_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Reserve distinct ports until all three have been chosen.
            with socket.socket() as a, socket.socket() as b, socket.socket() as c:
                for sock in (a, b, c):
                    sock.bind(("127.0.0.1", 0))
                service_port, relay_port, ui_port = [sock.getsockname()[1] for sock in (a, b, c)]
            pairing = root / "pairing"
            identity(pairing, "127.0.0.1", relay_port, ui_port)
            base = f"http://127.0.0.1:{service_port}/STASS/"
            (root / "data").mkdir()
            admin = root / "admin"
            admin.write_text(secrets.token_urlsafe(48))
            credential = root / "client.token"
            credential.write_text(secrets.token_urlsafe(48))
            registry = root / "clients.json"
            atomic_json(registry, {"codex": {"sha256": hashlib.sha256(credential.read_bytes()).hexdigest()}})
            env = dict(os.environ, STASS_DATA_ROOT=str(root / "data"), STASS_TOKEN_FILE=str(admin),
                       STASS_CLIENT_REGISTRY=str(registry), STASS_ALLOWED_HOSTS=f"127.0.0.1:{service_port}",
                       STASS_RESOURCE_ROOT=str(root / "data"), SKILLTO_REPORT_CONFIG=str(root / "reports.json"))

            def launch(*args):
                proc = subprocess.Popen([sys.executable, "-B", *args], env=env, cwd=HERE,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
                self.addCleanup(stop, proc)
                return proc

            def stop(proc):
                proc.terminate()
                proc.wait(timeout=8)

            def get(url):
                with urlopen(url, timeout=2) as resp:
                    return json.load(resp)

            launch("-m", "uvicorn", "service:app", "--port", str(service_port), "--log-level", "warning")
            ident = wait_for(lambda: get(base + "health"), lambda r: r["service"] == "STASS")
            profile = {"url": base, "tokenFile": str(credential), "instanceId": ident["instanceId"]}
            profile_path = root / "client.json"
            atomic_json(profile_path, profile)
            launch("relay_server.py", "--directory", str(pairing))
            def status():
                return get(f"http://127.0.0.1:{ui_port}/status")
            wait_for(status, lambda s: s["device"] is None)
            ca = ssl.create_default_context(cafile=str(pairing / "relay.crt"))
            with socket.create_connection(("127.0.0.1", relay_port)) as raw, ca.wrap_socket(raw, server_hostname="127.0.0.1") as secured, secured.makefile("rb") as stream:
                send(secured, {"version": 1, "name": "bad", "token": "wrong"})
                self.assertFalse(receive(stream)["ok"])
            device_args = ("relay_device.py", "--config", str(pairing / "device.json"), "--token-file", str(pairing / "device.token"),
                           "--profile", str(profile_path), "--name", "test device")
            device = launch(*device_args)
            wait_for(status, lambda s: s["health"] == "Remote MCP ready")
            host_profile = root / "host-bridge.json"
            atomic_json(host_profile, {"connectionMode": "relay", "uiPort": ui_port, "hostTokenFile": str(pairing / "host.token")})

            async def compare():
                transport = StdioServerParameters(command=sys.executable, args=[str(HERE / "mcp_bridge.py"), "--profile", str(host_profile)])
                async with Client(transport) as client:
                    tools = await client.list_tools()
                    _, direct_tools = await execute(profile, "list")
                    self.assertTrue(tools.tools)
                    self.assertEqual(tools.model_dump(mode="json"), direct_tools)
                    result = await client.call_tool("table_workspace", {})
                    self.assertFalse(result.is_error)
                    _, direct_result = await execute(profile, "call", "table_workspace", {})
                    self.assertEqual(result.model_dump(mode="json"), direct_result)
                    arguments = {"arguments": {"action": "list_items"}}
                    today = await client.call_tool("today_action", arguments)
                    self.assertFalse(today.is_error)
                    _, direct_today = await execute(profile, "call", "today_action", arguments)
                    self.assertEqual(today.model_dump(mode="json"), direct_today)
            asyncio.run(compare())
            self.assertEqual(status()["last"]["tool"], "today_action")
            from relay_rpc import request
            route = json.loads(host_profile.read_text())
            atomic_json(profile_path, {**profile, "instanceId": "other"})
            with self.assertRaisesRegex(RuntimeError, "instance or protocol"):
                request(route, "list", None, None)
            atomic_json(profile_path, profile)
            atomic_json(registry, {})
            with self.assertRaisesRegex(RuntimeError, "authorization failed"):
                request(route, "list", None, None)
            self.assertNotEqual(status()["health"], "Remote MCP ready")
            stop(device)
            with self.assertRaises((RuntimeError, OSError)):
                request(route, "list", None, None)
            wait_for(status, lambda s: s["device"] is None)
            atomic_json(registry, {"codex": {"sha256": hashlib.sha256(credential.read_bytes()).hexdigest()}})
            # Disconnect after receiving a call but before replying. A fresh PC
            # must see only a discovery probe; the ambiguous call is never replayed.
            with socket.create_connection(("127.0.0.1", relay_port)) as raw, ca.wrap_socket(raw, server_hostname="127.0.0.1") as peer:
                with peer.makefile("rb") as frames:
                    send(peer, {"version": 1, "name": "disconnect-test", "token": (pairing / "device.token").read_text()})
                    self.assertTrue(receive(frames)["ok"])
                    probe = receive(frames)
                    self.assertEqual(probe["op"], "list")
                    send(peer, {"id": probe["id"], "result": {"tools": []}, "instance": "test"})
                    with ThreadPoolExecutor(1) as executor:
                        pending = executor.submit(request, route, "call", "test_operation", {})
                        self.assertEqual(receive(frames)["op"], "call")
                        peer.shutdown(socket.SHUT_RDWR)
                        with self.assertRaisesRegex(RuntimeError, "outcome unknown"):
                            pending.result(timeout=3)
            wait_for(status, lambda s: s["device"] is None)
            launch(*device_args)
            wait_for(status, lambda s: s["health"] == "Remote MCP ready")
            asyncio.run(compare())
            stop_listener(route)
            for port in (relay_port, ui_port):
                with socket.socket() as closed:
                    self.assertNotEqual(closed.connect_ex(("127.0.0.1", port)), 0)
            self.doCleanups()


if __name__ == "__main__":
    unittest.main()
