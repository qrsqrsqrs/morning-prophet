#!/usr/bin/env python3
"""Living photo: python3 animate.py input.jpg output.mp4 "50% 40%"
Seamless 6-8 second loop made from the source photo. Needs ffmpeg, Pillow and numpy."""
import argparse
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

FPS = 24
LIMIT = 3_000_000


def parse_focus(value):
    try:
        parts = value.replace(",", " ").split()
        if len(parts) == 1:
            parts *= 2
        if len(parts) != 2:
            raise ValueError
        xy = [float(p[:-1] if p.endswith("%") else p) / 100 for p in parts]
        if not all(math.isfinite(v) and 0 <= v <= 1 for v in xy):
            raise ValueError
        return xy
    except ValueError:
        raise argparse.ArgumentTypeError('focus must look like "50% 40%" (0 to 100)')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("focus", nargs="?", default="50% 50%", type=parse_focus)
    ap.add_argument("--seconds", type=int, default=7, choices=range(6, 9), metavar="6-8")
    ap.add_argument("--size", type=int, default=960, help="long side of the video, px")
    a = ap.parse_args()
    src, dst = Path(a.input), Path(a.output)
    if not src.is_file():
        sys.exit(f"ERROR: file not found: {src}")
    if src.resolve() == dst.resolve():
        sys.exit("ERROR: input and output are the same file")
    dst.parent.mkdir(parents=True, exist_ok=True)
    fx, fy = a.focus
    n = FPS * a.seconds

    with Image.open(src) as original:
        im = ImageOps.exif_transpose(original).convert("RGBA")
    w, h = im.size
    scale = a.size / max(w, h)
    ow = max(2, int(round(w * scale / 2)) * 2)
    oh = max(2, int(round(h * scale / 2)) * 2)
    # Keep the source at twice the output frame size for a smooth zoom.
    sw, sh = ow * 2, oh * 2
    im = im.resize((sw, sh), Image.LANCZOS)
    bg = Image.new("RGBA", im.size, (241, 228, 196, 255))
    bg.alpha_composite(im)
    im = bg.convert("RGB")

    yy, xx = np.mgrid[0:oh, 0:ow].astype(np.float32)
    radius = ((xx / max(1, ow - 1) - 0.5) ** 2 + (yy / max(1, oh - 1) - 0.5) ** 2) * 2
    radial = np.clip((radius - 0.15) / 0.85, 0, 1) ** 1.4
    rng = np.random.default_rng(7)
    # Monochrome grain cycles without revealing the loop seam.
    grain = [rng.normal(0, 2.2, (oh, ow, 1)).astype(np.float32) for _ in range(6)]

    def encode(path, crf):
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{ow}x{oh}", "-r", str(FPS), "-i", "-", "-an",
               "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for i in range(n):
                phase = 2 * math.pi * i / n
                p = 0.5 - 0.5 * math.cos(phase)
                zoom = 1 + 0.14 * p
                cw, ch = sw / zoom, sh / zoom
                # The camera zooms toward focus and drifts slightly toward it.
                left = (sw - cw) * (0.5 + (fx - 0.5) * (0.5 + 0.5 * p))
                top = (sh - ch) * (0.5 + (fy - 0.5) * (0.5 + 0.5 * p))
                frame = im.transform((ow, oh), Image.Transform.AFFINE,
                                     (cw / ow, 0, left, 0, ch / oh, top),
                                     resample=Image.Resampling.BICUBIC)
                arr = np.asarray(frame, dtype=np.float32)
                flicker = 1 + 0.018 * math.sin(phase) + 0.010 * math.sin(5 * phase)
                vignette = 1 - (0.12 + 0.13 * p) * radial
                arr = arr * (flicker * vignette)[..., None] + grain[i % len(grain)]
                proc.stdin.write(np.clip(arr + 0.5, 0, 255).astype(np.uint8).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read().decode(errors="replace")
        if proc.wait():
            sys.exit("ERROR ffmpeg: " + err.strip()[-2000:])

    with tempfile.TemporaryDirectory(prefix=".animate-", dir=str(dst.parent)) as td:
        out = Path(td) / "out.mp4"
        for crf in (25, 29, 33, 37):
            encode(out, crf)
            if out.stat().st_size <= LIMIT:
                break
        else:
            sys.exit("ERROR: video is larger than 3 MB, reduce --size")
        shutil.move(str(out), str(dst))
    print(f"done: {dst} ({a.seconds} s, {ow}x{oh}, {dst.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
