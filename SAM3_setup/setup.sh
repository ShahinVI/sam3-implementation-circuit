#!/usr/bin/env bash
# SAM 3 setup helper for macOS (Apple Silicon).
# Run:  bash SAM3_setup/setup.sh
# This automates steps 1-5 of 02_install.md. You still need the project repo cloned/unzipped.

set -e

# -------- sanity checks --------

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "ERROR: This script is for macOS only. Detected: $(uname -s)" >&2
  exit 1
fi

if [[ "$(uname -m)" != "arm64" ]]; then
  echo "ERROR: Apple Silicon (arm64) required. Detected: $(uname -m)" >&2
  echo "If this IS an M-series Mac, you are running Terminal under Rosetta." >&2
  echo "Quit Terminal, right-click Terminal.app > Get Info, uncheck 'Open using Rosetta', reopen." >&2
  exit 1
fi

echo "==> macOS $(sw_vers -productVersion) on arm64 — OK"

# -------- Xcode CLT --------

if ! xcode-select -p >/dev/null 2>&1; then
  echo "==> Installing Xcode Command Line Tools (dialog may appear)..."
  xcode-select --install || true
  echo "Wait for the dialog to finish, then re-run this script."
  exit 0
fi
echo "==> Xcode CLT — OK"

# -------- Homebrew --------

if ! command -v brew >/dev/null 2>&1; then
  echo "==> Installing Homebrew..."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  # Ensure shellenv is loaded for the rest of this script.
  if [[ -x /opt/homebrew/bin/brew ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
  fi
fi
echo "==> brew $(brew --version | head -1) — OK"

# -------- uv --------

if ! command -v uv >/dev/null 2>&1; then
  echo "==> Installing uv..."
  brew install uv
fi
echo "==> uv $(uv --version) — OK"

# -------- find the project root --------

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

if [[ ! -d "$PROJECT_ROOT/mlx_sam3" ]]; then
  echo "ERROR: Could not find mlx_sam3/ in $PROJECT_ROOT" >&2
  echo "Make sure this script is run from inside a cloned/unzipped copy of the project." >&2
  exit 1
fi

# -------- uv sync --------

echo "==> Running uv sync in $PROJECT_ROOT/mlx_sam3 ..."
(cd "$PROJECT_ROOT/mlx_sam3" && uv sync)

# -------- project extras --------

echo "==> Adding pyyaml + opencv-python to the env ..."
(cd "$PROJECT_ROOT/mlx_sam3" && uv add pyyaml opencv-python)

# -------- smoke test --------

echo ""
echo "==> MLX device check:"
(cd "$PROJECT_ROOT/mlx_sam3" && uv run python -c "import mlx.core as mx; print('   ', mx.default_device())")

echo ""
echo "========================================================================"
echo "Setup complete."
echo ""
echo "Next step — run the first SAM 3 inference (downloads ~3.5 GB of weights):"
echo ""
echo "  cd $PROJECT_ROOT"
echo "  uv --project mlx_sam3 run python approach_7_sam3/test_single.py"
echo ""
echo "Then see:  SAM3_setup/03_verify.md"
echo "========================================================================"
