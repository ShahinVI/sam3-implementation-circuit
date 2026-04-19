"""
Generate a synthetic test scene so detect.py can be exercised without a real camera.

Produces (in --out-dir, default magnetic_balls/sample/):
    sample.png               — 1024×768 image: 3 concentric tracks + 3 dark balls
    sample_config.yaml       — fully filled calibration + section outputs
    sample_ground_truth.png  — same image with annotated ball positions for sanity
    sample_empty.png         — the three tracks with no balls

The tracks can be either 'stadium' (rectangle with semicircular ends, default)
or 'ellipse'. Pick with --shape.

Run:
    uv --project mlx_sam3 run python magnetic_balls/generate_sample.py --shape stadium
    uv --project mlx_sam3 run python magnetic_balls/generate_sample.py --shape ellipse
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2
import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.circuits import Circuit, SHAPE_ELLIPSE, SHAPE_STADIUM  # noqa: E402
from lib.drawing import draw_outline  # noqa: E402


# (name, (full_width, full_height), rotation_deg, num_sections, ball_angle_deg)
CIRCUITS_SPEC = [
    ("large",  (820, 520), 0.0, 50,  34.0),
    ("medium", (520, 330), 0.0, 30, 120.0),
    ("small",  (260, 160), 0.0, 20, 250.0),
]


def build_circuits(shape: str):
    cs = []
    for name, (w, h), rot, nsec, _ball_angle in CIRCUITS_SPEC:
        c = Circuit(name=name, cx=0, cy=0,
                    width=w, height=h, rotation_deg=rot,
                    num_sections=nsec,
                    outputs=[f"{name}_output_{i:02d}" for i in range(nsec)],
                    shape=shape)
        cs.append(c)
    return cs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out-dir", default=str(Path(__file__).parent / "sample"))
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=768)
    p.add_argument("--ball-radius", type=int, default=14)
    p.add_argument("--shape", choices=[SHAPE_STADIUM, SHAPE_ELLIPSE],
                   default=SHAPE_STADIUM,
                   help="track geometry: stadium (rectangle+round ends) or ellipse")
    args = p.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    W, H = args.width, args.height
    cx, cy = W / 2, H / 2

    circuits = build_circuits(args.shape)
    for c in circuits:
        c.cx, c.cy = cx, cy

    # empty scene
    empty = np.full((H, W, 3), 245, dtype=np.uint8)
    cv2.line(empty, (int(cx) - 15, int(cy)), (int(cx) + 15, int(cy)), (210, 210, 210), 1)
    cv2.line(empty, (int(cx), int(cy) - 15), (int(cx), int(cy) + 15), (210, 210, 210), 1)
    for c in circuits:
        draw_outline(empty, c, (40, 40, 40), thickness=5)
    empty_path = out_dir / "sample_empty.png"
    cv2.imwrite(str(empty_path), empty)

    # scene with balls
    img = empty.copy()
    placed = []
    for spec, c in zip(CIRCUITS_SPEC, circuits):
        _, _, _, _, ball_angle = spec
        bx, by = c.point_at_angle(ball_angle)
        cv2.circle(img, (int(round(bx)), int(round(by))), args.ball_radius, (20, 20, 20), -1)
        cv2.circle(img, (int(round(bx)), int(round(by))), args.ball_radius, (0, 0, 0), 2)
        placed.append((c.name, (bx, by), ball_angle))
    sample_path = out_dir / "sample.png"
    cv2.imwrite(str(sample_path), img)

    # ground-truth labelled copy
    gt = img.copy()
    for c, (_n, (bx, by), ang) in zip(circuits, placed):
        sec = c.section_of(bx, by)
        label = f"{c.name} @ {ang:.0f}deg -> sec {sec}/{c.num_sections}"
        cv2.putText(gt, label, (int(round(bx)) + 16, int(round(by)) + 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (10, 60, 180), 2)
    gt_path = out_dir / "sample_ground_truth.png"
    cv2.imwrite(str(gt_path), gt)

    # YAML — write image path relative to the magnetic_balls/ dir when possible,
    # else fall back to an absolute path.
    try:
        img_rel = str(sample_path.resolve().relative_to(Path(__file__).resolve().parent))
    except ValueError:
        img_rel = str(sample_path.resolve())
    cfg = {
        "image": {
            "path": img_rel,
            "width": W, "height": H,
        },
        "detection": {
            "sam3": {
                "ball_prompt": "small dark ball",
                "confidence_threshold": 0.3,
            },
            "angle": {"reference": "east", "direction": "ccw"},
        },
        # Default streaming source: loop the sample folder itself, 1 frame / 4 s.
        # Swap `type` to `webcam`, `rtsp`, `http`, or `video_file` for a real camera.
        "source": {
            "type": "image_folder",
            "image_folder": {
                "path": str(out_dir),
                "pattern": "sample.png",
                "loop": True,
            },
        },
        "cadence": {"interval_sec": 4.0, "max_frames": 0},
        "circuits": [c.to_config() for c in circuits],
    }
    cfg_path = out_dir / "sample_config.yaml"
    with open(cfg_path, "w") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)

    print(f"shape:    {args.shape}")
    print(f"image:    {sample_path}")
    print(f"empty:    {empty_path}")
    print(f"truth:    {gt_path}")
    print(f"config:   {cfg_path}")


if __name__ == "__main__":
    main()
