"""
Thin wrapper around mlx_sam3 so the rest of the project doesn't have to
worry about sys.path or the underlying processor API.

Layout assumption:
    <project_root>/
        mlx_sam3/              <- the MLX SAM 3 package
        nawwar/
            magnetic_balls/
                lib/
                    sam_runner.py  <- this file

We find mlx_sam3 by walking up from this file; the exact nesting depth
doesn't matter as long as a sibling `mlx_sam3/` folder exists somewhere up
the tree.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image


def _locate_mlx_sam3() -> Optional[Path]:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "mlx_sam3"
        if candidate.is_dir() and (candidate / "sam3").is_dir():
            return candidate
    return None


_MLX_SAM3 = _locate_mlx_sam3()
if _MLX_SAM3 is not None and str(_MLX_SAM3) not in sys.path:
    sys.path.insert(0, str(_MLX_SAM3))

# Lazy globals so loading the module doesn't force an MLX import.
_MODEL = None


def get_model():
    """Load (or return cached) SAM 3 image model. Downloads weights on first call."""
    global _MODEL
    if _MODEL is None:
        from sam3.model_builder import build_sam3_image_model  # noqa: E402
        print("Loading SAM 3 model (first run downloads ~3.5 GB) ...")
        _MODEL = build_sam3_image_model()
        print("SAM 3 model ready.")
    return _MODEL


def detect(
    image: Image.Image,
    prompt: str,
    confidence_threshold: float = 0.3,
) -> List[dict]:
    """
    Run SAM 3 with a single text prompt.

    Returns a list of detection dicts:
        [{"mask": np.ndarray HxW or None, "box": [x1,y1,x2,y2], "score": float}, ...]
    Sorted by score descending.
    """
    from sam3.model.sam3_image_processor import Sam3Processor  # noqa: E402

    model = get_model()
    processor = Sam3Processor(model, confidence_threshold=confidence_threshold)

    state = processor.set_image(image)
    state = processor.set_text_prompt(state=state, prompt=prompt)

    scores = state.get("scores")
    boxes = state.get("boxes")
    masks = state.get("masks")
    if scores is None or len(scores) == 0:
        return []

    scores_np = np.asarray(scores).flatten()
    boxes_np = np.asarray(boxes)
    masks_np = np.asarray(masks) if masks is not None else None

    results = []
    for i in range(len(scores_np)):
        box = boxes_np[i].flatten()[:4].astype(int).tolist()
        mask = None
        if masks_np is not None and masks_np.ndim == 3 and i < masks_np.shape[0]:
            mask = masks_np[i]
        results.append({"box": box, "score": float(scores_np[i]), "mask": mask})

    results.sort(key=lambda d: d["score"], reverse=True)
    return results


# ---------- small helpers used by calibrate.py / detect.py ----------


def mask_centroid(mask: np.ndarray) -> Optional[tuple]:
    """Return the (x, y) centroid of a binary/float mask, or None if empty."""
    m = (mask > 0.5).astype(np.uint8)
    if m.sum() == 0:
        return None
    ys, xs = np.where(m > 0)
    return float(xs.mean()), float(ys.mean())


def box_center(box) -> tuple:
    x1, y1, x2, y2 = box
    return (x1 + x2) / 2.0, (y1 + y2) / 2.0
