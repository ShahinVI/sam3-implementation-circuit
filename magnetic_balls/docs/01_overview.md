# 1. Overview

A one-page explanation of what this project does and how the pieces fit together.

---

## The physical setup

Three concentric oval (elliptical) tracks drawn or mounted on a flat surface:

```
            ┌───────────────────────────────────┐
            │                                   │
            │     ___________________           │
            │   /                     \         │
            │  /    _________          \        │
            │ |    /         \          |       │
            │ |   |    ___    |         |       │  <- large oval
            │ |   |   /   \   |         |       │
            │ |   |  |  o  |  |    o    |       │  <- medium oval
            │ |   |   \___/   |         |       │
            │ |   |           |         |       │  <- small oval
            │ |    \_________/          |       │
            │  \           o           /        │
            │   \_____________________/         │
            │                                   │
            └───────────────────────────────────┘
```

Each oval has one magnetic ball somewhere on it. The ball's **angular position** on its oval determines a discrete **section index**, and each section index maps to a configured **output value**. The system emits exactly three outputs per image — one per circuit.

---

## The pipeline

```mermaid
flowchart LR
    Img([Image]) --> Detect["detect.py<br/>SAM 3 ball detection"]
    Detect -->|3 ball centers| Assign["Assign each ball<br/>to its circuit<br/>(nearest perimeter)"]
    Cfg[("config.yaml<br/>3 ellipses +<br/>section outputs")] --> Assign
    Assign --> Section["Compute section<br/>from angle"]
    Section --> Map["Lookup output<br/>in config"]
    Map --> Out([["3 outputs"]])
```

*Figure 1. End-to-end detection pipeline.*

---

## The two phases

### Phase 1 — Calibration (once per camera placement)

Input: a single image of the empty setup (no balls, or balls don't matter).
Output: a YAML config describing the three ovals and the section→output table.

Done by running `calibrate.py` with either:
- `--mode sam` (SAM 3 segments the ovals automatically), or
- `--mode manual` (you click perimeter points for each oval).

After calibration, **you edit the YAML** to fill in the real output values for each of the section slots. This is a one-time setup per camera placement.

See **[02_calibration.md](./02_calibration.md)** for details.

### Phase 2 — Detection (every image at runtime)

Input: a new image from the same camera, plus the YAML from Phase 1.
Output: three rows — `(circuit_name, ball_position, angle, section, output)`.

Done by running `detect.py`. See **[03_detection.md](./03_detection.md)**.

---

## Why SAM 3

SAM 3 is prompt-driven (you describe what you want to find in natural language) so the same code works for the ovals *and* the balls just by changing the prompt string. If the physical markers change (different color, different shape), you update the prompt in the YAML rather than rewriting detection code.

Local classical-CV fallbacks (HoughCircles, contour fitting) are also possible and are used inside `calibrate.py` *after* SAM 3 gives us masks — SAM segments, `cv2.fitEllipse` parameterizes.

---

## Key design decisions

| Decision                                 | Choice                                       | Why                                                       |
| ---------------------------------------- | -------------------------------------------- | --------------------------------------------------------- |
| Ellipse representation                   | `(cx, cy, width, height, rotation_deg)`      | Matches `cv2.fitEllipse` output exactly, easy to draw     |
| Angle convention                         | CCW from east, image y-down flipped to match | Intuitive ("up" is 90°, "left" is 180°)                   |
| Section indexing                         | Flat integer 0..N-1, wedge width = 360°/N    | Easy to explain, easy to configure                        |
| Ball → circuit assignment                | Nearest perimeter by normalized radius       | Robust for nested ovals; closed-form, no iteration        |
| Output lookup                            | Flat list with `num_sections` entries        | YAML-friendly, no range math in config                    |

---

Next: **[02_calibration.md](./02_calibration.md)**
