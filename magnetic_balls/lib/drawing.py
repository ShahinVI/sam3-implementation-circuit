"""
OpenCV drawing helpers for Circuits. Kept separate from circuits.py so that
pure geometry code has no cv2 dependency.
"""

from __future__ import annotations

import math
from typing import Tuple

import cv2

from .circuits import Circuit, SHAPE_ELLIPSE, SHAPE_STADIUM


def _rotate(lx: float, ly: float, cx: float, cy: float, rot_deg: float) -> Tuple[int, int]:
    t = math.radians(rot_deg)
    cos_t, sin_t = math.cos(t), math.sin(t)
    return (int(round(cx + lx * cos_t - ly * sin_t)),
            int(round(cy + lx * sin_t + ly * cos_t)))


def draw_outline(img, circuit: Circuit, color, thickness: int = 4):
    """Draw the circuit's outer track line."""
    if circuit.shape == SHAPE_ELLIPSE:
        cv2.ellipse(img,
                    (int(circuit.cx), int(circuit.cy)),
                    (int(circuit.a), int(circuit.b)),
                    circuit.rotation_deg, 0, 360, color, thickness)
        return

    # Stadium: 2 straights + 2 semicircles. Long axis is local x (enforced by
    # Circuit.__post_init__).
    r = circuit.b
    L = max(0.0, circuit.width - circuit.height)
    cx, cy, rot = circuit.cx, circuit.cy, circuit.rotation_deg

    # Straights
    top_a = _rotate(+L / 2, -r, cx, cy, rot)
    top_b = _rotate(-L / 2, -r, cx, cy, rot)
    bot_a = _rotate(-L / 2, +r, cx, cy, rot)
    bot_b = _rotate(+L / 2, +r, cx, cy, rot)
    cv2.line(img, top_a, top_b, color, thickness)
    cv2.line(img, bot_a, bot_b, color, thickness)

    # Semicircles (end caps). cv2.ellipse(..., angle=rot, startAngle=..., endAngle=...)
    right_center = _rotate(+L / 2, 0, cx, cy, rot)
    left_center  = _rotate(-L / 2, 0, cx, cy, rot)
    cv2.ellipse(img, right_center, (int(r), int(r)), rot, -90, 90, color, thickness)
    cv2.ellipse(img, left_center,  (int(r), int(r)), rot,  90, 270, color, thickness)


def draw_section_ticks(img, circuit: Circuit, color, radius: int = 2):
    """Draw a small dot at the starting angle of each section."""
    wedge = 360.0 / circuit.num_sections
    for k in range(circuit.num_sections):
        px, py = circuit.point_at_angle(k * wedge)
        cv2.circle(img, (int(round(px)), int(round(py))), radius, color, -1)


def label_at_angle(img, circuit: Circuit, angle_deg: float, text: str,
                   color, offset: Tuple[int, int] = (10, 6)):
    """Put a text label on the perimeter at the given angle."""
    px, py = circuit.point_at_angle(angle_deg)
    cv2.putText(img, text,
                (int(round(px)) + offset[0], int(round(py)) + offset[1]),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
