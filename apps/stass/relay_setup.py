"""Prepare a private device pairing and register the selected host bridge."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler
import zipfile

from runtime_state import atomic_json
from work_profiles import locked, user_config

HERE = Path(__file__).resolve().parent
DEPS = ["mcp==2.3.0", "httpx2==2.16.2"]
DEVICE_FILES = ["relay_protocol.py", "relay_device.py", "client.py", "shortlinks.py"]
HOST_FILES = ["relay_server.py", "relay_status.html", "mcp_bridge.py", "relay_rpc.py", *DEVICE_FILES]


def choice(agent, explicit, interactive):
    file = user_config() / f"connection-{agent}.json"
    if explicit:
        return explicit
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))["connectionMode"]
    if not interactive:
        return "direct"
    while True:
        try:
            answer = input("Studio connection: [1] Local / LAN (default)  [2] Remote PC via relay: ").strip().lower()
        except EOFError:
            # Windows NUL may report a TTY even though no input is available.
            return "direct"
        if answer in ("", "1", "direct"):
            return "direct"
        if answer in ("2", "relay"):
            return "relay"


def canonical_host(value):
    try:
        addr = ipaddress.ip_address(value)
        if addr.version != 4 or addr.is_unspecified or addr.is_multicast:
            raise ValueError
        return str(addr)
    except ValueError:
        if (not value or len(value) > 253 or re.fullmatch(r"[0-9.]+", value)
                or not all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
                           for part in value.split("."))):
            raise ValueError("Enter a reachable IPv4 address or DNS hostname") from None
        return value.lower()


def identity(directory, host, port, ui_port):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    directory.mkdir(mode=0o700)
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    try:
        san = x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        san = x509.DNSName(host)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "STASS relay")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365)).add_extension(x509.SubjectAlternativeName([san]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), True).sign(key, hashes.SHA256()))
    for filename, data in {
        "relay.key": key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
        "relay.crt": cert.public_bytes(serialization.Encoding.PEM),
        "host.token": secrets.token_urlsafe(48).encode(), "device.token": secrets.token_urlsafe(48).encode(),
    }.items():
        with os.fdopen(os.open(directory / filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
            out.write(data)
    atomic_json(directory / "device.json", {"host": host, "port": port, "ca": "relay.crt"})
    atomic_json(directory / "host.json", {"uiPort": ui_port, "relayId": secrets.token_hex(16)})


def python_runtime(directory):
    if sys.version_info < (3, 11):
        raise ValueError("The STASS MCP runtime requires Python 3.11 or newer")
    exe = directory / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not exe.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(directory / "venv")], check=True)
    check = subprocess.run([str(exe), "-c", "from importlib.metadata import version; from mcp import Client; import httpx2,cryptography; assert version('mcp')=='2.3.0' and version('httpx2')=='2.16.2'"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if check.returncode:
        subprocess.run([str(exe), "-m", "pip", "install", *DEPS, "cryptography>=45"], check=True)
    return str(exe)


def install_runtime(root):
    digest = hashlib.sha256()
    for file in HOST_FILES:
        digest.update((HERE / file).read_bytes())
    runtime = root / ("runtime-" + digest.hexdigest()[:16])
    if not runtime.exists():
        with tempfile.TemporaryDirectory(dir=root) as temp:
            stage = Path(temp) / "runtime"
            stage.mkdir()
            for file in HOST_FILES:
                shutil.copyfile(HERE / file, stage / file)
            stage.rename(runtime)
    return runtime


def package(root, pairing, runtime):
    with tempfile.TemporaryDirectory(dir=root) as temp:
        archive = Path(temp) / "studio-device.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
            for file in DEVICE_FILES:
                out.write(runtime / file, file)
            for file in ("device.json", "relay.crt"):
                out.write(pairing / file, file)
            out.write(HERE / "relay-device.md", "README.md")
            out.writestr("requirements.txt", "\n".join(DEPS) + "\n")
        os.replace(archive, root / archive.name)


def ensure_running(root, pairing, runtime, exe):
    settings = json.loads((pairing / "host.json").read_text(encoding="utf-8"))
    url = f"http://127.0.0.1:{settings['uiPort']}"
    opener = build_opener(ProxyHandler({}))

    def healthy():
        try:
            with opener.open(url + "/status", timeout=1) as resp:
                status = json.load(resp)
        except URLError:
            return False
        if status.get("relayId") != settings["relayId"]:
            raise ValueError("Status port belongs to another service")
        if status.get("runtime") != runtime.name:
            stop_listener({"uiPort": settings["uiPort"], "hostTokenFile": str(pairing / "host.token")})
            return False
        return True

    if not healthy():
        with (root / "relay.log").open("ab") as log:
            process = subprocess.Popen([exe, "-B", str(runtime / "relay_server.py"), "--directory", str(pairing)],
                                       stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                       start_new_session=os.name != "nt",
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        for _ in range(60):
            if process.poll() is not None:
                raise ValueError(f"Relay startup failed. See {root / 'relay.log'}")
            if healthy():
                break
            time.sleep(.1)
        else:
            process.terminate()
            raise ValueError("Relay startup timed out")
    print(f"Relay status: {url}")


def stop_listener(state):
    if not state.get("hostTokenFile"):
        return
    connection = http.client.HTTPConnection("127.0.0.1", state["uiPort"], timeout=3)
    try:
        token = Path(state["hostTokenFile"]).read_text(encoding="utf-8").strip()
        connection.request("POST", "/stop", b"", {"Authorization": "Bearer " + token})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("Unable to stop relay; check status and any active request")
    except ConnectionRefusedError:
        return
    finally:
        connection.close()
    deadline = time.monotonic() + 6
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            with socket.create_connection(("127.0.0.1", state["uiPort"]), timeout=min(3, remaining)):
                pass
        except ConnectionRefusedError:
            return
        except TimeoutError:
            continue
        time.sleep(.1)
    raise ValueError("Previous relay did not stop")


def register_bridge(agent, root, preference, exe, old, state, runtime):
    cli = shutil.which(agent)
    if not cli:
        raise ValueError(f"{agent} CLI is required to register the host MCP entry")
    # Keep the host launch command stable across runtime upgrades. The preference
    # is atomically published once its versioned program is ready.
    entry = root / "bridge.py"
    if not entry.exists():
        with entry.open("x", encoding="utf-8") as out:
            out.write("import json, runpy, sys\nfrom pathlib import Path\n"
                      "runtime = Path(json.loads(Path(sys.argv[-1]).read_text(encoding='utf-8'))['runtime'])\n"
                      "sys.path.insert(0, str(runtime))\nrunpy.run_path(str(runtime / 'mcp_bridge.py'), run_name='__main__')\n")
    name = "skillto-stass-relay"
    command = [cli, "mcp", "add"]
    if agent == "claude":
        command += ["--scope", "user"]
    command += [name, "--", exe, "-B", str(entry), "--profile", str(preference)]
    found = subprocess.run([cli, "mcp", "get", name], capture_output=True, text=True)
    if found.returncode == 0:
        if not old.get("registration") or str(preference) not in found.stdout:
            raise ValueError("An unrelated MCP entry already uses " + name)
        if old["registration"] == command and str(entry) in found.stdout:
            state.update(registration=command, runtime=str(runtime))
            return
        if agent == "claude":
            subprocess.run([cli, "mcp", "remove", "--scope", "user", name], check=True)
            try:
                subprocess.run(command, check=True)
            except subprocess.CalledProcessError:
                subprocess.run(old["registration"], check=True)
                raise
        else:
            subprocess.run(command, check=True)
    else:
        subprocess.run(command, check=True)
    state.update(registration=command, runtime=str(runtime))


def configure(agent, mode, host=None, port=None, ui_port=None, profile=None):
    with locked():
        preference = user_config() / f"connection-{agent}.json"
        old = json.loads(preference.read_text(encoding="utf-8")) if preference.exists() else {}
        root = user_config() / f"relay-{agent}"
        if mode == "direct":
            direct = profile or old.get("profile") or str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Skillto.ai/Studio/config" / f"client-{agent}.json")
            state = {**old, "connectionMode": "direct", "profile": str(Path(direct).expanduser().resolve())}
            if profile and not Path(state["profile"]).is_file():
                raise ValueError("Direct STASS profile does not exist")
            if profile and not old.get("registration"):
                root.mkdir(mode=0o700, exist_ok=True)
                exe = python_runtime(root)
                register_bridge(agent, root, preference, exe, old, state, install_runtime(root))
            if old.get("connectionMode") == "relay":
                stop_listener(old)
            atomic_json(preference, state)
            print("Direct STASS connection selected. Use the paired profile for this host.")
            return
        root.mkdir(mode=0o700, exist_ok=True)
        pairing = root / "pairing"
        saved = json.loads((pairing / "device.json").read_text(encoding="utf-8")) if pairing.exists() else {}
        stored_ui = json.loads((pairing / "host.json").read_text(encoding="utf-8"))["uiPort"] if saved else 8766
        port = saved.get("port", 8888) if port is None else port
        ui_port = stored_ui if ui_port is None else ui_port
        host = host or saved.get("host")
        if not host and sys.stdin.isatty():
            from relay_wizard import ask_address
            host = ask_address(port, canonical_host)
        if not host:
            raise ValueError("Remote setup requires --relay-host HOST")
        host = canonical_host(host)
        if saved and stored_ui != ui_port:
            raise ValueError("UI port differs from the existing pairing. Use its configured UI port.")
        if saved and host != saved["host"]:
            raise ValueError("Address differs from the existing certificate. Use a new pairing directory.")
        if not 0 < port <= 65535 or not 0 < ui_port <= 65535 or port == ui_port:
            raise ValueError("Choose distinct valid relay and UI ports")
        exe = python_runtime(root)
        if not saved:
            with tempfile.TemporaryDirectory(dir=root) as temp:
                stage = Path(temp) / "pairing"
                subprocess.run([exe, "-B", str(Path(__file__).resolve()), "identity", str(stage), host, str(port), str(ui_port)], check=True)
                stage.rename(pairing)
        runtime = install_runtime(root)
        if saved and saved["port"] != port:
            stop_listener({"uiPort": stored_ui, "hostTokenFile": str(pairing / "host.token")})
            device_config = pairing / "device.json"
            try:
                atomic_json(device_config, {**saved, "port": port})
                ensure_running(root, pairing, runtime, exe)
            except (OSError, ValueError):
                atomic_json(device_config, saved)
                ensure_running(root, pairing, runtime, exe)
                raise
        else:
            ensure_running(root, pairing, runtime, exe)
        package(root, pairing, runtime)
        settings = json.loads((pairing / "host.json").read_text(encoding="utf-8"))
        state = {**old, "connectionMode": "relay", "uiPort": settings["uiPort"], "hostTokenFile": str(pairing / "host.token")}
        if profile:
            state["profile"] = str(Path(profile).expanduser().resolve())
        register_bridge(agent, root, preference, exe, old, state, runtime)
        atomic_json(preference, state)
        print(f"Studio PC package: {root / 'studio-device.zip'}\nSend separately: {pairing / 'device.token'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    cert = subs.add_parser("identity", help=argparse.SUPPRESS)
    cert.add_argument("directory", type=Path)
    cert.add_argument("host")
    cert.add_argument("port", type=int)
    cert.add_argument("ui_port", type=int)
    args = parser.parse_args()
    identity(args.directory, args.host, args.port, args.ui_port)
