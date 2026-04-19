# SAM 3 Setup Guide — macOS (Apple Silicon)

Setup instructions for running **SAM 3** locally on an Apple Silicon Mac, matching the existing environment used on this machine.

> ⚠️ **Apple Silicon only.** This setup uses [MLX](https://github.com/ml-explore/mlx), Apple's on-device ML framework. It will **not** work on Intel Macs, Windows, Linux, or any CPU/CUDA-only setup. If your machine is not an M1/M2/M3/M4 Mac, stop here.

---

## Read these in order

1. **[01_prerequisites.md](./01_prerequisites.md)** — hardware and OS requirements. Check these first.
2. **[02_install.md](./02_install.md)** — step-by-step installation (Homebrew → uv → clone → `uv sync` → first run).
3. **[03_verify.md](./03_verify.md)** — run a sanity check to confirm SAM 3 works on your machine.

Want the whole thing in one shot? Run **[setup.sh](./setup.sh)** (see §02 for what it does).

---

## Quick start (for the impatient)

Run from the **repo root** (the folder that contains `mlx_sam3/`, `SAM3_setup/`, `magnetic_balls/`):

```bash
# 1. Install Homebrew (skip if you already have it)
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# 2. Install uv (Python package manager)
brew install uv

# 3. Sync the mlx_sam3 environment (from repo root)
(cd mlx_sam3 && uv sync && uv add pyyaml opencv-python)

# 4. Generate a synthetic scene (no SAM 3 required yet)
uv --project mlx_sam3 run python magnetic_balls/generate_sample.py

# 5. Run detection (first run downloads ~3.5 GB of SAM 3 weights)
uv --project mlx_sam3 run python magnetic_balls/detect.py \
    --image  magnetic_balls/sample/sample.png \
    --config magnetic_balls/sample/sample_config.yaml \
    --visualize
```

If you see three result lines and an annotated PNG in `magnetic_balls/sample/`, you're done.

---

## What you get

- A working SAM 3 environment powered by MLX (native Apple Silicon, no PyTorch CUDA).
- Python API for text-prompted image segmentation.
- A local web studio for interactive segmentation (optional; see the `mlx_sam3/README.md`).

---

## Troubleshooting

See the end of [02_install.md](./02_install.md#troubleshooting) for the common issues (Python version, architecture mismatch, weight download failures).
