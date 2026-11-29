# Connect this Studio PC

Extract this bundle into a directory on the PC running Studio. Obtain the separate
device token from the relay owner. Use the STASS profile for the host you are
connecting. For a standard Windows install, the Codex profile is
`%LOCALAPPDATA%\Skillto.ai\Studio\config\client-codex.json`; use the actual
instance path for a custom install. The paired profile must have an instance ID.

From the extracted directory in PowerShell, using Python 3.11 or newer:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python relay_device.py --config device.json --profile "$env:LOCALAPPDATA\Skillto.ai\Studio\config\client-codex.json" --name "Studio PC"
```

Paste the device token at the prompt. For unattended runs, supply
`--token-file PATH` pointing to a private file. On macOS/Linux use
`python3 -m venv .venv` and `.venv/bin/python`. Leave the connector running.
It makes an outbound TLS connection to the address in device.json and retries
after disconnection. The STASS token file stays on this machine.

On the host, the status page shows the PC name separately from the result of
MCP tool discovery. When it shows **Remote MCP ready**, open a fresh host session
and list the Studio tools. For a failed request marked **outcome unknown**, check
the workspace before repeating a change.
