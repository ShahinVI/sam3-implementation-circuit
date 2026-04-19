"""
Runtime detection: given an image and a calibrated config, find three magnetic
balls, assign each to its circuit (large / medium / small), compute the section
it lies in, and look up the configured output for that section.

Usage:
    uv --project mlx_sam3 run python magnetic_balls/detect.py \\
        --image  magnetic_balls/sample/sample.png \\
        --config magnetic_balls/sample/sample_config.yaml \\
        --visualize

--visualize writes an annotated PNG next to the output (<image>_annotated.png)
showing the 3 circuits, their section wedges, and the detected balls.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.circuits import Circuit, assign_ball_to_circuit  # noqa: E402
from lib.output_mapper import lookup_output               # noqa: E402


# ---------- config I/O ----------

def load_config(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def circuits_from_config(cfg: dict) -> List[Circuit]:
    return [Circuit.from_config(c) for c in cfg["circuits"]]


# ---------- ball extraction ----------

def find_balls(image: Image.Image, prompt: str, confidence: float,
               want: int = 3) -> List[Tuple[float, float]]:
    """
    Run SAM 3 and return up to `want` (x, y) ball centers, sorted by SAM's
    confidence. If SAM returns more than `want` detections we take the top-N
    by score, which is usually what you want on a sparse scene.
    """
    from lib.sam_runner import detect, mask_centroid, box_center

    dets = detect(image, prompt=prompt, confidence_threshold=confidence)
    if not dets:
        return []

    centers: List[Tuple[float, float]] = []
    for d in dets[:want]:
        if d["mask"] is not None:
            ctr = mask_centroid(d["mask"])
            if ctr is None:
                ctr = box_center(d["box"])
        else:
            ctr = box_center(d["box"])
        centers.append(ctr)
    return centers


# ---------- main pipeline ----------

def resolve_image_path(config_path: Path, cfg: dict, override: Path | None) -> Path:
    """Make the image path robust to being invoked from any working directory."""
    if override is not None:
        return override
    raw = Path(cfg["image"]["path"])
    if raw.is_absolute() and raw.exists():
        return raw
    for candidate in (raw, config_path.parent / raw, Path.cwd() / raw):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"could not locate image {raw} (config: {config_path})")


def run_image(image: Image.Image, cfg: dict) -> List[dict]:
    """Same as run() but takes an already-loaded PIL image.

    Use this when streaming — you don't want to round-trip through the disk
    for every video frame.
    """
    circuits = circuits_from_config(cfg)
    det_cfg = cfg.get("detection", {}).get("sam3", {})
    prompt = det_cfg.get("ball_prompt", "small dark ball")
    conf = float(det_cfg.get("confidence_threshold", 0.3))

    ball_xys = find_balls(image, prompt=prompt, confidence=conf, want=len(circuits))
    return _balls_to_results(ball_xys, circuits)


def run(image_path: Path, cfg: dict) -> List[dict]:
    image = Image.open(image_path).convert("RGB")
    return run_image(image, cfg)


def _balls_to_results(ball_xys, circuits) -> List[dict]:
    # Assign each ball to the circuit whose perimeter is closest.
    # We iterate in ball-score order (find_balls already sorted) and consume
    # each circuit at most once so we always emit exactly len(circuits) outputs.
    remaining = list(circuits)
    results = []
    for (bx, by) in ball_xys:
        if not remaining:
            break
        chosen = assign_ball_to_circuit((bx, by), remaining)
        remaining.remove(chosen)
        section = chosen.section_of(bx, by)
        angle = chosen.angle_deg(bx, by)
        output = lookup_output(chosen, section)
        results.append({
            "circuit": chosen.name,
            "ball_xy": [round(bx, 2), round(by, 2)],
            "angle_deg": round(angle, 2),
            "section": section,
            "num_sections": chosen.num_sections,
            "output": output,
        })

    # Fill in any circuits that never got a ball assigned (missing detection).
    for c in remaining:
        results.append({
            "circuit": c.name,
            "ball_xy": None,
            "angle_deg": None,
            "section": None,
            "num_sections": c.num_sections,
            "output": None,
            "note": "no ball detected for this circuit",
        })

    return results


# ---------- visualization ----------

def draw_annotated(image_path: Path, cfg: dict, results: List[dict], out_path: Path):
    from lib.drawing import draw_outline, draw_section_ticks  # local import

    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(image_path)

    colors = {"large": (255, 150, 80), "medium": (80, 200, 255), "small": (160, 80, 255)}

    for c_dict in cfg["circuits"]:
        c = Circuit.from_config(c_dict)
        color = colors.get(c.name, (255, 255, 255))
        draw_outline(img, c, color, thickness=2)
        draw_section_ticks(img, c, color, radius=2)

    for r in results:
        if r["ball_xy"] is None:
            continue
        bx, by = r["ball_xy"]
        color = colors.get(r["circuit"], (255, 255, 255))
        cv2.circle(img, (int(bx), int(by)), 10, (0, 0, 255), 2)
        label = f"{r['circuit']} sec {r['section']}/{r['num_sections']} -> {r['output']}"
        cv2.putText(img, label, (int(bx) + 14, int(by) + 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    cv2.imwrite(str(out_path), img)
    print(f"annotated -> {out_path}")


# ---------- CLI ----------

def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--image", type=Path, default=None,
                   help="override the image path in the config")
    p.add_argument("--config", required=True, type=Path)
    p.add_argument("--visualize", action="store_true")
    p.add_argument("--json", action="store_true", help="print results as JSON")
    args = p.parse_args()

    cfg = load_config(args.config)
    image_path = resolve_image_path(args.config, cfg, args.image)

    results = run(image_path, cfg)

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"image : {image_path}")
        print(f"config: {args.config}")
        print()
        for r in results:
            if r["ball_xy"] is None:
                print(f"  [{r['circuit']:6}]  (no detection)")
            else:
                print(f"  [{r['circuit']:6}]  xy={r['ball_xy']}  "
                      f"angle={r['angle_deg']:6.2f}°  "
                      f"section={r['section']:>3}/{r['num_sections']}  "
                      f"output={r['output']}")

    if args.visualize:
        out = image_path.with_name(image_path.stem + "_annotated.png")
        draw_annotated(image_path, cfg, results, out)


if __name__ == "__main__":
    main()
