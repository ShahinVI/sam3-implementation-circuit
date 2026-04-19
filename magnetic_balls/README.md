# Magnetic Balls — 3-Circuit Position Tracking

Detect 3 magnetic balls on a scene with 3 concentric oval circuits (small inside medium inside large), and for each ball emit the configured output for the angular section it lies in.

> **Prerequisite.** You must have finished **[../SAM3_setup/](../SAM3_setup/README.md)** first. This project loads SAM 3 via the `mlx_sam3` environment.

---

## 30-second demo

From the project root (the folder that contains `mlx_sam3/` and `magnetic_balls/`):

```bash
# 1. Generate a synthetic scene + a pre-filled config so we have something to test with.
uv --project mlx_sam3 run python magnetic_balls/generate_sample.py

# 2. Run detection against the synthetic scene.
uv --project mlx_sam3 run python magnetic_balls/detect.py \
    --image  magnetic_balls/sample/sample.png \
    --config magnetic_balls/sample/sample_config.yaml \
    --visualize
```

Expected console output (values will vary slightly with SAM 3's picks):

```
  [large ]  xy=[..., ...]  angle= 34.0°  section=  4/50  output=large_output_04
  [medium]  xy=[..., ...]  angle=120.0°  section= 10/30  output=medium_output_10
  [small ]  xy=[..., ...]  angle=250.0°  section= 13/20  output=small_output_13
annotated -> magnetic_balls/sample/sample_annotated.png
```

Open `sample_annotated.png` to see the 3 ovals, the section ticks, and red circles on the 3 detected balls with their resolved outputs.

---

## Real-world workflow

Once you have a photo of the actual physical setup (3 concentric oval tracks drawn / mounted on a surface):

1. **Calibrate** — produce a config for that specific camera placement.
   ```bash
   uv --project mlx_sam3 run python magnetic_balls/calibrate.py \
       --image  path/to/your_scene.jpg \
       --out    path/to/your_config.yaml \
       --mode   sam \
       --prompt "oval track" \
       --sections 50 30 20
   ```
   If SAM 3 doesn't pick the ovals out of your scene cleanly, use `--mode manual` and click the perimeter points instead.

2. **Fill in the outputs** — open the YAML and replace the placeholder `large_output_00, large_output_01, …` strings with the real values you want to emit for each section. See **[docs/04_config_schema.md](./docs/04_config_schema.md)**.

3. **Run detection** on a single still photo:
   ```bash
   uv --project mlx_sam3 run python magnetic_balls/detect.py \
       --image  path/to/new_scene.jpg \
       --config path/to/your_config.yaml
   ```
   The script prints 3 outputs, one per circuit.

4. **Or run against a live feed** — camera, RTSP, HTTP, video file, or watched folder. Configure the source in the YAML (`source:` + `cadence:` blocks — see [docs/05_streaming.md](./docs/05_streaming.md)) and run:
   ```bash
   uv --project mlx_sam3 run python magnetic_balls/stream.py \
       --config path/to/your_config.yaml --show
   ```
   One JSON line of results is emitted per sampled frame (default: 1 sample every 4 s).

---

## File map

```
magnetic_balls/
├── README.md                    # this file
├── docs/
│   ├── 01_overview.md           # end-to-end explanation with pictures
│   ├── 02_calibration.md        # how calibrate.py works, all 3 modes
│   ├── 03_detection.md          # how detect.py works on a single image
│   ├── 04_config_schema.md      # every YAML field explained
│   └── 05_streaming.md          # live feeds: source types, cadence, grabber
├── generate_sample.py           # creates a synthetic test scene + config
├── calibrate.py                 # interactive / SAM-based calibration
├── detect.py                    # single-image inference + output mapping
├── stream.py                    # live feed (camera / RTSP / HTTP / video / folder)
├── config.example.yaml          # annotated config template
└── lib/
    ├── circuits.py              # track geometry (stadium / ellipse)
    ├── drawing.py               # OpenCV drawing of tracks, ticks, labels
    ├── sam_runner.py            # thin wrapper around mlx_sam3
    └── output_mapper.py         # section → output lookup
```

---

## Known limits (on purpose — keep it simple)

- Names of the three circuits are fixed strings: `large`, `medium`, `small`.
- Angle reference is fixed: 0° = east (3 o'clock), counter-clockwise.
- The section→output mapping is a flat list, not a range table.
- The ball-to-circuit assignment is by nearest perimeter. If the three ovals are very close in size this may be ambiguous — in practice they're nested with clear gaps, so this is fine.

See **[docs/03_detection.md](./docs/03_detection.md)** for how to change any of these if you need to.
