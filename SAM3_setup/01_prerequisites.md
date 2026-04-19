# 1. Prerequisites

Before installing anything, confirm all of the below on the target MacBook.

---

## Hardware

| Requirement                    | How to verify                                                                 |
| ------------------------------ | ----------------------------------------------------------------------------- |
| **Apple Silicon** (M1/M2/M3/M4) | Run `uname -m` in Terminal. Must print `arm64`. If it prints `x86_64`, stop. |
| At least **16 GB RAM**          | Apple Menu → About This Mac. 8 GB will run but swap heavily during inference. |
| At least **10 GB free disk**    | SAM 3 weights are ~3.5 GB; add room for the Python env and sample outputs.    |

> If `uname -m` prints `x86_64`, you are either on an Intel Mac or running an x86 Terminal under Rosetta. Either way, MLX will not work.

---

## Software

| Requirement      | Minimum version | Check command         |
| ---------------- | --------------- | --------------------- |
| **macOS**        | 13.0 (Ventura)  | `sw_vers -productVersion` |
| **Xcode CLT**    | Latest          | `xcode-select -p`        |
| **Homebrew**     | Any recent      | `brew --version`         |
| **Python**       | 3.13+           | *Installed via uv — not needed from system Python* |
| **uv**           | Latest          | `uv --version`           |
| **Node.js** *(optional)* | 18+     | `node --version`         |

- **Xcode Command Line Tools** are required for Homebrew and for some Python wheels to compile if they don't have Apple Silicon prebuilds. Install with: `xcode-select --install`.
- **Node.js** is only needed if you want to run the SAM 3 web studio. You can skip it for the Python-only workflow.

---

## Network

- First-time model load downloads **~3.5 GB** from Hugging Face. Make sure the machine is on a stable connection.
- No Hugging Face login is required for the public SAM 3 weights (`mlx-community/sam3-image`).

---

## Permissions

- The first time you run `uv sync` and the first time SAM 3 loads weights, macOS may prompt for disk access. Allow it.
- If the terminal is running under a restrictive shell profile, confirm you have write access to `~/.cache/huggingface/`.

---

Next: **[02_install.md](./02_install.md)**
