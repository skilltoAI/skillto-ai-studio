"""Validate a purchased archive in a private staging area. Never run package code."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import tomllib
import zipfile


def inspect_skill(root):
    skill = root / "SKILL.md"
    if not skill.is_file() or skill.stat().st_size > 1024 * 1024:
        raise ValueError("缺少有效的 SKILL.md。")
    text = skill.read_text("utf-8-sig")
    header = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.S)
    if not header or not re.search(r"^description:[ \t]*\S", header[1], re.M):
        raise ValueError("请检查技能说明和 frontmatter。")
    names = re.findall(r"^name:[ \t]*([a-z0-9]+(?:-[a-z0-9]+)*)[ \t]*$", header[1], re.M)
    if len(names) != 1 or len(names[0]) > 64 or len(re.findall(r"^name:", header[1], re.M)) != 1:
        raise ValueError("技能名无效。")
    return names[0]


def extract(archive, stage):
    total, paths = 0, set()
    with zipfile.ZipFile(archive) as package:
        if len(package.infolist()) > 2048:
            raise ValueError("文件过多。")
        for info in package.infolist():
            name = info.filename.rstrip("/")
            parts = name.split("/")
            kind = stat.S_IFMT(info.external_attr >> 16)
            if (info.orig_filename != info.filename or "\\" in name or ":" in name or
                    len(name) > 240 or name.casefold() in paths or info.flag_bits & 1 or
                    kind not in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG) or
                    any(not part or part.endswith((" ", ".")) or re.search(r'[\x00-\x1f<>"|?*]', part) or
                        re.match(r"(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)", part) for part in parts)):
                raise ValueError("ZIP 含不安全路径、链接或重复文件。")
            paths.add(name.casefold())
            total += info.file_size
            if total > 256 * 1024 * 1024:
                raise ValueError("ZIP 展开后超过 256 MiB。")
            target = stage.joinpath(*parts)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with package.open(info) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output)
    entries = list(stage.rglob("SKILL.md"))
    if len(entries) != 1:
        raise ValueError("每份交付必须包含一个 SKILL.md。")
    root = entries[0].parent
    name = inspect_skill(root)
    if root != stage and (root.name != name or root.parent not in (stage, stage / "skills")):
        raise ValueError("技能目录与名称不符。")
    readme = root / "README.md"
    if not readme.exists() and (stage / "README.md").is_file():
        shutil.copyfile(stage / "README.md", readme)
    if readme.is_file() and (readme.stat().st_size > 1024 * 1024 or not readme.read_text("utf-8-sig").strip()):
        raise ValueError("README 无效。")
    return root, name


def check_manifests(root):
    manifests = []
    for name in ("README.md", "requirements.txt", "pyproject.toml", "package.json"):
        entry = root / name
        if not entry.is_file():
            continue
        if entry.stat().st_size > 1024 * 1024:
            raise ValueError("说明或依赖清单过大。")
        text = entry.read_text("utf-8-sig")
        if name == "package.json" and not isinstance(json.loads(text), dict):
            raise ValueError("package.json 无效。")
        if name == "pyproject.toml":
            tomllib.loads(text)
        manifests.append(name)
    return manifests


def install(archive, expected, host, destination):
    if not destination:
        destination = (Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "skills"
                       if host == "claude" else Path.home() / ".agents" / "skills")
    dest = Path(destination).expanduser().resolve()
    with archive.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("安装前摘要校验失败。")
        dest.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".studio-skill-", dir=dest.parent) as scratch:
            stage = Path(scratch)
            root, name = extract(stream, stage)
            target = dest / name
            manifests = check_manifests(root)
            if any(p.name.casefold() == name.casefold() for p in dest.iterdir()):
                raise ValueError("目标存在同名技能，已保留原安装。")
            root.rename(target)
            found = [p for p in dest.iterdir() if p.name == name and p.is_dir() and
                     not p.is_symlink() and (p / "SKILL.md").is_file()]
            if len(found) != 1 or inspect_skill(found[0]) != name:
                raise ValueError("安装回读不匹配。")
            return dict(host=host, name=name, directory=str(target), manifests=manifests,
                        verified=True, host_reload_required=True)


if __name__ == "__main__":
    try:
        print(json.dumps(install(Path(sys.argv[1]), *sys.argv[2:])))
    except (OSError, zipfile.BadZipFile, UnicodeError, RuntimeError):
        sys.exit("STUDIO: 安装失败，请检查 ZIP、目录和文件编码。")
    except ValueError as error:
        sys.exit("STUDIO: " + str(error))
