"""Offline portrait studio (Phase B7).

Run ONLY while the show is stopped. Asks the hub's arbiter for a GPU lease (which
unloads the LLM), loads a small image model, and batch-generates a consistent portrait
set (one image per expression) for every character that doesn't have one yet.
The player uses these images instead of the procedural portraits when present.

    .venv\\Scripts\\python scripts\\portrait_studio.py [--all] [--model stabilityai/sd-turbo]

Needs the optional GPU extras (CUDA PyTorch + diffusers), installed once with:
    uv pip install --python .venv\\Scripts\\python.exe torch --index-url https://download.pytorch.org/whl/cu128
    uv pip install --python .venv\\Scripts\\python.exe diffusers transformers accelerate
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.archive.store import Store  # noqa: E402
from engine.config import load  # noqa: E402

EXPRESSIONS = {
    "neutral": "calm neutral expression", "happy": "warm genuine smile", "sad": "sad, downcast eyes",
    "angry": "angry, furrowed brows", "shocked": "shocked, wide eyes, mouth open", "crying": "crying, tears",
    "smug": "smug half smile", "loving": "tender loving look, soft smile", "worried": "worried, anxious",
    "embarrassed": "embarrassed, blushing",
}
STYLE = ("soap opera visual novel character portrait, bust shot, facing viewer, soft cel shading, "
         "clean lineart, plain warm gradient background, consistent character design")
NEGATIVE = "text, watermark, extra limbs, deformed, blurry, multiple people, nsfw"


def describe(c) -> str:
    a = c.appearance
    age = c.age(c._now) if hasattr(c, "_now") else 30
    hair = a.get("hair_style", "short").replace("_", " ")
    bits = [f"{age}-year-old {'woman' if c.gender == 'female' else 'man'}", f"{hair} hair (color {a.get('hair')})",
            f"skin tone {a.get('skin')}", f"wearing clothes in {a.get('accent')}"]
    if a.get("glasses") == "yes":
        bits.append("glasses")
    if a.get("beard") == "yes":
        bits.append("short beard")
    bits.append(f"looks like a {c.archetype}, works as {c.job or 'local resident'}")
    return ", ".join(bits)


def lease(arbiter: str, mb: int, seconds: int) -> dict:
    r = httpx.post(f"{arbiter}/arbiter/lease", json={"client": "neverending-lane", "vram_mb": mb,
                                                     "priority": "background", "max_seconds": seconds,
                                                     "wait_s": 120}, timeout=180)
    r.raise_for_status()
    return r.json()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="stabilityai/sd-turbo")
    ap.add_argument("--all", action="store_true", help="regenerate everyone")
    ap.add_argument("--vram-mb", type=int, default=4500)
    ap.add_argument("--steps", type=int, default=4)
    args = ap.parse_args()
    cfg = load()
    try:
        st = httpx.get(f"http://{cfg.server.host}:{cfg.server.port}/api/status", timeout=3).json()
        if st.get("state") not in (None, "idle"):
            sys.exit("Stop the show first: the portrait studio never runs during playback.")
    except httpx.HTTPError:
        pass
    store = Store(cfg.data_dir / "world.db")
    w = store.load()
    out_dir = cfg.data_dir / "portraits"
    todo = [c for c in w.alive() if args.all or not (out_dir / c.id / "neutral.png").exists()]
    if not todo:
        print("Every character already has a portrait set.")
        return
    arbiter = cfg.llm.endpoint.rsplit("/v1", 1)[0]
    held = lease(arbiter, args.vram_mb, 60 * 30)
    if held["status"] != "granted":
        sys.exit(f"GPU lease not granted ({held['status']}); try again when the hub is idle.")
    print(f"GPU lease {held['id']} granted ({held['vram_mb']} MB; unloaded: {held.get('unloaded_model')})")
    try:
        import torch
        from diffusers import AutoPipelineForText2Image

        pipe = AutoPipelineForText2Image.from_pretrained(args.model, torch_dtype=torch.float16,
                                                         variant="fp16").to("cuda")
        for c in todo:
            c._now = w.time
            base = describe(c)
            seed = sum(map(ord, c.id)) * 7919
            (out_dir / c.id).mkdir(parents=True, exist_ok=True)
            t0 = time.time()
            for emo, words in EXPRESSIONS.items():
                g = torch.Generator("cuda").manual_seed(seed)  # same seed per character = consistent face
                img = pipe(prompt=f"{STYLE}, {base}, {words}", negative_prompt=NEGATIVE,
                           num_inference_steps=args.steps, guidance_scale=0.0, width=512, height=512,
                           generator=g).images[0]
                img.save(out_dir / c.id / f"{emo}.png")
            (out_dir / c.id / "meta.json").write_text(json.dumps({"model": args.model, "prompt": base,
                                                                  "seed": seed}), encoding="utf-8")
            print(f"  {c.name_en}: {len(EXPRESSIONS)} expressions in {time.time() - t0:.0f}s")
    finally:
        httpx.delete(f"{arbiter}/arbiter/lease/{held['id']}", timeout=30)
        print("GPU lease released; the LLM reloads on the next request.")
        store.close()


if __name__ == "__main__":
    main()
