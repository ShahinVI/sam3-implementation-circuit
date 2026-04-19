# 2. Calibration

Calibration produces a YAML config that describes the three oval circuits in your image. This is a **one-time** step per camera placement. Re-run it only if the camera moves or the tracks are moved.

---

## What calibration captures

For each of the three circuits:

| Field         | Meaning                                            | Typical value         |
| ------------- | -------------------------------------------------- | --------------------- |
| `center`      | (cx, cy) in image pixels                           | `[512, 384]`          |
| `size`        | [full width, full height] of the ellipse           | `[820, 520]`          |
| `rotation`    | degrees, CCW from the image x-axis                 | `0` (usually)         |
| `num_sections` | how many equal wedges to slice this circuit into  | 50 / 30 / 20          |
| `outputs`     | output value for each of the section slots        | filled in by you      |

`num_sections` is set by a CLI flag and defaults to **50 / 30 / 20** for large / medium / small. Change it with `--sections L M S`.

---

## Three modes

### Mode A — `--mode sam` (recommended, default)

Use SAM 3 to segment the three ovals from the image, then fit an ellipse to each mask.

```bash
uv --project mlx_sam3 run python magnetic_balls/calibrate.py \
    --image  path/to/scene.jpg \
    --out    path/to/config.yaml \
    --mode   sam \
    --prompt "oval track" \
    --sections 50 30 20
```

Notes:
- If SAM 3 returns fewer than 3 masks (or more than 3 and the top-3 don't all fit as ellipses), it raises with a hint. Try a more specific prompt: `"oval line"`, `"elliptical track"`, `"white oval"`, etc.
- Masks smaller than 5 contour points are dropped (can't fit an ellipse).
- The three fits are sorted by area, descending, and assigned names `large / medium / small`.

### Mode B — `--mode manual`

Open an OpenCV window. For each circuit (large → medium → small), click **5 or more** points along its perimeter and press **SPACE**. The script fits an ellipse to your clicks.

```bash
uv --project mlx_sam3 run python magnetic_balls/calibrate.py \
    --image  path/to/scene.jpg \
    --out    path/to/config.yaml \
    --mode   manual \
    --sections 50 30 20
```

Tips:
- More clicks = better fit. Spread them around the perimeter, not clustered on one side.
- Press **q** at any time to abort.
- Previously-fit ellipses are drawn in yellow so you can see what you've already done.

### Mode C — `--mode from-truth`

Skip detection entirely and copy a known-good YAML. This is what you use for the synthetic demo:

```bash
uv --project mlx_sam3 run python magnetic_balls/calibrate.py \
    --image  magnetic_balls/sample/sample.png \
    --out    magnetic_balls/sample/calibrated_config.yaml \
    --mode   from-truth \
    --truth  magnetic_balls/sample/sample_config.yaml
```

It literally just copies `--truth` to `--out`. Useful when testing the *detection* pipeline without re-running calibration every time.

---

## After calibration — fill in the outputs

The generated YAML will have placeholder outputs like:

```yaml
circuits:
  - name: large
    num_sections: 50
    outputs:
      - large_output_00
      - large_output_01
      - large_output_02
      ...
```

Replace each placeholder with the real output you want emitted when a ball lands in that section. These can be any string or number — `detect.py` just returns what the config says. Keep the list length exactly equal to `num_sections`; extra entries are ignored, missing entries fall back to the integer section index.

---

## Sanity-checking a calibration

Quickest check — run `detect.py` with `--visualize` on the same image you calibrated from (ideally with a known ball placement). Open the annotated PNG and verify:

1. Each coloured ellipse sits on the real oval in the image.
2. The small dotted ticks on each ellipse are evenly spaced — they're where each section starts.
3. If you placed a ball, the red circle is on top of it and the label reports a plausible section number.

If an ellipse is visibly off, re-run with `--mode manual` and click points more carefully.

---

Next: **[03_detection.md](./03_detection.md)**
