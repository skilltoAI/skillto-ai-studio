"""Preview or remove burned-in video overlays with the official MiniMax-Remover model."""

import argparse
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from fractions import Fraction
import json
import math
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile

from runtime import MODEL_FILES, runtime_root, venv_python


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    rate: Fraction
    frames: int


def probe(path):
    if not path.is_file():
        raise ValueError(f"Video file not found: {path}")
    data = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
        "-show_frames", "-show_entries",
        "stream=width,height,avg_frame_rate,r_frame_rate,time_base:stream_side_data=rotation:frame=best_effort_timestamp",
        "-of", "json", str(path),
    ])
    metadata = json.loads(data)
    streams = metadata.get("streams", [])
    timestamps = [frame.get("best_effort_timestamp") for frame in metadata.get("frames", [])]
    if not streams or not timestamps or None in timestamps:
        raise ValueError(f"Cannot read video frames and timestamps: {path}")
    stream = streams[0]
    clock = Fraction(stream["time_base"])
    rate = Fraction(stream["r_frame_rate"])
    if not rate:
        raise ValueError(f"Cannot determine frame rate: {path}")
    ticks_per_frame = 1 / (rate * clock)
    first = int(timestamps[0])
    if any(abs(int(pts) - first - index * ticks_per_frame) > 1 for index, pts in enumerate(timestamps)):
        raise ValueError(f"Variable frame rate: {path}. Convert to constant frame rate before preparing masks.")
    width, height = stream["width"], stream["height"]
    rotation = int(next((item["rotation"] for item in stream.get("side_data_list", []) if "rotation" in item), 0))
    if rotation % 180 == 90:
        width, height = height, width
    return VideoInfo(width, height, rate, len(timestamps))


@contextmanager
def pipe(command, *, write=False):
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(
            command, stderr=errors,
            stdin=subprocess.PIPE if write else subprocess.DEVNULL,
            stdout=subprocess.DEVNULL if write else subprocess.PIPE,
        )
        stream = process.stdin if write else process.stdout
        try:
            yield stream
            stream.close()
            if process.wait():
                errors.seek(0)
                raise RuntimeError(errors.read().decode(errors="replace").strip() or f"{command[0]} failed")
        except BrokenPipeError as exc:
            process.wait(timeout=10)
            errors.seek(0)
            raise RuntimeError(errors.read().decode(errors="replace").strip() or "FFmpeg pipe closed") from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            try:
                stream.close()
            except BrokenPipeError:
                pass


def decode(path, pix_format):
    return pipe([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0",
        "-an", "-fps_mode", "passthrough", "-pix_fmt", pix_format, "-f", "rawvideo",
        "-threads:v", "1", "pipe:1",
    ])


def encode(source, target, info, preview):
    codec = ["-c:v", "libx264", "-preset", "fast", "-crf", "17"]
    pixel_format = "yuv420p" if info.width % 2 == info.height % 2 == 0 else "yuv444p"
    audio = [] if preview else ["-i", str(source)]
    mapping = ["-map", "0:v:0"] + ([] if preview else ["-map", "1:a?", "-c:a", "aac", "-b:a", "192k"])
    return pipe([
        "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-video_size", f"{info.width}x{info.height}", "-framerate", str(info.rate), "-i", "pipe:0",
        *audio, *mapping, *codec, "-pix_fmt", pixel_format, "-movflags", "+faststart", str(target),
    ], write=True)


def read_frame(stream, shape, np):
    size = math.prod(shape)
    raw = stream.read(size)
    if len(raw) != size:
        raise RuntimeError("FFmpeg returned fewer frames than expected")
    return np.frombuffer(raw, dtype=np.uint8).reshape(shape)


def rectangles(values, info):
    result = []
    for value in values:
        try:
            parts = [int(part) for part in value.split(",")]
        except ValueError:
            raise ValueError(f"Use integer X,Y,W,H[,FIRST,END] for --rect: {value}") from None
        if len(parts) == 4:
            parts += [0, info.frames]
        if len(parts) != 6:
            raise ValueError(f"Use X,Y,W,H[,FIRST,END] for --rect: {value}")
        x, y, width, height, first, end = parts
        if not (0 <= x < x + width <= info.width and 0 <= y < y + height <= info.height
                and 0 <= first < end <= info.frames):
            raise ValueError(f"Rectangle or frame range exceeds the source: {value}")
        result.append(parts)
    return result


class Remover:
    def __init__(self, root):
        import torch

        if not torch.cuda.is_available():
            raise RuntimeError("MiniMax-Remover requires an available NVIDIA CUDA GPU.")
        missing = [name for name in MODEL_FILES if not (root / name).is_file()]
        if missing:
            raise ValueError(f"Run runtime.py for {root}. Missing: {', '.join(missing)}")
        sys.path.insert(0, str(root))
        from diffusers import AutoencoderKLWan, UniPCMultistepScheduler
        from pipeline_minimax_remover import Minimax_Remover_Pipeline
        from transformer_minimax_remover import Transformer3DModel

        self.torch = torch
        options = {"torch_dtype": torch.float16, "local_files_only": True}
        self.model = Minimax_Remover_Pipeline(
            vae=AutoencoderKLWan.from_pretrained(root / "vae", **options),
            transformer=Transformer3DModel.from_pretrained(root / "transformer", **options),
            scheduler=UniPCMultistepScheduler.from_pretrained(root / "scheduler", local_files_only=True),
        ).to("cuda:0")
        self.model.set_progress_bar_config(disable=True)

    def repair(self, frames, masks, args, size):
        import numpy as np
        from PIL import Image

        width, height = size
        pixel_values = np.stack([np.asarray(Image.fromarray(frame).resize(size, Image.Resampling.BILINEAR))
                                 for frame in frames])
        # BOX preserves thin strokes when downsizing the mask.
        binary = np.stack([np.asarray(mask.resize(size, Image.Resampling.BOX)) > 0
                           for mask in masks])
        length = len(frames)
        extra = (1 - length) % 4
        if extra:
            pixel_values = np.concatenate((pixel_values, np.repeat(pixel_values[-1:], extra, axis=0)))
            binary = np.concatenate((binary, np.repeat(binary[-1:], extra, axis=0)))
        tensor = self.torch.from_numpy
        frames_out = self.model(
            images=tensor(pixel_values).float().div_(127.5).sub_(1.0),
            masks=tensor(binary[..., None]).float(), width=width, height=height,
            num_frames=len(pixel_values), num_inference_steps=args.steps, iterations=1,
            generator=self.torch.Generator(device="cuda:0").manual_seed(args.seed),
            output_type="pil",
        ).frames[0]
        return frames_out[:length]


def publish(staged, output):
    if os.name == "nt":
        staged.rename(output)
    else:
        os.link(staged, output)


def process(args, root):
    import numpy as np
    from PIL import Image
    from scipy.ndimage import maximum_filter

    source, output = args.input.resolve(), args.output.absolute()
    if output.suffix.lower() != ".mp4" or output.exists() or not output.parent.is_dir():
        raise ValueError("Output must be a new .mp4 in an existing directory.")
    info = probe(source)
    w, h = info.width, info.height
    rects = rectangles(args.rect or [], info)
    still = None
    if args.mask_image:
        with Image.open(args.mask_image) as image:
            if image.size != (w, h):
                raise ValueError("Mask image dimensions must match the displayed source video.")
            still = np.asarray(image.convert("L"))
    if args.mask_video and probe(args.mask_video) != info:
        raise ValueError("Mask video must match source dimensions, constant frame rate and frame count.")
    if args.command == "run":
        if args.window % 4 != 1 or not 9 <= args.window <= 81:
            raise ValueError("--window must be 4n+1 from 9 to 81.")
        ratio = min(1, args.max_edge / max(w, h))
        size = tuple(max(16, round(dim * ratio / 16) * 16) for dim in (w, h))
    preview = args.command == "preview"
    remover = None
    with tempfile.TemporaryDirectory(prefix=".minimax-", dir=output.parent) as work, ExitStack() as inputs:
        staged = Path(work) / "result.mp4"
        rgb = inputs.enter_context(decode(source, "rgb24"))
        matte = inputs.enter_context(decode(args.mask_video.resolve(), "gray")) if args.mask_video else None
        any_mask = False

        def next_frame(index):
            nonlocal any_mask
            frame = read_frame(rgb, (h, w, 3), np)
            mask = read_frame(matte, (h, w), np) if matte else still
            if mask is None:
                mask = np.zeros((h, w), dtype=np.uint8)
                for x, y, width, height, first, end in rects:
                    if first <= index < end:
                        mask[y:y + height, x:x + width] = 255
            mask = mask > 20
            marked = bool(mask.any())
            if marked and args.padding:
                mask = maximum_filter(mask, size=2 * args.padding + 1)
            any_mask |= marked
            return frame, Image.fromarray(mask.astype(np.uint8) * 255), marked

        with encode(source, staged, info, preview) as writer:
            if preview:
                red = Image.new("RGB", (w, h), (255, 35, 35))
                overlay = [round(value * 0.42) for value in range(256)]
                for index in range(info.frames):
                    frame, mask, _ = next_frame(index)
                    writer.write(Image.composite(red, Image.fromarray(frame), mask.point(overlay)).tobytes())
            else:
                # Two neighbouring windows share eight context frames. Each writes half the overlap.
                overlap = 8
                if args.window == 9:
                    overlap = 4
                half = overlap // 2
                read_count = emitted = 0
                window = []
                while emitted < info.frames:
                    while len(window) < args.window and read_count < info.frames:
                        window.append(next_frame(read_count))
                        read_count += 1
                    end = len(window) if read_count == info.frames else len(window) - half
                    start = 0 if emitted == 0 else half
                    repaired = None
                    if any(item[2] for item in window[start:end]):
                        if remover is None:
                            remover = Remover(root)
                        repaired = remover.repair([item[0] for item in window], [item[1] for item in window], args, size)
                    for index in range(start, end):
                        frame, mask, marked = window[index]
                        if marked:
                            result = repaired[index].resize((w, h), Image.Resampling.LANCZOS)
                            frame = Image.composite(result, Image.fromarray(frame), mask)
                        writer.write(frame.tobytes())
                    emitted += end - start
                    print(f"Frames {emitted}/{info.frames}", file=sys.stderr, flush=True)
                    window = window[-overlap:]
        if not any_mask:
            raise ValueError("The mask is empty across the entire video.")
        if probe(staged) != info:
            raise RuntimeError("Output frame count, dimensions or frame rate differ from the source.")
        publish(staged, output)
    print(output)


def limited_integer(minimum, maximum):
    def parse(value):
        number = int(value)
        if not minimum <= number <= maximum:
            raise argparse.ArgumentTypeError(f"Choose an integer from {minimum} to {maximum}.")
        return number
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=runtime_root())
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("doctor", help="Load the installed model and check CUDA")
    for command in ("preview", "run"):
        job = subparsers.add_parser(command)
        job.add_argument("--input", type=Path, required=True)
        job.add_argument("--output", type=Path, required=True)
        masks = job.add_mutually_exclusive_group(required=True)
        masks.add_argument("--rect", action="append", metavar="X,Y,W,H[,FIRST,END]")
        masks.add_argument("--mask-image", type=Path)
        masks.add_argument("--mask-video", type=Path)
        job.add_argument("--padding", type=limited_integer(0, 64), default=4)
        if command == "run":
            job.add_argument("--window", type=int, default=33)
            job.add_argument("--max-edge", type=limited_integer(128, 832), default=640)
            job.add_argument("--steps", type=limited_integer(1, 50), default=12)
            job.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    root = args.root.resolve()
    interpreter = venv_python(root)
    if not interpreter.is_file():
        parser.exit(1, f"Runtime missing at {root}. Run runtime.py first.\n")
    if Path(sys.prefix).resolve() != interpreter.parent.parent.resolve():
        return subprocess.call([str(interpreter), "-B", str(Path(__file__).resolve()), *sys.argv[1:]])
    try:
        if args.command == "doctor":
            missing_tools = [name for name in ("ffmpeg", "ffprobe") if not shutil.which(name)]
            if missing_tools:
                raise ValueError(f"Required media tools missing: {', '.join(missing_tools)}")
            model = Remover(root)
            print(f"MiniMax-Remover loaded on {model.torch.cuda.get_device_name(0)}")
        else:
            process(args, root)
    except (OSError, ValueError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"MiniMax-Remover: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
