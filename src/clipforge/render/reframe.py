"""Face-aware 9:16 crop planning."""

from __future__ import annotations

from pathlib import Path
from statistics import median
from typing import Any

from ..config import FACE_MODEL_PATH, AppConfig


def _detector(width: int, height: int):
    import cv2

    if not FACE_MODEL_PATH.exists():
        raise FileNotFoundError(f"face model missing: {FACE_MODEL_PATH}")
    factory = getattr(cv2, "FaceDetectorYN_create", None) or getattr(cv2.FaceDetectorYN, "create", None)
    if factory is None:
        raise RuntimeError("OpenCV build has no FaceDetectorYN")
    return factory(str(FACE_MODEL_PATH), "", (width, height), 0.6, 0.3, 5000)


def detect_face_center(source: Path, start: float, end: float, width: int, height: int) -> tuple[float | None, int]:
    """Sample the clip at ~2 fps and return the dominant face center x and face count."""
    clusters, faces = face_clusters(source, start, end, width, height)
    if not clusters:
        return None, 0
    best = max(clusters, key=lambda cluster: (len(cluster), -abs(median(cluster) - width / 2)))
    return float(median(best)), faces


def face_clusters(source: Path, start: float, end: float, width: int, height: int) -> tuple[list[list[float]], int]:
    """Return x-clusters of the largest face per sampled frame."""
    import cv2

    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        return None, 0
    detector = _detector(width, height)
    centers: list[float] = []
    step = 0.5
    t = max(0.0, start)
    try:
        while t < end:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok:
                break
            if frame.shape[1] != width or frame.shape[0] != height:
                detector.setInputSize((frame.shape[1], frame.shape[0]))
            _, faces = detector.detect(frame)
            if faces is not None and len(faces):
                # FaceDetectorYN returns x, y, w, h in the first four columns.
                best = max(faces, key=lambda f: float(f[2]) * float(f[3]))
                centers.append(float(best[0]) + float(best[2]) / 2.0)
            t += step
    finally:
        cap.release()
    if not centers:
        return [], 0

    # Two-person podcasts often alternate the largest face. Group samples by x
    # so a static crop can target one speaker or fall back to a full-frame fit.
    clusters: list[list[float]] = []
    for center in sorted(centers):
        if clusters and abs(center - median(clusters[-1])) <= width * 0.12:
            clusters[-1].append(center)
        else:
            clusters.append([center])
    return clusters, len(centers)


def crop_for_clip(
    source: Path,
    meta: dict[str, Any],
    start: float,
    end: float,
    config: AppConfig,
    *,
    crop_x: float | None = None,
) -> dict[str, Any]:
    width = int(meta.get("width") or 0)
    height = int(meta.get("height") or 0)
    rotation = abs(int(meta.get("rotation") or 0)) % 180
    if width <= 0 or height <= 0:
        raise ValueError("source metadata is missing width/height")

    target_w = int(config.render.width)
    target_h = int(config.render.height)
    if rotation == 90:
        # Rotated sources are safer with a centered pad/crop than a guessed face track.
        return {"mode": "pad", "w": width, "h": height, "x": 0, "y": 0, "faces": 0, "method": "rotation-pad"}

    crop_w = int(round(height * target_w / target_h))
    crop_w = max(2, crop_w - (crop_w % 2))
    if crop_w >= width:
        return {"mode": "pad", "w": width, "h": height, "x": 0, "y": 0, "faces": 0, "method": "pad"}

    clusters, faces = face_clusters(source, start, end, width, height)
    significant = [c for c in clusters if len(c) >= max(2, int(faces * 0.2))]
    top_share = max((len(c) for c in clusters), default=0) / max(1, faces)
    if (
        crop_x is None
        and len(significant) >= 2
        and top_share < 0.65
        and abs(median(significant[0]) - median(significant[-1])) > width * 0.2
    ):
        # Multiple speakers across the clip: a narrow crop would cut one off.
        return {"mode": "fit", "w": width, "h": height, "x": 0, "y": 0, "faces": faces, "method": "multi-face-fit"}
    if crop_x is not None:
        x = float(crop_x)
        method = "manual"
    elif clusters:
        best = max(clusters, key=lambda cluster: (len(cluster), -abs(median(cluster) - width / 2)))
        x = float(median(best)) - crop_w / 2.0
        method = "face"
    else:
        x = (width - crop_w) / 2.0
        method = "center"
    x = max(0.0, min(float(width - crop_w), x))
    return {
        "mode": "crop",
        "w": crop_w,
        "h": height,
        "x": int(round(x)),
        "y": 0,
        "faces": faces,
        "method": method,
    }


def build_filter(crop: dict[str, Any], config: AppConfig) -> str:
    width = int(config.render.width)
    height = int(config.render.height)
    fps = int(config.render.fps)
    if crop.get("mode") == "fit":
        return (
            "split=2[bg][fg];"
            f"[bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=20:5[bg2];"
            f"[fg]scale={width}:-2:flags=lanczos[fg2];"
            f"[bg2][fg2]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps}"
        )
    if crop.get("mode") == "pad":
        return (
            f"scale={width}:-2:flags=lanczos,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
            f"setsar=1,fps={fps}"
        )
    return (
        f"crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']},"
        f"scale={width}:{height}:flags=lanczos,setsar=1,fps={fps}"
    )
