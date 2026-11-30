"""Authenticated loopback transport for the host's stdio adapter."""
import http.client
import json
from pathlib import Path


def request(profile, op, name, arguments):
    token = Path(profile["hostTokenFile"]).read_text().strip()
    body = {"op": op}
    if op == "call":
        body.update(name=name, arguments=arguments or {})
    connection = http.client.HTTPConnection("127.0.0.1", profile["uiPort"], timeout=155)
    try:
        connection.request("POST", "/rpc", json.dumps(body), {"Authorization": "Bearer " + token})
        response = connection.getresponse()
        reply = json.loads(response.read())
        if response.status != 200 or "error" in reply:
            raise RuntimeError(reply.get("error", "Local MCP relay refused the request"))
        return {"instanceId": reply["instance"]}, reply["result"]
    finally:
        connection.close()
