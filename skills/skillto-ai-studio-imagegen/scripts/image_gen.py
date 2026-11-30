#!/usr/bin/env python3
"""Generate or edit one PNG per request via the APIKEY.FAN Images API."""

import argparse
import base64
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4


BASE = "https://api.apikey.fan/v1/images"
MODEL = "gpt-image-2.6-sunburst"
KEY_NAME = "IMAGE_GEN_API_KEY"
DEFAULT_SIZE = "1024x1024"
DEFAULT_QUALITY = "auto"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_key():
    key = os.getenv(KEY_NAME, "").strip()
    if not key and sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as environment:
                key = winreg.QueryValueEx(environment, KEY_NAME)[0].strip()
        except FileNotFoundError:
            pass
    if not key:
        raise ValueError(f"Set {KEY_NAME} in your local environment.")
    return key


def multipart(fields, images):
    boundary = uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for index, path in enumerate(images, 1):
        mime = mimetypes.guess_type(path.name)[0]
        parts.extend((
            (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; '
             f'filename="image-{index}{path.suffix.lower()}"\r\nContent-Type: {mime}\r\n\r\n').encode(),
            path.read_bytes(),
            b"\r\n",
        ))
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def response_events(response):
    if response.headers.get_content_type() != "text/event-stream":
        yield json.load(response)
        return
    lines = []
    for line in response:
        if line.startswith(b"data:"):
            lines.append(line[5:].strip())
        elif not line.strip() and lines:
            payload = b"\n".join(lines)
            if payload == b"[DONE]":
                return
            yield json.loads(payload)
            lines.clear()
    if lines and lines != [b"[DONE]"]:
        yield json.loads(b"\n".join(lines))


def final_png(response):
    for event in response_events(response):
        kind = event.get("type", "")
        if event.get("error") or kind in {"error", "response.failed"}:
            raise RuntimeError("APIKEY.FAN reported a generation error.")
        if "partial" in kind:
            continue
        result = event.get("b64_json") or (event.get("item") or {}).get("result")
        if not result and event.get("data"):
            result = event["data"][0].get("b64_json")
        if result:
            png = base64.b64decode(result, validate=True)
            if len(png) < 33 or not png.startswith(PNG_SIGNATURE) or png[12:16] != b"IHDR":
                raise RuntimeError("APIKEY.FAN returned an unexpected image format.")
            return png
    raise RuntimeError("APIKEY.FAN returned no completed image.")


def request_png(job, key):
    fields = {
        "model": MODEL, "prompt": job["prompt"], "size": job["size"],
        "quality": job["quality"], "stream": True, "n": 1,
        "response_format": "b64_json",
    }
    if job["background"]:
        fields["background"] = job["background"]
        fields["output_format"] = "png"
    endpoint = "generations"
    if job["images"]:
        endpoint = "edits"
        fields["stream"] = "true"
        data, content_type = multipart(fields, job["images"])
    else:
        data = json.dumps(fields).encode()
        content_type = "application/json"
    request = Request(f"{BASE}/{endpoint}", data=data, headers={
        "Authorization": f"Bearer {key}", "Content-Type": content_type,
        "Accept": "text/event-stream, application/json",
    })
    with build_opener(NoRedirect()).open(request, timeout=900) as response:
        try:
            return final_png(response)
        except (AttributeError, IndexError, TypeError, ValueError) as error:
            raise RuntimeError("APIKEY.FAN returned a malformed image response.") from error


def supports_transparency(png):
    if png[25] in (4, 6):
        return True
    offset = 8
    while offset + 12 <= len(png):
        chunk_size = int.from_bytes(png[offset:offset + 4], "big")
        chunk_type = png[offset + 4:offset + 8]
        if chunk_type == b"tRNS":
            return True
        if chunk_type == b"IDAT":
            break
        offset += 12 + chunk_size
    return False


def prepare_job(raw, root):
    prompt = raw["prompt"]
    size = raw.get("size", DEFAULT_SIZE)
    quality = raw.get("quality", DEFAULT_QUALITY)
    background = raw.get("background")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Each job requires a nonempty prompt.")
    if not isinstance(size, str) or not re.fullmatch(r"[1-9]\d{1,3}x[1-9]\d{1,3}", size):
        raise ValueError("Size must be specified as WIDTHxHEIGHT.")
    if quality not in ("auto", "low", "medium", "high") or background not in (None, "transparent"):
        raise ValueError("Unsupported quality or background option.")
    out = (root / raw["out"]).resolve()
    if out.suffix.lower() != ".png":
        raise ValueError("Output must be a .png file.")
    images = [(root / path).resolve(strict=True) for path in raw.get("images", [])]
    for path in images:
        if not path.is_file() or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError(f"Expected a local PNG, JPEG, or WebP input: {path}")
    if out in images:
        raise ValueError("The output path must differ from the input paths.")
    return {"prompt": prompt, "size": size, "quality": quality, "background": background,
            "out": out, "images": images}


def save_png(path, png, overwrite):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(png)
        if overwrite:
            temporary.replace(path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Validate locally without sending a request.")
    parser.add_argument("--overwrite", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "edit"):
        command = commands.add_parser(name)
        command.add_argument("--prompt", required=True)
        command.add_argument("--out", required=True)
        command.add_argument("--size", default=DEFAULT_SIZE)
        command.add_argument("--quality", default=DEFAULT_QUALITY, choices=("auto", "low", "medium", "high"))
        command.add_argument("--background", choices=("transparent",))
        command.add_argument("--image", dest="images", action="append", default=[], required=name == "edit")
    batch = commands.add_parser("generate-batch")
    batch.add_argument("--input", type=Path, required=True, help="JSONL manifest of image requests.")
    args = parser.parse_args()

    try:
        if args.command == "generate-batch":
            rows = args.input.read_text(encoding="utf-8-sig").splitlines()
            jobs = [prepare_job(json.loads(row), args.input.resolve().parent) for row in rows if row.strip()]
        else:
            jobs = [prepare_job(vars(args), Path.cwd())]
        if not jobs or len({job["out"] for job in jobs}) != len(jobs):
            raise ValueError("Provide at least one job and unique output paths.")
        inputs = {image for job in jobs for image in job["images"]}
        for job in jobs:
            out = job["out"]
            if out in inputs or out.is_dir() or (out.exists() and not args.overwrite):
                raise ValueError(f"Output unavailable. Choose a distinct, versioned path: {out}")
        if args.dry_run:
            for job in jobs:
                endpoint = "edits" if job["images"] else "generations"
                print(f'{MODEL} {job["size"]} {endpoint} -> {job["out"]}')
            return 0
        key = read_key()
        for job in jobs:
            png = request_png(job, key)
            if job["background"] == "transparent" and not supports_transparency(png):
                raise RuntimeError("The returned PNG has no transparency channel.")
            save_png(job["out"], png, args.overwrite)
            print(job["out"], flush=True)
    except HTTPError as error:
        print(f"APIKEY.FAN returned HTTP {error.code}. Check model access or request options before retrying.", file=sys.stderr)
        return 1
    except (URLError, TimeoutError):
        print("APIKEY.FAN network failure. A submitted request may already have been billed.", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError, OSError, RuntimeError) as error:
        print(f"Image generation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
