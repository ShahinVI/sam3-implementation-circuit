# 4. Config Schema

Full reference for the YAML file consumed by `detect.py` and produced by `calibrate.py` / `generate_sample.py`.

A minimal, annotated example lives at **[../config.example.yaml](../config.example.yaml)**.

---

## Top-level structure

```yaml
image: { ... }       # where the calibration image lives
detection: { ... }   # how SAM 3 should find the balls
circuits: [ ... ]    # exactly 3 entries: large, medium, small
```

---

## `image` block

```yaml
image:
  path: sample/sample.png     # REQUIRED. Path to the calibration image.
  width: 1024                 # optional, informational
  height: 768                 # optional, informational
```

- **`path`** — can be absolute, relative to the config file, or relative to the current working directory. `detect.py` tries all three, in that order. The CLI flag `--image` overrides it.
- **`width` / `height`** — only written for reference. `detect.py` does not enforce that runtime images match these dimensions (it uses the camera image actually passed in).

---

## `detection` block

```yaml
detection:
  sam3:
    ball_prompt: "small dark ball"     # REQUIRED. SAM 3 text prompt.
    confidence_threshold: 0.3          # drop detections below this score.
  angle:
    reference: east                    # fixed for now. 0° is east.
    direction: ccw                     # fixed for now. Counter-clockwise.
```

- **`ball_prompt`** — a short natural-language description of the ball. Works best when specific: `"small magnetic ball"`, `"dark metal sphere"`, `"black bead"`.
- **`confidence_threshold`** — SAM 3 returns masks with scores in [0, 1]. Raise this to suppress noisy detections (fewer false positives, more false negatives); lower it to catch ambiguous balls.
- **`angle.reference` / `angle.direction`** — currently hard-coded in `lib/circuits.py`. Fields are kept in the YAML so future versions can expose other conventions without breaking the schema.

---

## `circuits` block

Must contain **exactly three** entries. The names must be `large`, `medium`, `small` (in any order). Every circuit has the same schema:

```yaml
- name: large
  center: [cx, cy]             # pixel coordinates of the ellipse center
  size:   [width, height]      # full width and full height in pixels
  rotation: 0.0                # degrees, CCW from image x-axis
  num_sections: 50             # how many equal angular wedges
  outputs: [ ... ]             # one entry per section; see below
```

### Field-by-field

| Field          | Type         | Required | Notes |
| -------------- | ------------ | -------- | ----- |
| `name`         | string       | yes      | Must be one of `large`, `medium`, `small`. |
| `center`       | `[num, num]` | yes      | `(cx, cy)` in image pixels. |
| `size`         | `[num, num]` | yes      | `[full_width, full_height]`. Note: these are full axis lengths, not semi-axes. |
| `rotation`     | number       | no       | Degrees. `0` = major axis aligned with image x. CCW positive. |
| `num_sections` | int ≥ 2      | yes      | How many equal angular wedges the circuit is split into. |
| `outputs`      | list         | yes      | Should have exactly `num_sections` entries. Extras are ignored; missing entries fall back to the integer section index. |

### `outputs` details

`outputs[k]` is what `detect.py` emits when a ball lands in section `k` of that circuit. Values can be any YAML scalar:

```yaml
# strings
outputs:
  - "lane_A"
  - "lane_B"
  - "stop"

# numbers
outputs:
  - 0
  - 1
  - 2

# mixed — fine, but you'll have to handle types downstream
outputs:
  - "A"
  - 42
  - null
```

Rule of thumb: keep the type consistent across all three circuits so downstream code doesn't have to branch on type.

### Section geometry

Each circuit's 360° perimeter is split into `num_sections` equal wedges. Wedge `k` covers the angular range `[k × 360/N, (k+1) × 360/N)` measured CCW from east in the circuit's local (un-rotated) frame.

Quick table for a circuit with `num_sections = 50`:

| Angle (deg) | Section | Angle (deg) | Section |
| ----------- | ------- | ----------- | ------- |
| 0.0         | 0       | 180.0       | 25      |
| 36.0        | 5       | 216.0       | 30      |
| 90.0        | 12      | 270.0       | 37      |
| 144.0       | 20      | 324.0       | 45      |

---

## Complete example

```yaml
image:
  path: sample/sample.png
  width: 1024
  height: 768

detection:
  sam3:
    ball_prompt: "small dark ball"
    confidence_threshold: 0.3
  angle:
    reference: east
    direction: ccw

circuits:
  - name: large
    center: [512.0, 384.0]
    size:   [820.0, 520.0]
    rotation: 0.0
    num_sections: 50
    outputs: [lane_A_00, lane_A_01, ..., lane_A_49]   # 50 entries

  - name: medium
    center: [512.0, 384.0]
    size:   [520.0, 330.0]
    rotation: 0.0
    num_sections: 30
    outputs: [mid_00, mid_01, ..., mid_29]            # 30 entries

  - name: small
    center: [512.0, 384.0]
    size:   [260.0, 160.0]
    rotation: 0.0
    num_sections: 20
    outputs: [inner_00, inner_01, ..., inner_19]      # 20 entries
```

---

## Common gotchas

- **`size` is full axis length, not radius.** A circuit that measures 400 px wide on-screen has `size: [400, ...]`, not `[200, ...]`.
- **`outputs` length must equal `num_sections`.** If you change `num_sections`, also re-generate the `outputs` list length. The engineer-facing placeholder names make this easy to spot.
- **Rotation direction.** Positive `rotation` rotates the major axis **counter-clockwise** in the image (visually). `cv2.fitEllipse` already uses this convention, so YAMLs produced by `calibrate.py` need no manual sign-flip.
- **YAML quoting.** If an output value contains a colon, quote it: `"A: left lane"`.
