"""
Calibration: produce a config YAML describing the three oval circuits in an image.

Modes
-----
--mode sam      (default)
    Run SAM 3 with a text prompt like "oval track" and fit an ellipse to each
    resulting mask. The three largest are sorted into large / medium / small.

--mode manual
    Open an OpenCV window. For each of the three circuits, click 5+ points
    along the perimeter, then press SPACE. We fit an ellipse to those points.

--mode from-truth
    Skip detection entirely and reuse the sample_config.yaml produced by
    generate_sample.py. Handy for a quick end-to-end demo.

Section counts and output placeholders are filled in from CLI flags. The
engineer edits the resulting YAML afterwards to swap in real output values.

Usage (from the project root):
    uv --project mlx_sam3 run python magnetic_balls/calibrate.py \\
        --image magnetic_balls/sample/sample.png \\
        --out   magnetic_balls/sample/calibrated_config.yaml \\
        --mode  sam \\
        --prompt "oval track" \\
        --sections 50 30 20
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
import yaml
from PIL import Image

# Local imports (work whether invoked as a script or a module).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.circuits import Circuit, sort_circuits_by_size  # noqa: E402


# ---------------------------------------------------------------------------
# Mode 1: SAM 3 auto-detect
# ---------------------------------------------------------------------------

def _fit_ellipse_to_mask(mask: np.ndarray) -> Tuple | None:
    """Return cv2.fitEllipse output for the largest contour in mask, or None."""
    binary = (mask > 0.5).astype(np.uint8) * 255
    if binary.sum() == 0:
        return None
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    cnt = max(contours, key=cv2.contourArea)
    if len(cnt) < 5:
        return None
    return cv2.fitEllipse(cnt)


def calibrate_with_sam(image_path: Path, prompt: str, confidence: float) -> List[Tuple]:
    """Return a list of cv2.fitEllipse tuples — one per detected oval."""
    from lib.sam_runner import detect  # lazy import to skip MLX load if unused

    img = Image.open(image_path).convert("RGB")
    dets = detect(img, prompt=prompt, confidence_threshold=confidence)
    if not dets:
        raise RuntimeError(
            f"SAM 3 found nothing with prompt '{prompt}'. "
            "Try a different prompt (--prompt) or use --mode manual."
        )

    fits = []
    for d in dets:
        if d["mask"] is None:
            continue
        mask = d["mask"]
        # The mask may have been produced at a reduced resolution — resize to image.
        if mask.shape != (img.height, img.width):
            mask = cv2.resize(
                mask.astype(np.float32), (img.width, img.height),
                interpolation=cv2.INTER_NEAREST,
            )
        fit = _fit_ellipse_to_mask(mask)
        if fit is not None:
            fits.append(fit)

    if len(fits) < 3:
        raise RuntimeError(
            f"Only fit {len(fits)} ellipses from SAM 3 output; need 3. "
            "Try a more specific --prompt or switch to --mode manual."
        )
    return fits[:3]


# ---------------------------------------------------------------------------
# Mode 2: manual click
# ---------------------------------------------------------------------------

def calibrate_manual(image_path: Path) -> List[Tuple]:
    """Show the image, collect 5+ clicks per circuit, fit an ellipse each."""
    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(image_path)

    fits: List[Tuple] = []
    window = "calibrate — click perimeter points, SPACE to fit, q to quit"

    for idx, label in enumerate(("LARGE", "MEDIUM", "SMALL")):
        clicks: List[Tuple[int, int]] = []

        def on_mouse(event, x, y, flags, _):
            if event == cv2.EVENT_LBUTTONDOWN:
                clicks.append((x, y))

        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(window, on_mouse)

        while True:
            disp = img.copy()
            overlay_text = f"{idx + 1}/3 — circuit '{label}': click >=5 points, SPACE to fit"
            cv2.putText(disp, overlay_text, (10, 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            for (x, y) in clicks:
                cv2.circle(disp, (x, y), 4, (0, 255, 0), -1)

            for prev in fits:
                (c, s, r) = prev
                cv2.ellipse(disp, (int(c[0]), int(c[1])),
                            (int(s[0] / 2), int(s[1] / 2)), r, 0, 360,
                            (200, 200, 0), 2)

            cv2.imshow(window, disp)
            key = cv2.waitKey(20) & 0xFF
            if key == ord('q'):
                cv2.destroyAllWindows()
                raise KeyboardInterrupt("calibration aborted")
            if key == 32:  # SPACE
                if len(clicks) < 5:
                    print(f"need >=5 clicks, have {len(clicks)}")
                    continue
                pts = np.array(clicks, dtype=np.float32).reshape(-1, 1, 2)
                fit = cv2.fitEllipse(pts)
                fits.append(fit)
                break

    cv2.destroyAllWindows()
    return fits


# ---------------------------------------------------------------------------
# Writing the YAML
# ---------------------------------------------------------------------------

def build_circuits(fits: List[Tuple], sections: List[int]) -> List[Circuit]:
    """Sort three fits by area desc, map to large/medium/small, attach sections."""
    raw = [Circuit.from_cv2_fit(f"tmp_{i}", fit, num_sections=sections[0])
           for i, fit in enumerate(fits)]
    raw = sort_circuits_by_size(raw, ascending=False)  # large first
    if len(sections) != 3:
        raise ValueError("--sections expects exactly 3 values: large medium small")

    names = ["large", "medium", "small"]
    out = []
    for name, c, nsec in zip(names, raw, sections):
        c.name = name
        c.num_sections = nsec
        c.outputs = [f"{name}_output_{i:02d}" for i in range(nsec)]
        out.append(c)
    return out


def circuits_to_yaml(image_path: Path, circuits: List[Circuit],
                     ball_prompt: str, confidence: float) -> dict:
    img = cv2.imread(str(image_path))
    H, W = (img.shape[:2] if img is not None else (0, 0))
    return {
        "image": {"path": str(image_path), "width": W, "height": H},
        "detection": {
            "sam3": {"ball_prompt": ball_prompt, "confidence_threshold": confidence},
            "angle": {"reference": "east", "direction": "ccw"},
        },
        "circuits": [c.to_config() for c in circuits],
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--image", required=True, type=Path)
    p.add_argument("--out",   required=True, type=Path,
                   help="output YAML path")
    p.add_argument("--mode", choices=["sam", "manual", "from-truth"], default="sam")
    p.add_argument("--prompt", default="oval track",
                   help="SAM 3 text prompt for the circuits (--mode sam)")
    p.add_argument("--confidence", type=float, default=0.3)
    p.add_argument("--sections", nargs=3, type=int, default=[50, 30, 20],
                   metavar=("LARGE", "MEDIUM", "SMALL"))
    p.add_argument("--ball-prompt", default="small dark ball",
                   help="SAM 3 prompt that detect.py will use for the balls")
    p.add_argument("--truth", type=Path,
                   help="path to an existing config YAML to copy (--mode from-truth)")
    args = p.parse_args()

    if args.mode == "from-truth":
        src = args.truth or args.image.parent / "sample_config.yaml"
        if not src.exists():
            raise FileNotFoundError(f"no truth config at {src}")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(src.read_bytes())
        print(f"copied {src} -> {args.out}")
        return

    if args.mode == "sam":
        fits = calibrate_with_sam(args.image, args.prompt, args.confidence)
    else:
        fits = calibrate_manual(args.image)

    circuits = build_circuits(fits, sections=args.sections)
    cfg = circuits_to_yaml(args.image, circuits, args.ball_prompt, args.confidence)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)

    print(f"wrote {args.out}")
    for c in circuits:
        print(f"  {c.name}: center=({c.cx:.1f},{c.cy:.1f}) "
              f"size=({c.width:.1f},{c.height:.1f}) rot={c.rotation_deg:.1f}° "
              f"sections={c.num_sections}")


if __name__ == "__main__":
    main()
