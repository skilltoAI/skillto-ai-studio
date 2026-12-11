"""Install the pinned MiniMax-Remover runtime outside the Studio distribution."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys

UPSTREAM = "https://github.com/zibojia/MiniMax-Remover.git"
CODE_REVISION = "28e12b450d8a72a7547b86940a4985e6ad90d75b"
MODEL_REVISION = "889e41651d903bcef2d2aea307155812b6d326fd"
MODEL_URL = f"https://huggingface.co/zibojia/minimax-remover/resolve/{MODEL_REVISION}"
MODEL_FILES = {
    "scheduler/scheduler_config.json": None,
    "transformer/config.json": None,
    "vae/config.json": None,
    "vae/diffusion_pytorch_model.safetensors": "d6e524b3fffede1787a74e81b30976dce5400c4439ba64222168e607ed19e793",
    "transformer/diffusion_pytorch_model.safetensors": "a379d98432970f614befb260357153edcd01a99748cf7f6dabe1a230c159b213",
}
DEPENDENCIES = (
    "diffusers==0.33.1", "Pillow==11.3.0", "einops==0.8.0", "scipy==1.14.0",
    "numpy==1.26.4", "huggingface_hub==0.32.4", "accelerate==1.7.0",
    "safetensors==0.5.3", "ftfy==6.3.1",
)


def runtime_root():
    configured = os.environ.get("MINIMAX_REMOVER_HOME")
    if not configured and os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                configured = winreg.QueryValueEx(key, "MINIMAX_REMOVER_HOME")[0]
        except FileNotFoundError:
            pass
    if configured:
        return Path(os.path.expandvars(configured)).expanduser()
    local_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share"))
    return local_data / "Skillto.ai" / "Models" / "minimax-remover"


def venv_python(root):
    return root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def sources_revision(root):
    return subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()


def verify_checksum(path, expected):
    if expected is None:
        return
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path}. Check or move that file, then retry.")


def install(root):
    root.parent.mkdir(parents=True, exist_ok=True)
    if not (root / ".git").exists():
        if root.exists() and any(root.iterdir()):
            raise ValueError(f"Choose an empty runtime directory: {root}")
        subprocess.run(["git", "clone", "--no-checkout", UPSTREAM, str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "checkout", "--detach", CODE_REVISION], check=True)
    if sources_revision(root) != CODE_REVISION:
        raise ValueError(f"Runtime source revision differs from {CODE_REVISION}: {root}")
    if not venv_python(root).is_file():
        subprocess.run(["uv", "venv", "--python", "3.11", str(root / ".venv")], check=True)
    pip = ["uv", "pip", "install", "--python", str(venv_python(root))]
    subprocess.run(pip + ["--index-url", "https://download.pytorch.org/whl/cu128", "torch==2.7.1"], check=True)
    subprocess.run(pip + list(DEPENDENCIES), check=True)
    for name, checksum in MODEL_FILES.items():
        path = root / name
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            pending = path.with_name(path.name + ".part")
            subprocess.run([
                "curl.exe" if os.name == "nt" else "curl",
                "-fL", "--retry", "3", "--continue-at", "-", "-o", str(pending),
                f"{MODEL_URL}/{name}?download=true",
            ], check=True)
            verify_checksum(pending, checksum)
            pending.rename(path)
        else:
            verify_checksum(path, checksum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=runtime_root())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        install(root)
        subprocess.run([
            str(venv_python(root)), "-B", str(Path(__file__).with_name("remove.py")),
            "--root", str(root), "doctor",
        ], check=True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Installation failed: {exc}\n")


if __name__ == "__main__":
    main()
