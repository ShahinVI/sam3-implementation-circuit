"""
Track geometry for the magnetic-ball project.

A Circuit is a closed curve on an image — either a **stadium** (rectangle with
two semicircular end caps, a.k.a. racetrack / discorectangle) or an **ellipse**.
Stadium is the default and matches the physical tracks used in this project.

Each circuit is sliced into `num_sections` equal-arc-length pieces along its
perimeter. A ball on the track is mapped to the section that contains its
position, measured by how far along the perimeter it sits, CCW from east.

Angle convention
----------------
  - `angle_deg` returns a position in [0, 360) computed as
    `(arc_length_from_east / perimeter) * 360`. 0° is the east (3 o'clock)
    point, the shape is traversed counter-clockwise as seen on screen.
  - For an ellipse this reduces to the parametric `t` in (a·cos t, b·sin t).
  - For a stadium the sections are truly equal in pixel length along the
    track, which is what "1/N around the track" means physically.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple


SHAPE_STADIUM = "stadium"
SHAPE_ELLIPSE = "ellipse"


@dataclass
class Circuit:
    name: str
    cx: float
    cy: float
    width: float           # full outer width  (x-extent in local frame)
    height: float          # full outer height (y-extent in local frame)
    rotation_deg: float = 0.0
    num_sections: int = 36
    outputs: List = field(default_factory=list)
    shape: str = SHAPE_STADIUM

    def __post_init__(self):
        # Normalize stadium to always have the long axis along local x. If the
        # user fed (width < height), swap and add 90° to rotation; the shape on
        # screen is identical, the math is simpler.
        if self.shape == SHAPE_STADIUM and self.height > self.width:
            self.width, self.height = self.height, self.width
            self.rotation_deg = (self.rotation_deg + 90.0) % 360.0

    # ---- basic derived ----

    @property
    def a(self) -> float:
        return self.width / 2.0

    @property
    def b(self) -> float:
        return self.height / 2.0

    @property
    def area(self) -> float:
        if self.shape == SHAPE_STADIUM:
            r = self.b
            L = max(0.0, self.width - self.height)
            return math.pi * r * r + 2 * r * L
        return math.pi * self.a * self.b

    @property
    def perimeter(self) -> float:
        if self.shape == SHAPE_STADIUM:
            r = self.b
            L = max(0.0, self.width - self.height)
            return 2 * math.pi * r + 2 * L
        # Ramanujan's first approximation for an ellipse:
        h = ((self.a - self.b) ** 2) / ((self.a + self.b) ** 2)
        return math.pi * (self.a + self.b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))

    # ---- local-frame helpers ----

    def to_local(self, px: float, py: float) -> Tuple[float, float]:
        dx = px - self.cx
        dy = py - self.cy
        theta = math.radians(self.rotation_deg)
        cos_t = math.cos(-theta)
        sin_t = math.sin(-theta)
        return dx * cos_t - dy * sin_t, dx * sin_t + dy * cos_t

    # ---- ellipse ----

    def _ellipse_perimeter_distance(self, dx_l: float, dy_l: float) -> float:
        r_norm = math.sqrt((dx_l / self.a) ** 2 + (dy_l / self.b) ** 2)
        return abs(r_norm - 1.0) * min(self.a, self.b)

    def _ellipse_angle_deg(self, dx_l: float, dy_l: float) -> float:
        ux = dx_l / self.a
        uy = dy_l / self.b
        deg = math.degrees(math.atan2(-uy, ux))
        return (deg + 360.0) % 360.0

    # ---- stadium ----
    #
    # Local frame: long axis along x (enforced by __post_init__).
    # r = height/2 (semicircle radius); L = width - height (straight length).
    # Segments, traversed CCW from east (3 o'clock), y-image-down:
    #   1) right curve, upper quarter     arc len [0, π r / 2)
    #   2) top straight, going LEFT       arc len [π r / 2, π r / 2 + L)
    #   3) left curve (semicircle)        arc len [π r / 2 + L, 3π r / 2 + L)
    #   4) bottom straight, going RIGHT   arc len [3π r / 2 + L, 3π r / 2 + 2L)
    #   5) right curve, lower quarter     arc len [3π r / 2 + 2L, 2π r + 2L)
    # Remember image y points DOWN, so "upper" means smaller y.

    def _stadium_params(self) -> Tuple[float, float]:
        r = self.b
        L = max(0.0, self.width - self.height)
        return r, L

    def _stadium_perimeter_distance(self, dx_l: float, dy_l: float) -> float:
        r, L = self._stadium_params()
        if abs(dx_l) <= L / 2:
            return abs(abs(dy_l) - r)
        elif dx_l > L / 2:
            d = math.hypot(dx_l - L / 2, dy_l)
        else:
            d = math.hypot(dx_l + L / 2, dy_l)
        return abs(d - r)

    def _stadium_arc_length(self, dx_l: float, dy_l: float) -> float:
        """
        Arc length from the east reference point going CCW, for a point *on*
        the stadium perimeter. Points off the perimeter are implicitly projected
        radially inward/outward onto the nearest edge.
        """
        r, L = self._stadium_params()

        if abs(dx_l) <= L / 2:
            # Straight sections: pick top (dy<0) or bottom (dy>0).
            if dy_l < 0:
                # top straight, going left from (L/2, -r)
                return (math.pi * r / 2) + (L / 2 - dx_l)
            # bottom straight, going right from (-L/2, +r)
            return (3 * math.pi * r / 2) + L + (dx_l + L / 2)

        if dx_l > L / 2:
            # Right curve. Angle CCW from east around centre (L/2, 0).
            alpha = math.atan2(-dy_l, dx_l - L / 2)
            if alpha < 0:
                alpha += 2 * math.pi
            if alpha <= math.pi / 2 + 1e-9:
                return r * alpha                                        # segment 1
            return (3 * math.pi * r / 2) + 2 * L + r * (alpha - 3 * math.pi / 2)  # segment 5

        # dx_l < -L/2 → left curve, centre (-L/2, 0).
        alpha = math.atan2(-dy_l, dx_l + L / 2)
        if alpha < 0:
            alpha += 2 * math.pi
        # alpha ranges through [π/2, 3π/2] as we go CCW from top of left curve
        # to bottom of left curve. Clamp to be safe.
        alpha = max(math.pi / 2, min(3 * math.pi / 2, alpha))
        return (math.pi * r / 2) + L + r * (alpha - math.pi / 2)

    def _stadium_angle_deg(self, dx_l: float, dy_l: float) -> float:
        s = self._stadium_arc_length(dx_l, dy_l)
        return (s / self.perimeter * 360.0) % 360.0

    # ---- public API (shape-dispatching) ----

    def perimeter_distance(self, px: float, py: float) -> float:
        dx_l, dy_l = self.to_local(px, py)
        if self.shape == SHAPE_STADIUM:
            return self._stadium_perimeter_distance(dx_l, dy_l)
        return self._ellipse_perimeter_distance(dx_l, dy_l)

    def angle_deg(self, px: float, py: float) -> float:
        dx_l, dy_l = self.to_local(px, py)
        if self.shape == SHAPE_STADIUM:
            return self._stadium_angle_deg(dx_l, dy_l)
        return self._ellipse_angle_deg(dx_l, dy_l)

    def section_of(self, px: float, py: float) -> int:
        ang = self.angle_deg(px, py)
        wedge = 360.0 / self.num_sections
        return int(ang // wedge) % self.num_sections

    # Given a position along the track in degrees, where is that point in the
    # image? (Inverse of angle_deg; used by generate_sample.py and by
    # detect.py's visualization to draw section ticks.)
    def point_at_angle(self, angle_deg_: float) -> Tuple[float, float]:
        if self.shape == SHAPE_STADIUM:
            lx, ly = self._stadium_point_at_angle(angle_deg_)
        else:
            lx, ly = self._ellipse_point_at_angle(angle_deg_)
        theta = math.radians(self.rotation_deg)
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        return (self.cx + lx * cos_t - ly * sin_t,
                self.cy + lx * sin_t + ly * cos_t)

    def _ellipse_point_at_angle(self, angle_deg_: float) -> Tuple[float, float]:
        t = math.radians(angle_deg_)
        return self.a * math.cos(t), -self.b * math.sin(t)

    def _stadium_point_at_angle(self, angle_deg_: float) -> Tuple[float, float]:
        r, L = self._stadium_params()
        s = (angle_deg_ % 360.0) / 360.0 * self.perimeter
        s1 = math.pi * r / 2
        s2 = s1 + L
        s3 = s2 + math.pi * r
        s4 = s3 + L
        if s < s1:
            alpha = s / r                       # 0 .. π/2
            return L / 2 + r * math.cos(alpha), -r * math.sin(alpha)
        if s < s2:
            t = s - s1                          # 0 .. L
            return L / 2 - t, -r
        if s < s3:
            alpha = math.pi / 2 + (s - s2) / r  # π/2 .. 3π/2
            return -L / 2 + r * math.cos(alpha), -r * math.sin(alpha)
        if s < s4:
            t = s - s3                          # 0 .. L
            return -L / 2 + t, r
        alpha = 3 * math.pi / 2 + (s - s4) / r  # 3π/2 .. 2π
        return L / 2 + r * math.cos(alpha), -r * math.sin(alpha)

    # ---- factories / serialization ----

    @classmethod
    def from_cv2_fit(cls, name, fit, num_sections, outputs=None,
                     shape: str = SHAPE_STADIUM) -> "Circuit":
        (cx, cy), (w, h), rot = fit
        return cls(name=name, cx=float(cx), cy=float(cy),
                   width=float(w), height=float(h), rotation_deg=float(rot),
                   num_sections=int(num_sections),
                   outputs=list(outputs) if outputs is not None else [],
                   shape=shape)

    @classmethod
    def from_config(cls, d: dict) -> "Circuit":
        cx, cy = d["center"]
        w, h = d["size"]
        return cls(
            name=d["name"],
            cx=float(cx), cy=float(cy),
            width=float(w), height=float(h),
            rotation_deg=float(d.get("rotation", 0.0)),
            num_sections=int(d["num_sections"]),
            outputs=list(d.get("outputs", [])),
            shape=str(d.get("shape", SHAPE_STADIUM)),
        )

    def to_config(self) -> dict:
        return {
            "name": self.name,
            "shape": self.shape,
            "center": [round(self.cx, 2), round(self.cy, 2)],
            "size":   [round(self.width, 2), round(self.height, 2)],
            "rotation": round(self.rotation_deg, 3),
            "num_sections": self.num_sections,
            "outputs": list(self.outputs),
        }


# --------- multi-circuit helpers ---------

def assign_ball_to_circuit(
    ball_xy: Tuple[float, float], circuits: List[Circuit]
) -> Circuit:
    if not circuits:
        raise ValueError("no circuits to assign to")
    return min(circuits, key=lambda c: c.perimeter_distance(*ball_xy))


def sort_circuits_by_size(
    circuits: List[Circuit], ascending: bool = False
) -> List[Circuit]:
    return sorted(circuits, key=lambda c: c.area, reverse=not ascending)
