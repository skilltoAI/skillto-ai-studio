# Connect Studio locally or through a remote PC

Run the shared installer from a checkout of this version of Studio. A first interactive install asks how the host can reach Studio before asking about work categories. An explicit mode skips that question. Each host remembers its own choice. Unattended first installs default to direct access. Listing and dry runs only preview changes.

## Direct

Choose **Local / LAN** to use the existing paired STASS MCP connection. For a new direct installation, complete the host pairing in the [installation guide](installation.md). To switch an existing relay bridge to a specific paired profile:

```sh
python scripts/install.py --agent codex --configure-only --connection-mode direct --direct-profile "/path/to/client-codex.json"
```

## Relay host

Run on the Codex or Claude machine. Substitute its DNS name or IPv4 address reachable from the Studio PC. The device listener defaults to TCP 8888. The local status page defaults to http://127.0.0.1:8766 and offers the connector ZIP for download. For a VPN that forwards loopback on both machines, use `--relay-host 127.0.0.1`. The relay listens only on loopback with that address. Configure the VPN to forward the device listener port. The separate File Relay uses its own ports and credentials.

```sh
python scripts/install.py --agent codex --configure-only --connection-mode relay --relay-host relay.example.net
```

For a fresh installation, replace `--configure-only` with `--groups` or `--skill all`. Use `--agent claude` for Claude Code. On Windows the PowerShell wrapper accepts `-ConnectionMode relay -RelayHost relay.example.net`. Use `--relay-port` to set or change the device listener. After changing it, download the updated connector ZIP or update the port in the PC’s `device.json`. Set `--relay-ui-port` when creating a pairing to choose a different dashboard port.

Relay setup requires Python 3.11 or newer and the selected host CLI. When you choose relay interactively, the local setup form collects the address. The installer creates a private Python environment, installs the MCP client dependencies, starts the relay, registers the host’s stdio entry and prints the path to **studio-device.zip**. Transfer this archive to the Studio PC. Deliver **device.token** separately through a trusted channel. The TLS private key and local host credential stay in the relay host's user configuration directory. Use the same setup command after a reboot to start the listener and reuse its existing pairing. The remote PC needs a route to the configured host.

## Studio PC

Extract the archive and follow its README. The connector runs against the chosen, already-paired STASS host profile. It checks the service, protocol and workspace identity before using the profile credential. Keep the connector running. Verify first that the PC appears in the host status page and then that **Remote MCP ready** appears. Open a new Codex or Claude session to discover the tools under **skillto-stass-relay**. Use a read-only operation to verify the target workspace.

If the connection drops during a change, inspect the workspace before repeating the request. The relay never replays a call. A returning PC revalidates the selected workspace. Changing the device identity, certificate name or expired certificate requires a new pairing and distribution of the matching public certificate and device credential.

## Download shared audio and fonts

Discover `studio_material_action` on the paired STASS instance. Call `list` to find the versioned narration or font explicitly shared with the connector's pairing identity. Call `relay_helper`, save its returned source as `fetch_material.py` on the remote IDE PC, then run `python fetch_material.py --profile <the remote IDE connection JSON> --id <listed ID> --out <new file>`. The helper uses the authenticated loopback RPC, downloads chunks to disk and verifies size and SHA-256 before publishing the local result.

For current page attachments call `page_files` with `page` (rewrite, table or asset) and `pageId`. Use the returned row/version attachment ID and add `--page <type> --page-id <ID>` to the helper command. Read the original file only when `available` is true.
