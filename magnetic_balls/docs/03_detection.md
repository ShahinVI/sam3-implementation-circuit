# 3. Detection

Runtime inference on a new image, given a calibrated config.

---

## What `detect.py` does

```
┌───────────────────────────┐      ┌────────────────────┐
│ Image                     │      │ config.yaml        │
│ (same camera as used      │      │ (3 ellipses +      │
│  during calibration)      │      │  section outputs)  │
└──────────────┬────────────┘      └──────────┬─────────┘
               │                              │
               └──────────┬───────────────────┘
                          ▼
              ┌──────────────────────┐
              │ SAM 3 with           │
              │   ball_prompt        │
              │ → N ball candidates  │
              └──────────┬───────────┘
                         ▼
              ┌──────────────────────┐
              │ Take top-3 by score  │
              │ → 3 ball centers     │
              └──────────┬───────────┘
                         ▼
      ┌──────────────────────────────────────┐
      │ For each ball, assign to the circuit │
      │ whose perimeter it lies closest to   │
      │ (no circuit gets two balls)          │
      └──────────────┬───────────────────────┘
                     ▼
      ┌──────────────────────────────────────┐
      │ For each ball:                       │
      │   angle = atan2 in circuit's frame   │
      │   section = angle × N / 360          │
      │   output = circuit.outputs[section]  │
      └──────────────┬───────────────────────┘
                     ▼
             3 rows:  circuit, xy, angle, section, output
```

---

## CLI

```bash
uv --project mlx_sam3 run python magnetic_balls/detect.py \
    --image   <image path>       # optional; else reads from config
    --config  <config.yaml>      # required
    --visualize                  # optional; writes *_annotated.png
    --json                       # optional; prints results as JSON
```

Image-path resolution order (when `--image` is omitted):

1. absolute path in `config.image.path`
2. relative to the config file's directory
3. relative to the current working directory

---

## The three key algorithms

### 3.1 Ball detection

Calls SAM 3 with `detection.sam3.ball_prompt` (default `"small dark ball"`) and `confidence_threshold` (default `0.3`). Sorted by SAM's confidence score, top 3 are kept.

Center of each ball is the mask centroid if a mask was returned, otherwise the bounding-box center.

### 3.2 Ball → circuit assignment

For a ball at `(px, py)` and a circuit with centre `(cx, cy)`, semi-axes `(a, b)` and rotation `θ`:

1. Translate: `dx = px - cx`, `dy = py - cy`.
2. Rotate by `-θ` into the ellipse's axis-aligned local frame.
3. Compute the **normalized radius** `r = sqrt((dx'/a)² + (dy'/b)²)`.
4. Perimeter distance ≈ `|r - 1| × min(a, b)`.

The ball is assigned to the circuit with the **smallest** perimeter distance — i.e. whichever oval the ball is sitting closest to, in or out.

The script iterates balls in SAM-score order and **removes a circuit from the pool once it's been claimed**, so we always emit exactly one output per circuit (up to three total).

### 3.3 Section indexing

Inside the chosen circuit's local frame we use the **parametric** angle `t` (the `t` in `x = a·cos t, y = b·sin t`), not the raw `atan2(y, x)`. We want sections to be equal pieces of the *track*, so a ball that rolls 1/N of the way around the oval lands in the next section. On a circle the two angles agree; on an ellipse they diverge, and parametric is the right one for "1/N around the track."

Implementation: un-stretch the ellipse to a unit circle by dividing local coordinates by `a` and `b`, then do atan2.

```
# local frame (already translated + unrotated):
u_x = dx' / a
u_y = dy' / b

angle_deg = atan2(-u_y, u_x) * 180 / π      # flip u_y because image y is down
angle_deg = (angle_deg + 360) mod 360       # wrap into [0, 360)
wedge    = 360 / num_sections
section  = floor(angle_deg / wedge)
```

Examples with `num_sections = 50`:

- Ball due east of center  → angle ≈ 0°    → section 0
- Ball due north of center → angle ≈ 90°   → section 12
- Ball due west of center  → angle ≈ 180°  → section 25
- Ball due south of center → angle ≈ 270°  → section 37

---

## Output shapes

### Human-readable (default)

```
image : magnetic_balls/sample/sample.png
config: magnetic_balls/sample/sample_config.yaml

  [large ]  xy=[874.2, 259.1]   angle= 34.00°  section=  4/50  output=large_output_04
  [medium]  xy=[632.5, 174.9]   angle=120.00°  section= 10/30  output=medium_output_10
  [small ]  xy=[466.6, 448.2]   angle=250.00°  section= 13/20  output=small_output_13
```

### JSON (`--json`)

```json
[
  {
    "circuit": "large",
    "ball_xy": [874.2, 259.1],
    "angle_deg": 34.0,
    "section": 4,
    "num_sections": 50,
    "output": "large_output_04"
  },
  ...
]
```

### Missing detections

If SAM 3 returns fewer than 3 balls, the missing circuits produce:

```json
{ "circuit": "small", "ball_xy": null, "section": null, "output": null,
  "note": "no ball detected for this circuit" }
```

---

## Tuning when it doesn't work

| Symptom                                              | Fix                                                                 |
| ---------------------------------------------------- | ------------------------------------------------------------------- |
| 0 balls detected                                     | Lower `confidence_threshold` in the config to e.g. 0.15             |
| Wrong objects detected                               | Tighten the prompt — e.g. `"small black metal sphere"`              |
| 4+ detections, one is spurious                       | Raise `confidence_threshold` to 0.4–0.5                             |
| Ball assigned to the wrong circuit                   | The ovals are too similar — run calibration again, or edit YAML     |
| Section number seems off-by-one                      | Check `num_sections`. Remember 360 / N sets the wedge size          |
| Want a different "start angle" (e.g. 0° = up, not east) | You'd edit `lib/circuits.py::angle_deg` — current convention is fixed |

---

Next: **[04_config_schema.md](./04_config_schema.md)**
