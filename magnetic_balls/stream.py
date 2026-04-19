"""
Stream runner: pull frames from a live source and run detection on each.

SAM 3 is loaded ONCE at startup and kept in memory across frames.

The source (camera, stream, file, folder) is configured **declaratively in the
YAML** — see the `source:` and `cadence:` blocks in config.example.yaml. CLI
flags can override anything.

Frame-sampling strategy (important — avoids stale-frame lag)
------------------------------------------------------------
We never read-and-discard 120 frames to sample 1. Instead, per source type:

    webcam / rtsp / http  — a background thread reads the stream continuously
                            and keeps ONLY the newest decoded frame in memory.
                            The main loop grabs that newest frame every
                            `interval_sec` seconds, so processed frames are
                            always <1 s old even if SAM 3 takes 3 s.
    video_file            — we SEEK forward `interval_sec` seconds per
                            iteration (CAP_PROP_POS_MSEC), so we only decode
                            the frames we actually process.
    image_folder          — iterate files in sorted order; optionally sleep
                            between them if interval_sec > 0.

Source types
------------
    webcam         USB / built-in camera by index
    rtsp           IP camera over RTSP
    http           MJPEG / HLS / HTTP video stream
    video_file     a .mp4 / .mov / .avi on disk
    image_folder   a folder of image files

Cadence
-------
    interval_sec       seconds between processed frames (default 4.0)
    max_frames         stop after processing N frames (default 0 = infinite)

Output
------
    Per processed frame, one JSON line on stdout:
        {"t": 12.37, "sample": 3, "infer_sec": 2.1, "results": [...]}

    --out-dir DIR     also write annotated frame PNGs to DIR
    --show            open an OpenCV window ('q' to quit)

Examples
--------
    # Use the source + cadence declared in the YAML:
    uv --project mlx_sam3 run python magnetic_balls/stream.py \\
        --config path/to/config.yaml --show

    # Override source on the CLI:
    uv --project mlx_sam3 run python magnetic_balls/stream.py \\
        --config path/to/config.yaml --source 0
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detect  # noqa: E402


SOURCE_TYPES = ("webcam", "rtsp", "http", "video_file", "image_folder")
LIVE_TYPES = ("webcam", "rtsp", "http")


# ---------------------------------------------------------------------------
# Live grabber — background thread, keeps only the newest frame
# ---------------------------------------------------------------------------

class LiveGrabber:
    """
    Continuously reads from a VideoCapture in a daemon thread and stores only
    the latest decoded frame. This is the correct way to sample a live stream
    at a low rate — calling cap.read() at 0.25 Hz would otherwise return the
    *oldest* buffered frame and you'd be N seconds behind reality.
    """

    def __init__(self, cap: cv2.VideoCapture):
        self._cap = cap
        self._frame: Optional[np.ndarray] = None
        self._stopped = False
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._t = threading.Thread(target=self._loop, daemon=True, name="LiveGrabber")
        self._t.start()

    def _loop(self):
        while True:
            with self._lock:
                if self._stopped:
                    return
            ok, frame = self._cap.read()
            if not ok:
                with self._cond:
                    self._stopped = True
                    self._cond.notify_all()
                return
            with self._cond:
                self._frame = frame
                self._cond.notify_all()

    def latest(self, wait_first: float = 10.0) -> Optional[np.ndarray]:
        """Return the newest frame. Blocks up to `wait_first` seconds for the first arrival."""
        with self._cond:
            deadline = time.monotonic() + wait_first
            while self._frame is None and not self._stopped:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(timeout=remaining)
            return None if self._stopped and self._frame is None else self._frame

    @property
    def stopped(self) -> bool:
        with self._lock:
            return self._stopped

    def stop(self):
        with self._lock:
            self._stopped = True
        try:
            self._cap.release()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# VideoCapture construction per source type
# ---------------------------------------------------------------------------

def _open_capture(source_cfg: dict) -> Tuple[cv2.VideoCapture, str]:
    t = source_cfg.get("type")
    sub = source_cfg.get(t, {}) or {}

    if t == "webcam":
        idx = int(sub.get("index", 0))
        cap = cv2.VideoCapture(idx)
        if "width"  in sub: cap.set(cv2.CAP_PROP_FRAME_WIDTH,  int(sub["width"]))
        if "height" in sub: cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(sub["height"]))
        if "fps"    in sub: cap.set(cv2.CAP_PROP_FPS,          float(sub["fps"]))
        # Minimise internal buffer (backend-dependent; best-effort).
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap, f"webcam[{idx}]"

    if t in ("rtsp", "http"):
        url = sub.get("url")
        if not url:
            raise ValueError(f"source.{t}.url is required")
        if t == "rtsp":
            transport = sub.get("transport")  # "tcp" (default recommended) or "udp"
            if transport:
                # Must be set before VideoCapture is created.
                os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = f"rtsp_transport;{transport}"
        cap = cv2.VideoCapture(url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap, f"{t} {url}"

    if t == "video_file":
        path = sub.get("path")
        if not path:
            raise ValueError("source.video_file.path is required")
        cap = cv2.VideoCapture(str(path))
        return cap, f"video_file {path}"

    raise ValueError(f"_open_capture called with non-capture source type {t!r}")


# ---------------------------------------------------------------------------
# Frame providers — yield (sample_idx, bgr) AT THE DESIRED CADENCE
# ---------------------------------------------------------------------------

def _sleep_remainder(cycle_start: float, interval: float) -> None:
    elapsed = time.monotonic() - cycle_start
    remaining = interval - elapsed
    if remaining > 0:
        time.sleep(remaining)


def _provider_live(source_cfg: dict, interval: float) -> Iterable[Tuple[int, np.ndarray]]:
    cap, label = _open_capture(source_cfg)
    if not cap.isOpened():
        raise RuntimeError(f"could not open {label}")
    print(f"source: {label} (live; latest-frame grabber, 1 sample / {interval} s)",
          file=sys.stderr)
    grabber = LiveGrabber(cap)
    try:
        i = 0
        while not grabber.stopped:
            cycle_start = time.monotonic()
            frame = grabber.latest(wait_first=10.0)
            if frame is None:
                if grabber.stopped:
                    break
                continue
            yield i, frame
            i += 1
            _sleep_remainder(cycle_start, interval)
    finally:
        grabber.stop()


def _provider_video_file(source_cfg: dict, interval: float
                         ) -> Iterable[Tuple[int, np.ndarray]]:
    cap, label = _open_capture(source_cfg)
    if not cap.isOpened():
        raise RuntimeError(f"could not open {label}")
    sub = source_cfg["video_file"]
    pos_sec = float(sub.get("start_sec", 0) or 0)
    print(f"source: {label} (seeking forward {interval}s per sample, start={pos_sec}s)",
          file=sys.stderr)
    try:
        i = 0
        while True:
            cap.set(cv2.CAP_PROP_POS_MSEC, pos_sec * 1000.0)
            ok, frame = cap.read()
            if not ok:
                break
            yield i, frame
            i += 1
            pos_sec += interval
    finally:
        cap.release()


def _provider_image_folder(source_cfg: dict, interval: float
                           ) -> Iterable[Tuple[int, np.ndarray]]:
    sub = source_cfg["image_folder"]
    folder = Path(sub.get("path", ""))
    if not folder.is_dir():
        raise FileNotFoundError(f"source.image_folder.path not a directory: {folder}")
    pattern = sub.get("pattern", "*.jpg")
    loop = bool(sub.get("loop", False))
    print(f"source: image_folder {folder} pattern={pattern} loop={loop} "
          f"(sleep {interval}s between)", file=sys.stderr)
    i = 0
    while True:
        files = sorted(folder.glob(pattern))
        if not files:
            return
        for f in files:
            cycle_start = time.monotonic()
            frame = cv2.imread(str(f))
            if frame is None:
                continue
            yield i, frame
            i += 1
            if interval > 0:
                _sleep_remainder(cycle_start, interval)
        if not loop:
            return


def provider_for(source_cfg: dict, interval: float) -> Iterable[Tuple[int, np.ndarray]]:
    t = source_cfg.get("type")
    if t not in SOURCE_TYPES:
        raise ValueError(f"source.type must be one of {SOURCE_TYPES}, got {t!r}")
    if t in LIVE_TYPES:
        return _provider_live(source_cfg, interval)
    if t == "video_file":
        return _provider_video_file(source_cfg, interval)
    return _provider_image_folder(source_cfg, interval)


# ---------------------------------------------------------------------------
# CLI shortcut parsing
# ---------------------------------------------------------------------------

def parse_source_string(s: str) -> dict:
    try:
        return {"type": "webcam", "webcam": {"index": int(s)}}
    except ValueError:
        pass
    lower = s.lower()
    if lower.startswith("rtsp://"):
        return {"type": "rtsp", "rtsp": {"url": s, "transport": "tcp"}}
    if lower.startswith("http://") or lower.startswith("https://"):
        return {"type": "http", "http": {"url": s}}
    p = Path(s)
    if p.is_dir():
        return {"type": "image_folder", "image_folder": {"path": str(p), "pattern": "*.jpg"}}
    return {"type": "video_file", "video_file": {"path": str(p)}}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _pick(cli_val, cfg_val, default):
    if cli_val is not None:
        return cli_val
    if cfg_val is not None:
        return cfg_val
    return default


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--source", default=None,
                   help="CLI shortcut that overrides config.source. Accepts: "
                        "int (webcam), rtsp://..., http://..., a folder, or a video file.")
    p.add_argument("--interval", type=float, default=None,
                   help="override cadence.interval_sec (default 4.0)")
    p.add_argument("--max-frames", type=int, default=None,
                   help="override cadence.max_frames")
    p.add_argument("--out-dir", type=Path, default=None,
                   help="write annotated frame PNGs here")
    p.add_argument("--show", action="store_true",
                   help="open an OpenCV window (press 'q' to quit)")
    p.add_argument("--warm", action="store_true",
                   help="preload SAM 3 at startup")
    args = p.parse_args()

    cfg = detect.load_config(args.config)

    if args.source is not None:
        source_cfg = parse_source_string(args.source)
    else:
        source_cfg = cfg.get("source")
        if not source_cfg:
            raise SystemExit(
                "No source configured. Add a `source:` block to the YAML "
                "(see config.example.yaml) or pass --source on the CLI."
            )

    cadence = cfg.get("cadence", {}) or {}
    interval = float(_pick(args.interval,   cadence.get("interval_sec"), 4.0))
    max_fr   = int(_pick(args.max_frames,   cadence.get("max_frames"),   0))

    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)

    if args.warm:
        from lib.sam_runner import get_model
        get_model()

    print(f"cadence: 1 sample every {interval}s  max={max_fr or 'inf'}", file=sys.stderr)

    processed = 0
    t0 = time.monotonic()
    try:
        for sample_idx, bgr in provider_for(source_cfg, interval):
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pil = Image.fromarray(rgb)

            t_start = time.monotonic()
            results = detect.run_image(pil, cfg)
            t_end = time.monotonic()

            record = {
                "t":         round(t_end - t0, 3),
                "sample":    sample_idx,
                "infer_sec": round(t_end - t_start, 3),
                "results":   results,
            }
            print(json.dumps(record))
            sys.stdout.flush()

            if args.show or args.out_dir:
                annotated = _annotate_inplace(bgr.copy(), cfg, results)
                if args.out_dir:
                    cv2.imwrite(str(args.out_dir / f"sample_{sample_idx:06d}.png"),
                                annotated)
                if args.show:
                    cv2.imshow("magnetic_balls — q to quit", annotated)
                    if (cv2.waitKey(1) & 0xFF) == ord('q'):
                        break

            processed += 1
            if max_fr and processed >= max_fr:
                break
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
    finally:
        if args.show:
            cv2.destroyAllWindows()


def _annotate_inplace(bgr, cfg, results):
    from lib.circuits import Circuit
    from lib.drawing import draw_outline, draw_section_ticks

    colors = {"large": (255, 150, 80), "medium": (80, 200, 255), "small": (160, 80, 255)}
    for c_dict in cfg["circuits"]:
        c = Circuit.from_config(c_dict)
        col = colors.get(c.name, (255, 255, 255))
        draw_outline(bgr, c, col, thickness=2)
        draw_section_ticks(bgr, c, col, radius=2)

    for r in results:
        if r["ball_xy"] is None:
            continue
        bx, by = r["ball_xy"]
        col = colors.get(r["circuit"], (255, 255, 255))
        cv2.circle(bgr, (int(bx), int(by)), 10, (0, 0, 255), 2)
        label = f"{r['circuit']} sec {r['section']}/{r['num_sections']} -> {r['output']}"
        cv2.putText(bgr, label, (int(bx) + 14, int(by) + 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)
    return bgr


if __name__ == "__main__":
    main()
