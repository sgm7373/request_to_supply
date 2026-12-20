"""Create a realistic, deliberately flawed supplier sample for the demo.

Plants known problems so you can show Triage catching them:
  3 exact duplicates, 2 near duplicates, 3 blurry, 2 low resolution,
  1 corrupt file, 2 photos with GPS in EXIF, 1 short low fps video,
  a manifest missing the consent_id column and with blank fields.

Usage:  python scripts/make_demo_sample.py  [output_folder]
"""
from __future__ import annotations

import csv
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "demo_data" / "sample_supplier_A"


def scene(seed: int, w: int = 1920, h: int = 1080) -> np.ndarray:
    """A busy synthetic 'countertop' frame: gradient, objects, edges, texture."""
    rng = np.random.default_rng(seed)
    base = np.linspace(rng.integers(40, 120), rng.integers(140, 230), w, dtype=np.float32)
    img = np.repeat(np.tile(base, (h, 1))[:, :, None], 3, axis=2).astype(np.uint8)
    img = cv2.add(img, np.full_like(img, tuple(int(x) for x in rng.integers(0, 60, 3))))
    for _ in range(40):
        color = tuple(int(c) for c in rng.integers(0, 255, 3))
        kind = rng.integers(0, 3)
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        if kind == 0:
            cv2.circle(img, (x, y), int(rng.integers(20, 160)), color, -1, cv2.LINE_AA)
        elif kind == 1:
            cv2.rectangle(img, (x, y), (x + int(rng.integers(40, 400)), y + int(rng.integers(40, 300))),
                          color, -1, cv2.LINE_AA)
        else:
            cv2.line(img, (x, y), (int(rng.integers(0, w)), int(rng.integers(0, h))), color,
                     int(rng.integers(2, 10)), cv2.LINE_AA)
    noise = rng.integers(0, 25, img.shape, dtype=np.uint8)
    return cv2.add(img, noise)


def save_jpg(arr: np.ndarray, path: Path, gps: bool = False, quality: int = 90) -> None:
    img = Image.fromarray(arr[:, :, ::-1])
    exif = img.getexif()
    exif[0x0110] = "DemoCam X1"  # camera model
    if gps:
        gps_ifd = exif.get_ifd(0x8825)
        gps_ifd.update({1: "N", 2: (13.0, 45.0, 22.0), 3: "E", 4: (100.0, 30.0, 5.0)})
    img.save(path, "JPEG", quality=quality, exif=exif.tobytes())


def make_video(path: Path, seed: int, w: int, h: int, fps: float, seconds: float) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    frame = cv2.resize(scene(seed), (w, h))
    for i in range(int(fps * seconds)):
        shifted = np.roll(frame, i * 6, axis=1)  # camera pan
        writer.write(shifted)
    writer.release()


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    names: list[str] = []

    for i in range(18):  # good frames
        n = f"kitchen_{i:03d}.jpg"
        save_jpg(scene(i), OUT / n, gps=i in (4, 11))
        names.append(n)

    for i in (2, 7, 13):  # exact duplicates under new names
        n = f"kitchen_{i:03d}_copy.jpg"
        shutil.copy(OUT / f"kitchen_{i:03d}.jpg", OUT / n)
        names.append(n)

    for i in (5, 9):  # near duplicates: brightened and recompressed
        arr = cv2.convertScaleAbs(scene(i), alpha=1.05, beta=8)
        n = f"kitchen_{i:03d}_v2.jpg"
        save_jpg(arr, OUT / n, quality=75)
        names.append(n)

    for i in range(3):  # blurry
        n = f"kitchen_blur_{i}.jpg"
        save_jpg(cv2.GaussianBlur(scene(100 + i), (0, 0), 9), OUT / n)
        names.append(n)

    for i in range(2):  # low resolution
        n = f"kitchen_small_{i}.jpg"
        save_jpg(scene(200 + i, 640, 360), OUT / n)
        names.append(n)

    (OUT / "kitchen_broken.jpg").write_bytes(b"\xff\xd8\xff\xe0 this file was cut off")
    names.append("kitchen_broken.jpg")

    make_video(OUT / "pov_clip_01.mp4", 300, 1920, 1080, 30, 3)
    make_video(OUT / "pov_clip_02.mp4", 301, 960, 540, 10, 1.5)
    names += ["pov_clip_01.mp4", "pov_clip_02.mp4"]

    # manifest: no consent_id column, some blank locations, two files not listed
    with (OUT / "manifest.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["filename", "capture_date", "location", "device"])
        for k, n in enumerate(names[:-2]):
            w.writerow([n, "2026-11-02", "" if k % 6 == 0 else "Bangkok, TH", "DemoCam X1"])

    shutil.copy(ROOT / "demo_data" / "licenses" / "risky_research.txt", OUT / "terms.txt")
    print(f"Demo sample written to {OUT} ({len(names)} media files)")


if __name__ == "__main__":
    main()
