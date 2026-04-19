# 3. Verification

Run these three quick checks. If all pass, SAM 3 is ready to use on your Mac.

---

## Check 1 — MLX is using the GPU

```bash
cd ~/Desktop/development/Holcim_IA/alternative_fuel/mlx_sam3
uv run python -c "import mlx.core as mx; print(mx.default_device())"
```

Expected: `Device(gpu, 0)`.
Problem: if it prints `Device(cpu, 0)`, your build fell back to CPU — inference will still work but be ~10× slower. Re-install MLX: `uv add --upgrade mlx`.

---

## Check 2 — SAM 3 can load and run

Create and run this minimal smoke test:

```bash
cd ~/Desktop/development/Holcim_IA/alternative_fuel
uv --project mlx_sam3 run python - <<'PY'
from PIL import Image
from sam3.model_builder import build_sam3_image_model
from sam3.model.sam3_image_processor import Sam3Processor

model = build_sam3_image_model()
processor = Sam3Processor(model, confidence_threshold=0.3)

# Use any existing image in the project
import os, glob
candidates = glob.glob("New folder 2/*.jpg") + glob.glob("approach_*/output*/*.jpg")
assert candidates, "Drop any JPG into the project root to test."
img = Image.open(candidates[0]).convert("RGB")

state = processor.set_image(img)
state = processor.set_text_prompt(state=state, prompt="object")
scores = state.get("scores") or []
print(f"OK — {len(scores)} detections on {candidates[0]}")
PY
```

Expected: `OK — N detections on <some path>` where `N >= 1`.

If the prompt returns 0 detections, try a more specific prompt like `"rock"` or `"stone"` — SAM 3 needs concrete concepts.

---

## Check 3 — End-to-end script with annotated output

```bash
cd ~/Desktop/development/Holcim_IA/alternative_fuel
uv --project mlx_sam3 run python approach_7_sam3/test_single.py
```

Expected: a file `approach_7_sam3/output_folder2/test_combined_<name>.jpg` is written, and the console prints detection scores for each prompt in the list.

Open the output image — you should see colored masks overlaid on detected rocks / stones / metal pieces.

---

## Performance baseline (rough)

On an M2 Pro with 16 GB RAM:

| Phase                       | Time      |
| --------------------------- | --------- |
| First model load (after download) | 30–60 s   |
| Subsequent model load       | 20–40 s   |
| Image embed (1024×768)      | 2–4 s     |
| Text prompt inference       | 0.5–2 s / prompt |

If your numbers are 3–5× worse than this, check that MLX is using the GPU (Check 1 above) and that nothing else is using large amounts of RAM.

---

## You're done

If all three checks pass, go to **[`magnetic_balls/`](../magnetic_balls/)** for the actual project you'll be working on.

If anything failed and is not covered by the troubleshooting section in **[02_install.md](./02_install.md#troubleshooting)**, ping Aiman with:

- `uname -m` output
- `sw_vers` output
- `uv --version` output
- The exact error message
