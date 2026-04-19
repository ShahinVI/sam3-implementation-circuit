# 5. Live video streaming

How `stream.py` turns a live camera (or recorded video, or folder) into a steady stream of outputs. Read this after you've understood single-image detection in [03_detection.md](./03_detection.md).

---

## Mental model

A "live video feed" is, to OpenCV, just a generator that keeps handing you BGR images one at a time. `stream.py` wraps that generator with a **sampling policy** and passes each sampled frame through the same `detect.run_image(…)` you already know.

```mermaid
flowchart LR
    Src(["Camera / stream /<br/>file / folder"]) -->|continuous| Grab["Frame grabber<br/>(threaded for live)"]
    Grab -->|newest only, every N s| Sam["SAM 3 +<br/>section mapping"]
    Sam --> Emit(["JSON line on stdout<br/>+ optional annotated PNG"])
```

SAM 3 loads **once** at process start and stays in memory — the 30+ second model load is paid only once, not per frame.

---

## The 5 source types

Everything is declared in the YAML under `source:`. Only the sub-block that matches `source.type` is used; the others are ignored but kept so the schema is self-documenting.

### webcam

USB or built-in camera, selected by index. On macOS index `0` is the default camera.

```yaml
source:
  type: webcam
  webcam:
    index: 0
    width: 1920       # optional resolution hints (backend-dependent)
    height: 1080
    # fps: 30
```

### rtsp

IP camera over RTSP — the most common setup for industrial cameras.

```yaml
source:
  type: rtsp
  rtsp:
    url: "rtsp://username:password@192.168.1.10:554/Streaming/Channels/101"
    transport: tcp    # "tcp" (reliable, default) or "udp" (low-latency)
```

### http

MJPEG, HLS, or any HTTP-served video stream.

```yaml
source:
  type: http
  http:
    url: "http://cam.local/stream.mjpg"
```

### video_file

Pre-recorded video on disk — useful for regression testing against captured footage.

```yaml
source:
  type: video_file
  video_file:
    path: "./recording.mp4"
    start_sec: 0      # skip the first N seconds
```

### image_folder

A folder of JPG/PNG files — useful for batch runs against a captured sequence.

```yaml
source:
  type: image_folder
  image_folder:
    path: "./frames/"
    pattern: "*.jpg"  # glob pattern for files to include
    loop: false       # set true to restart the folder when the end is reached
```

---

## The `cadence` block

```yaml
cadence:
  interval_sec: 4.0    # seconds between processed frames (default)
  max_frames: 0        # 0 = run forever; >0 = stop after N samples
```

Why **4.0** by default: SAM 3 on Apple Silicon takes ~2–4 s per image. Four seconds comfortably accommodates one full inference plus a short sleep, giving a steady "one sample every 4 seconds" rhythm. Tune if your use case needs tighter or looser sampling — but going below ~3 s risks SAM still being busy when the next frame should be processed.

---

## How each source type samples (this is the important part)

All five source types respect `cadence.interval_sec`, but *how* they respect it differs — and the difference matters for latency.

### Live (webcam / rtsp / http) — threaded latest-only grabber

A background thread reads the stream continuously. Every new frame **overwrites** the single frame slot — no queue, no buffer, no backlog. When the main loop wakes up after its sleep, it reads the slot and gets whatever the most recent frame is at that exact moment.

Practical consequence: during a 4-second interval on a 30 fps camera, ~120 frames arrive and ~119 are silently overwritten. The one that's processed is always <100 ms old when SAM starts.

**Why this matters.** A naive implementation that just calls `cap.read()` every 4 seconds would return the *oldest* buffered frame — your "current" reading would actually be 4 seconds stale. The threaded grabber avoids this.

We also set `CAP_PROP_BUFFERSIZE = 1` on the capture as a defence-in-depth for backends that honour it (not all do; the thread is the load-bearing fix).

### video_file — seek forward

Rather than decoding 120 frames and discarding 119, we use `cap.set(CAP_PROP_POS_MSEC, pos * 1000)` to **seek** forward by `interval_sec` each iteration. Only the target frame is decoded.

On a 10-minute 30 fps recording with `interval_sec: 4.0`, you process 150 frames. The file is read 150 times, not 18 000.

### image_folder — iterate with pacing

Walk files in sorted order. If `interval_sec > 0`, sleep between processings so the timing matches a real-time camera.

---

## The output format

One JSON line per sampled frame, written to stdout:

```json
{
  "t": 12.371,
  "sample": 3,
  "infer_sec": 2.103,
  "results": [
    {"circuit": "large",  "ball_xy": [874.2, 259.1], "angle_deg": 34.0,  "section": 4,  "num_sections": 50, "output": "large_output_04"},
    {"circuit": "medium", "ball_xy": [632.5, 174.9], "angle_deg": 120.0, "section": 10, "num_sections": 30, "output": "medium_output_10"},
    {"circuit": "small",  "ball_xy": [466.6, 448.2], "angle_deg": 250.0, "section": 13, "num_sections": 20, "output": "small_output_13"}
  ]
}
```

| Field       | Meaning                                                              |
| ----------- | -------------------------------------------------------------------- |
| `t`         | seconds since the process started                                    |
| `sample`    | zero-based index of this sample (not of the underlying video frame)  |
| `infer_sec` | wall-clock seconds SAM 3 took on this frame                          |
| `results`   | same structure as `detect.py --json`                                 |

Pipe the JSON lines into anything — a file, a Node script, an MQTT publisher, a PLC bridge. Line-buffered, newline-delimited, no framing tricks needed.

---

## CLI reference

Everything has a YAML value; the CLI flags are for **overrides** (one-off tests).

```
uv --project mlx_sam3 run python magnetic_balls/stream.py [options]

Required:
  --config PATH               path to the YAML config

Source override:
  --source S                  override config.source. Accepts:
                              - an integer: webcam index
                              - rtsp://…  or  http[s]://…
                              - a folder path
                              - a video file path

Cadence overrides:
  --interval S                override cadence.interval_sec
  --max-frames N              override cadence.max_frames

Visualisation & ops:
  --show                      open an OpenCV window (press 'q' to quit)
  --out-dir PATH              write annotated frame PNGs to this directory
  --warm                      preload SAM 3 at startup instead of on frame 1
```

---

## Recipes

### Tail a live camera, display on screen

```bash
uv --project mlx_sam3 run python magnetic_balls/stream.py \
    --config path/to/config.yaml --show --warm
```

### Run headless on an RTSP stream, log to a file

```bash
uv --project mlx_sam3 run python magnetic_balls/stream.py \
    --config path/to/config.yaml \
    > /var/log/magnetic_balls.ndjson 2>&1 &
```

### Process a recorded video offline, save every annotated frame

```bash
uv --project mlx_sam3 run python magnetic_balls/stream.py \
    --config path/to/config.yaml \
    --source path/to/recording.mp4 \
    --out-dir ./annotated_frames/
```

### Replay a saved frame-dump in a loop for soak testing

```yaml
source:
  type: image_folder
  image_folder:
    path: "./sample_frames/"
    pattern: "*.jpg"
    loop: true
```

---

## Troubleshooting

| Symptom                                                    | Fix                                                                                             |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| RTSP URL doesn't open                                      | Test with `ffplay` (from Homebrew `brew install ffmpeg`). If `ffplay` works but our script doesn't, set `transport: tcp`. |
| Webcam says "could not open webcam index 0"                | Another app has the camera. Close Zoom / Photo Booth / etc., or try index `1`.                  |
| Results are N × 4s stale                                   | You're on an old build without the threaded grabber. Re-pull.                                   |
| Process memory grows over time                             | OpenCV frames are not being released. Check you're not accumulating `bgr.copy()` outside the main loop. |
| `--show` window is black / frozen                          | On macOS, some RTSP streams need a few seconds to stabilise. First sample always waits up to 10 s for the first frame. |
| Inference is slower than ~4 s / frame                      | Verify MLX is on the GPU: `uv --project mlx_sam3 run python -c "import mlx.core as mx; print(mx.default_device())"` should print `Device(gpu, 0)`. |
| Wrong ball → circuit assignment on a live scene            | The camera angle has shifted since calibration. Re-run `calibrate.py`.                          |
| You need to emit to a PLC / MQTT / HTTP endpoint           | Every result is printed as a standalone JSON line. Pipe stdout into a small adapter script — the stream.py core doesn't need to change. |

---

## When to pick something else

- **Sub-second latency required.** SAM 3 can't deliver. Consider classical CV (HoughCircles, colour segmentation) for the balls once calibration is done — SAM is overkill for a dark dot on a known background.
- **Multi-camera fusion.** `stream.py` handles one source at a time. Run multiple processes, each against its own YAML, and merge their JSON outputs downstream.
- **Cloud deployment.** MLX is Apple-Silicon-only. For a cloud VM you'd swap `sam_runner.py` to use the PyTorch SAM 3 implementation.
