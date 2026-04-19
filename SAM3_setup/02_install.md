# 2. Installation

Follow these steps in order. Each block is copy-pasteable into Terminal.

---

## Step 1. Install the Xcode Command Line Tools

```bash
xcode-select --install
```

If a dialog appears, click **Install**. If you see `xcode-select: error: command line tools are already installed`, skip to step 2.

---

## Step 2. Install Homebrew

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

After it finishes, Homebrew will print two lines to add it to your `PATH`. Copy them and run them, then open a **new** Terminal tab.

Verify:

```bash
brew --version
```

---

## Step 3. Install `uv`

`uv` is the Python package/virtualenv manager we use. It's much faster than `pip` and handles Python versions for us.

```bash
brew install uv
uv --version
```

---

## Step 4. Get the project repo

Ask Aiman for the repo URL or a zip. Clone or unzip it somewhere under your home directory. The repo's top-level folder contains `mlx_sam3/`, `SAM3_setup/`, and `magnetic_balls/` as siblings.

```bash
mkdir -p ~/Desktop/development
cd ~/Desktop/development
git clone <repo-url>          # produces ./<repo-name>/
# or: unzip the archive you were given
cd <repo-name>                 # the folder containing mlx_sam3/
```

From here on, every shell block in this guide assumes you are in the **repo root** — the folder that contains `mlx_sam3/`.

---

## Step 5. Sync the `mlx_sam3` Python environment

From the repo root:

```bash
cd mlx_sam3
uv sync
cd ..
```

This reads `mlx_sam3/pyproject.toml` and creates a virtual environment at `mlx_sam3/.venv` with all dependencies (MLX, torch, torchvision, numpy, pillow, etc.). It takes 1–3 minutes on a normal connection.

Verify the environment:

```bash
uv run python -c "import mlx.core as mx; print('MLX OK, backend:', mx.default_device())"
```

Expected output includes something like `Device(gpu, 0)` — MLX is using the Apple Silicon GPU.

---

## Step 6. Install the project-level extras

For the magnetic-ball detection project you'll also need `pyyaml` and `opencv-python` in the same environment. From the repo root:

```bash
cd mlx_sam3
uv add pyyaml opencv-python
cd ..
```

`opencv-python` is already a transitive dependency of SAM 3, but this command is idempotent.

---

## Step 7. First SAM 3 run (downloads weights)

From the repo root, generate a synthetic scene and run detection against it. This exercises the full pipeline end-to-end.

```bash
# 1. create a synthetic test image + config (no SAM 3 required for this step):
uv --project mlx_sam3 run python magnetic_balls/generate_sample.py

# 2. run detection — THIS is where the ~3.5 GB model downloads on first run:
uv --project mlx_sam3 run python magnetic_balls/detect.py \
    --image  magnetic_balls/sample/sample.png \
    --config magnetic_balls/sample/sample_config.yaml \
    --visualize
```

The **first** run of step 2 will:

1. Download `mlx-community/sam3-image` (~3.5 GB) to `~/.cache/huggingface/hub/`.
2. Load the model into memory (~30–60 s).
3. Print three lines — one per circuit — with the detected ball's section and output.
4. Save an annotated PNG next to the sample image.

Subsequent runs skip the download and just load the cached weights (~20–40 s).

---

## Troubleshooting

### `zsh: command not found: uv`

Homebrew didn't finish adding itself to your shell. Re-run the two `PATH` lines Homebrew printed, or add this to `~/.zshrc`:

```bash
eval "$(/opt/homebrew/bin/brew shellenv)"
```

Then open a new Terminal.

### `ImportError: dlopen(...) Symbol not found` or `wrong architecture`

You're running under Rosetta. Check with `uname -m` — it should print `arm64`. If it prints `x86_64`, your terminal is in x86 mode. Fix:

1. Quit Terminal.
2. In Finder, right-click **Terminal.app** → **Get Info**.
3. Uncheck **Open using Rosetta**.
4. Reopen Terminal.

### `uv sync` fails on a torch build

MLX SAM 3 uses torch as a helper for some tensor ops. If a wheel fails to build, run:

```bash
uv sync --refresh
```

or pin to a prebuilt wheel version:

```bash
uv add "torch==2.9.1" "torchvision==0.24.1"
```

### Weight download fails / hangs

Check your connection. If you're behind a corporate proxy, export `HTTPS_PROXY` and retry. You can also pre-download from the [mlx-community SAM 3 model page](https://huggingface.co/mlx-community/sam3-image) and place the files in `~/.cache/huggingface/hub/`.

### Running out of memory

If the process is killed with `signal 9` during inference, close other apps (especially Chrome) and retry. 16 GB machines can run SAM 3 but only with most other apps closed.

---

Next: **[03_verify.md](./03_verify.md)**
