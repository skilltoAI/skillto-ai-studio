"""Apply a committed local update to the existing Studio version."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from release_gate import relative_file, sha256, verify_selected
from runtime_control import start, stop
from runtime_state import RuntimeState, atomic_json, installation_lock


def write_file(destination, content, staging):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=staging, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def changes(repo, old, new, manifest):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    git("merge-base", "--is-ancestor", old, new)
    paths = git("diff", "--name-only", "-z", old, new).decode().split("\0")
    result = {}
    for path in filter(None, paths):
        if path.startswith("apps/stass/"):
            name = "program/" + path.removeprefix("apps/stass/")
        elif path.startswith(("skills/", "docs/")):
            name = path
        else:
            continue
        if name in manifest["files"]:
            original = git("show", f"{old}:{path}")
            if hashlib.sha256(original).hexdigest() != manifest["files"][name]:
                raise ValueError(f"Installed file differs from its source baseline: {name}")
        result[name] = git("show", f"{new}:{path}")
    if not result:
        raise ValueError("No installed files changed")
    return result


def resolve_commit(repo, commit):
    return subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--verify", commit + "^{commit}"], text=True
    ).strip()


def restore(runtime, marker):
    saved = json.loads(marker.read_text(encoding="utf-8"))
    backup = relative_file(runtime.root, saved["backup"])
    previous = json.loads((backup / "installation.json").read_text(encoding="utf-8"))
    current = runtime.read()
    if (current["instanceId"] != previous["instanceId"] or
            current["release"]["key"] != previous["release"]["key"]):
        raise ValueError("Recovery belongs to another installation")
    location = relative_file(runtime.root, "versions/" + previous["release"]["key"])
    stop(runtime.root)
    with installation_lock(runtime.root / "config" / "service-owner", 0):
        for name, existed in saved["files"].items():
            target = relative_file(location, name)
            if existed:
                write_file(target, relative_file(backup, name).read_bytes(), backup)
            else:
                target.unlink(missing_ok=True)
        verify_selected(runtime, previous)
        atomic_json(runtime.path, {**previous, "generation": current["generation"] + 1})
    result = start(runtime.root)
    marker.unlink()
    return result


def update(root, repo, expected_version, commit, *, recover=False):
    runtime = RuntimeState(root)
    marker = runtime.root / "config" / "local-update.json"
    with installation_lock(runtime.root):
        if recover:
            return restore(runtime, marker)
        if marker.exists():
            raise ValueError("Interrupted update: run local_update.py --recover first")
        state = runtime.read()
        if state["activeVersion"] != expected_version:
            raise ValueError("Active Studio version differs from the requested version")
        manifest = verify_selected(runtime, state)
        if not manifest:
            raise ValueError("A verified release is required")
        location = relative_file(runtime.root, "versions/" + state["release"]["key"])
        commit = resolve_commit(repo, commit)
        files = changes(repo, manifest["commit"], commit, manifest)
        backups = relative_file(runtime.root, "backups")
        backup = Path(tempfile.mkdtemp(prefix="local-update-", dir=backups))
        existing = {name: name in manifest["files"] for name in files}
        existing["release.json"] = True
        shutil.copyfile(runtime.path, backup / "installation.json")
        for name, existed in existing.items():
            target = relative_file(location, name)
            if existed:
                destination = relative_file(backup, name)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target, destination)
            elif target.exists():
                raise ValueError(f"Unexpected installed file: {name}")
        stop(runtime.root)
        atomic_json(marker, {"backup": backup.relative_to(runtime.root).as_posix(), "files": existing})
        try:
            with installation_lock(runtime.root / "config" / "service-owner", 0):
                for name, body in files.items():
                    path = relative_file(location, name)
                    write_file(path, body, backup)
                    manifest["files"][name] = sha256(path)
                manifest["commit"] = commit
                manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                write_file(location / "release.json", manifest_bytes, backup)
                digest = sha256(location / "release.json")
                next_state = {**state, "generation": state["generation"] + 1,
                              "release": {**state["release"], "commit": commit, "manifestSha256": digest}}
                verify_selected(runtime, next_state)
                atomic_json(runtime.path, next_state)
            result = start(runtime.root)
        except Exception:
            restore(runtime, marker)
            raise
        marker.unlink()
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--version")
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    result = update(args.root, args.repo, args.version, args.commit, recover=args.recover)
    print(json.dumps({key: result[key] for key in ("version", "pid", "releaseCommit") if key in result}))
