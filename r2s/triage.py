"""Triage: automatic quality report for a supplier's sample folder.

Checks run per file, then roll up into a scorecard and a decision:
  integrity      file opens / decodes
  resolution     meets the minimum the customer asked for
  blur           Laplacian variance (images and sampled video frames)
  duplicates     exact (md5) and near (perceptual hash)
  privacy        faces detected, GPS coordinates in EXIF
  metadata       manifest present and complete, license file present
  video          duration, fps, resolution
"""
from __future__ import annotations

import csv
import hashlib
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import imagehash
import numpy as np
from PIL import ExifTags, Image

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
MANIFEST_NAMES = {"manifest.csv", "metadata.csv", "index.csv"}
LICENSE_NAMES = {"license", "license.txt", "license.md", "terms.txt", "terms.md"}
REQUIRED_MANIFEST_FIELDS = ["filename", "capture_date", "location", "consent_id", "device"]


@dataclass
class TriageConfig:
    min_width: int = 1280
    min_height: int = 720
    blur_threshold: float = 60.0      # Laplacian variance below this = blurry
    near_dup_distance: int = 6        # phash Hamming distance
    min_fps: float = 24.0
    min_duration_s: float = 2.0
    detect_faces: bool = True


@dataclass
class FileResult:
    name: str
    kind: str
    ok: bool = True
    width: int = 0
    height: int = 0
    blur: float | None = None
    faces: int = 0
    gps: bool = False
    fps: float | None = None
    duration_s: float | None = None
    issues: list[str] = field(default_factory=list)


@dataclass
class TriageReport:
    folder: str
    files: list[FileResult]
    exact_dupes: list[list[str]]
    near_dupes: list[list[str]]
    manifest_found: bool
    manifest_missing_fields: list[str]
    manifest_incomplete_rows: int
    manifest_unlisted_files: list[str]
    license_found: bool
    scores: dict
    overall: float
    decision: str
    reasons: list[str]
    seconds: float

    def to_dict(self) -> dict:
        return asdict(self)


_face_model = None
FACE_CHECK_AVAILABLE = True


def _faces(gray: np.ndarray) -> int:
    """Count frontal faces. Returns 0 (and marks the check unavailable) if the
    OpenCV build has no Haar cascade files."""
    global _face_model, FACE_CHECK_AVAILABLE
    if not FACE_CHECK_AVAILABLE:
        return 0
    if _face_model is None:
        path = Path(getattr(cv2, "data", None).haarcascades if hasattr(cv2, "data") else "") \
            / "haarcascade_frontalface_default.xml"
        model = cv2.CascadeClassifier(str(path)) if path.exists() else None
        if model is None or model.empty():
            FACE_CHECK_AVAILABLE = False
            return 0
        _face_model = model
    found = _face_model.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=6,
                                         minSize=(40, 40))
    return len(found)


def _blur(gray: np.ndarray) -> float:
    # resize so the score is comparable across resolutions
    h, w = gray.shape[:2]
    scale = 640 / max(h, w)
    if scale < 1:
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _has_gps(img: Image.Image) -> bool:
    try:
        exif = img.getexif()
        gps = exif.get_ifd(0x8825)
        return bool(gps)
    except Exception:
        return False


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_image(path: Path, cfg: TriageConfig, hashes: dict) -> FileResult:
    r = FileResult(name=path.name, kind="image")
    try:
        with Image.open(path) as img:
            img.load()
            r.width, r.height = img.size
            r.gps = _has_gps(img)
            hashes[path.name] = imagehash.phash(img.convert("RGB"))
            rgb = np.asarray(img.convert("RGB"))
    except Exception:
        r.ok = False
        r.issues.append("corrupt or unreadable")
        return r
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    r.blur = round(_blur(gray), 1)
    if cfg.detect_faces:
        r.faces = _faces(gray)
    _flag_common(r, cfg)
    return r


def _check_video(path: Path, cfg: TriageConfig, hashes: dict) -> FileResult:
    r = FileResult(name=path.name, kind="video")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        r.ok = False
        r.issues.append("corrupt or unreadable")
        return r
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    r.width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    r.height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    r.fps = round(fps, 2)
    r.duration_s = round(frames / fps, 2) if fps else 0.0
    blurs, faces = [], 0
    for idx in np.linspace(0, max(frames - 1, 0), num=min(5, max(frames, 1))).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurs.append(_blur(gray))
        if cfg.detect_faces:
            faces = max(faces, _faces(gray))
        if path.name not in hashes:
            hashes[path.name] = imagehash.phash(Image.fromarray(frame[:, :, ::-1]))
    cap.release()
    if not blurs:
        r.ok = False
        r.issues.append("no decodable frames")
        return r
    r.blur = round(float(np.median(blurs)), 1)
    r.faces = faces
    if r.fps and r.fps < cfg.min_fps:
        r.issues.append(f"low fps ({r.fps})")
    if r.duration_s is not None and r.duration_s < cfg.min_duration_s:
        r.issues.append(f"too short ({r.duration_s}s)")
    _flag_common(r, cfg)
    return r


def _flag_common(r: FileResult, cfg: TriageConfig) -> None:
    if r.width < cfg.min_width or r.height < cfg.min_height:
        r.issues.append(f"below min resolution ({r.width}x{r.height})")
    if r.blur is not None and r.blur < cfg.blur_threshold:
        r.issues.append(f"blurry (score {r.blur})")
    if r.faces:
        r.issues.append(f"{r.faces} face(s) detected")
    if r.gps:
        r.issues.append("GPS location in EXIF")


def _group(pairs: list[tuple[str, str]]) -> list[list[str]]:
    """Union find over duplicate pairs."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in pairs:
        parent[find(a)] = find(b)
    groups: dict[str, list[str]] = {}
    for x in parent:
        groups.setdefault(find(x), []).append(x)
    return [sorted(g) for g in groups.values() if len(g) > 1]


def _manifest(folder: Path, media: list[str]):
    path = next((p for p in folder.iterdir() if p.name.lower() in MANIFEST_NAMES), None)
    if path is None:
        return False, list(REQUIRED_MANIFEST_FIELDS), 0, media
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        rows = list(csv.DictReader(f))
    fields = [c.strip().lower() for c in (rows[0].keys() if rows else [])]
    missing = [c for c in REQUIRED_MANIFEST_FIELDS if c not in fields]
    present = [c for c in REQUIRED_MANIFEST_FIELDS if c in fields]
    incomplete = 0
    listed = set()
    for row in rows:
        norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        listed.add(norm.get("filename", ""))
        if any(not norm.get(c) for c in present):
            incomplete += 1
    unlisted = [m for m in media if m not in listed]
    return True, missing, incomplete, unlisted


def run(folder: str | Path, cfg: TriageConfig | None = None) -> TriageReport:
    cfg = cfg or TriageConfig()
    folder = Path(folder)
    t0 = time.time()
    media = sorted(p for p in folder.rglob("*")
                   if p.is_file() and p.suffix.lower() in IMAGE_EXT | VIDEO_EXT)
    hashes: dict = {}
    results: list[FileResult] = []
    md5s: dict[str, list[str]] = {}
    for p in media:
        md5s.setdefault(_md5(p), []).append(p.name)
        if p.suffix.lower() in IMAGE_EXT:
            results.append(_check_image(p, cfg, hashes))
        else:
            results.append(_check_video(p, cfg, hashes))

    exact = [sorted(v) for v in md5s.values() if len(v) > 1]
    exact_names = {n for g in exact for n in g}
    names = list(hashes)
    near_pairs = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if hashes[a] - hashes[b] <= cfg.near_dup_distance:
                # skip pairs that are byte identical (already counted)
                if not (a in exact_names and b in exact_names and
                        any(a in g and b in g for g in exact)):
                    near_pairs.append((a, b))
    near = _group(near_pairs)

    for r in results:
        if r.name in exact_names:
            r.issues.append("exact duplicate")
        if any(r.name in g for g in near):
            r.issues.append("near duplicate")

    m_found, m_missing, m_incomplete, m_unlisted = _manifest(folder, [p.name for p in media])
    lic_found = any(p.name.lower() in LICENSE_NAMES for p in folder.iterdir())

    n = max(len(results), 1)
    readable = [r for r in results if r.ok]
    dup_files = len(exact_names | {x for g in near for x in g})
    # count each duplicate group's extras, not the first copy
    dup_extras = sum(len(g) - 1 for g in exact) + sum(len(g) - 1 for g in near)
    scores = {
        "integrity": len(readable) / n,
        "resolution": sum(1 for r in readable if not any("resolution" in i for i in r.issues)) / n,
        "sharpness": sum(1 for r in readable if not any("blurry" in i for i in r.issues)) / n,
        "uniqueness": 1 - dup_extras / n,
        "privacy": sum(1 for r in results if not r.faces and not r.gps) / n,
        "metadata": (0.0 if not m_found else
                     max(0.0, 1 - len(m_missing) / len(REQUIRED_MANIFEST_FIELDS)
                         - 0.5 * m_incomplete / n - 0.5 * len(m_unlisted) / n)),
        "licensing_docs": 1.0 if lic_found else 0.0,
    }
    scores = {k: round(max(0.0, min(1.0, v)), 3) for k, v in scores.items()}
    weights = {"integrity": 0.15, "resolution": 0.15, "sharpness": 0.15, "uniqueness": 0.15,
               "privacy": 0.15, "metadata": 0.15, "licensing_docs": 0.10}
    overall = round(100 * sum(weights[k] * scores[k] for k in weights), 1)

    # Gates, not just an average: one serious problem should not hide behind good scores.
    blockers, warnings = [], []
    bad = n - len(readable)
    if scores["integrity"] < 0.9:
        blockers.append(f"{bad} of {n} files unreadable")
    elif bad:
        warnings.append(f"{bad} unreadable file(s)")
    if scores["uniqueness"] < 0.8:
        blockers.append(f"{dup_files} files involved in duplicates (padding risk)")
    elif dup_extras:
        warnings.append(f"{dup_files} files involved in duplicates; dedupe before pricing")
    if scores["privacy"] < 1:
        n_priv = sum(1 for r in results if r.faces or r.gps)
        warnings.append(f"{n_priv} file(s) with faces or GPS; needs consent check or redaction")
    if not lic_found:
        warnings.append("no license or terms file in the sample")
    if not m_found:
        blockers.append("no manifest; provenance cannot be verified")
    else:
        if "consent_id" in m_missing:
            warnings.append("manifest has no consent_id; consent cannot be traced per file")
        other = [f for f in m_missing if f != "consent_id"]
        if other:
            warnings.append(f"manifest missing fields: {', '.join(other)}")
        if m_incomplete:
            warnings.append(f"{m_incomplete} manifest rows with blank fields")
        if m_unlisted:
            warnings.append(f"{len(m_unlisted)} files not listed in manifest")
    if scores["sharpness"] < 0.95:
        warnings.append(f"{sum(1 for r in readable if any('blurry' in i for i in r.issues))} blurry item(s)")
    if scores["resolution"] < 0.95:
        warnings.append(f"{sum(1 for r in readable if any('resolution' in i for i in r.issues))} "
                        "item(s) below required resolution")
    spec_viol = sum(1 for r in results if any(("fps" in i) or ("short" in i) for i in r.issues))
    if spec_viol:
        warnings.append(f"{spec_viol} video(s) violate fps or duration spec")

    if blockers or overall < 65:
        decision = "REJECT"
    elif warnings or overall < 85:
        decision = "REVIEW"
    else:
        decision = "PASS"
    reasons = [f"BLOCKER: {b}" for b in blockers] + warnings

    return TriageReport(
        folder=str(folder), files=results, exact_dupes=exact, near_dupes=near,
        manifest_found=m_found, manifest_missing_fields=m_missing,
        manifest_incomplete_rows=m_incomplete, manifest_unlisted_files=m_unlisted,
        license_found=lic_found, scores=scores, overall=overall, decision=decision,
        reasons=reasons, seconds=round(time.time() - t0, 2),
    )
