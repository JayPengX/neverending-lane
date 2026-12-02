"""Generate the show's illustrated art set from assets/art/art.yaml.

    .venv-studio\\Scripts\\python scripts\\make_art.py [--only portraits|backgrounds|extras] [--ids mei,tom] [--force]
                                                     [--lease]   # ask the hub's arbiter for a GPU lease first

Portraits: one base portrait per character (txt2img), then every expression is derived
from it with img2img, so the face, hair and outfit stay the same. Backgrounds are removed
(rembg) so portraits sit in scenes like visual-novel sprites. Backgrounds and the map are
painted at 768x432 and refined to 1280x720 with a second img2img pass.

Output (WebP, committed with the repo): assets/art/portraits/<id>/<emotion>.webp,
assets/art/backgrounds/<location>_{day,night}.webp, assets/art/{title,map}.webp,
assets/art/manifest.json. Runtime characters (births, newcomers) go to data/portraits/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "assets" / "art"
MODEL = "Lykon/dreamshaper-8"
EXTERIOR = {"harbor", "lighthouse", "temple", "night_market", "beach", "park"}


def seed_of(key: str) -> int:
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)


class Painter:
    def __init__(self, model: str = MODEL) -> None:
        import torch
        from diffusers import DPMSolverMultistepScheduler, StableDiffusionImg2ImgPipeline, StableDiffusionPipeline

        self.torch = torch
        self.t2i = StableDiffusionPipeline.from_pretrained(model, torch_dtype=torch.float16, safety_checker=None,
                                                           requires_safety_checker=False)
        self.t2i.scheduler = DPMSolverMultistepScheduler.from_config(
            self.t2i.scheduler.config, algorithm_type="dpmsolver++", solver_order=2, use_karras_sigmas=True)
        self.t2i = self.t2i.to("cuda")
        # 8 GB card: slicing keeps everything in VRAM (Windows otherwise spills to system RAM and
        # gets ~5x slower); VAE tiling keeps the big refine decodes small
        self.t2i.enable_attention_slicing()
        self.t2i.vae.enable_tiling()
        self.i2i = StableDiffusionImg2ImgPipeline(**self.t2i.components)
        from diffusers import StableDiffusionInpaintPipeline

        self.inp = StableDiffusionInpaintPipeline(**self.t2i.components)
        self._rembg = None

    @staticmethod
    def find_face(image) -> tuple[float, float, float, float] | None:
        """(cx, cy, rx, ry) as fractions of the image, from OpenCV's face detector."""
        try:
            import cv2
            import numpy as np
        except ImportError:
            return None
        gray = cv2.cvtColor(np.array(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
        found = []
        for name in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
            det = cv2.CascadeClassifier(cv2.data.haarcascades + name)
            faces = det.detectMultiScale(gray, scaleFactor=1.08, minNeighbors=4,
                                         minSize=(image.width // 8, image.width // 8))
            found += [tuple(f) for f in faces]
        if not found:
            return None
        x, y, fw, fh = max(found, key=lambda f: f[2] * f[3])
        w, h = image.size
        # a bit larger than the detector box: brows, mouth and chin must all be inside
        return ((x + fw / 2) / w, (y + fh * 0.55) / h, fw * 0.68 / w, fh * 0.78 / h)

    @staticmethod
    def face_mask(size: tuple[int, int], cx: float = 0.5, cy: float = 0.29, rx: float = 0.2, ry: float = 0.16):
        """Soft ellipse over the face."""
        from PIL import Image, ImageDraw, ImageFilter

        w, h = size
        m = Image.new("L", size, 0)
        ImageDraw.Draw(m).ellipse([w * (cx - rx), h * (cy - ry), w * (cx + rx), h * (cy + ry)], fill=255)
        return m.filter(ImageFilter.GaussianBlur(radius=w * 0.03))

    def expression(self, base, prompt: str, negative: str, seed: int, strength: float = 0.82):
        """Repaint only the face; everything outside the mask stays pixel-identical."""
        from PIL import Image

        if not hasattr(base, "_face"):
            base._face = self.find_face(base)
            print(f"    face at {tuple(round(v, 2) for v in base._face) if base._face else 'not found (default mask)'}",
                  flush=True)
        mask = self.face_mask(base.size, *base._face) if base._face else self.face_mask(base.size)
        # repaint a square crop around the face only (much less VRAM than the whole portrait)
        box = mask.getbbox() or (0, 0, base.width, base.height)
        side = min(base.width, base.height, max(512, (max(box[2] - box[0], box[3] - box[1]) + 96) // 8 * 8))
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        x0 = max(0, min(base.width - side, cx - side // 2))
        y0 = max(0, min(base.height - side, cy - side // 2))
        crop = (x0, y0, x0 + side, y0 + side)
        g = self.torch.Generator("cuda").manual_seed(seed)
        out = self.inp(prompt=prompt, negative_prompt=negative, image=base.crop(crop), mask_image=mask.crop(crop),
                       width=side, height=side, strength=strength, num_inference_steps=32,
                       guidance_scale=7.5, generator=g).images[0]
        full = base.copy()
        full.paste(out, crop[:2])
        return Image.composite(full, base, mask)

    def gen(self, prompt: str, negative: str, w: int, h: int, seed: int, steps: int = 28, cfg: float = 6.5):
        g = self.torch.Generator("cuda").manual_seed(seed)
        return self.t2i(prompt=prompt, negative_prompt=negative, width=w, height=h, num_inference_steps=steps,
                        guidance_scale=cfg, generator=g).images[0]

    def refine(self, image, prompt: str, negative: str, seed: int, strength: float, steps: int = 30,
               cfg: float = 6.5, size: tuple[int, int] | None = None):
        if size:
            from PIL import Image

            image = image.resize(size, Image.LANCZOS)
        g = self.torch.Generator("cuda").manual_seed(seed)
        return self.i2i(prompt=prompt, negative_prompt=negative, image=image, strength=strength,
                        num_inference_steps=steps, guidance_scale=cfg, generator=g).images[0]

    def cutout(self, image, crop: bool = True):
        if self._rembg is None:
            from rembg import new_session

            self._rembg = new_session("isnet-general-use")
        from rembg import remove

        out = remove(image, session=self._rembg, post_process_mask=True)
        if not crop:
            return out
        bbox = out.getbbox()
        return out.crop(bbox) if bbox else out


def headroom(cut) -> float:
    """Empty space above the head in an uncropped cut-out, as a fraction of the height."""
    box = cut.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    return box[1] / cut.height if box else 1.0


def save(img, path: Path, quality: int = 88) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "WEBP", quality=quality, method=6)


def portraits(p: Painter, art: dict, ids: list[str] | None, force: bool, out_root: Path = ART / "portraits",
              extra_chars: dict[str, str] | None = None) -> None:
    style, neg = art["style"]["portrait"], art["style"]["negative"]
    chars = dict(art["characters"])
    chars.update(extra_chars or {})
    for cid, desc in chars.items():
        if ids and cid not in ids:
            continue
        out = out_root / cid
        if (out / "neutral.webp").exists() and not force:
            continue
        t0 = time.time()
        seed = seed_of("portrait:" + cid)
        base_prompt = f"{style}, {desc}, whole head in frame with space above the hair"
        # re-roll until the whole head fits in the picture (no hair cut off by the top edge)
        for attempt in range(8):
            s_ = seed + attempt * 1009
            draft = p.gen(f"{base_prompt}, {art['expressions']['neutral']}", neg, 512, 768, s_)
            if headroom(p.cutout(draft, crop=False)) >= 0.025:
                break
            print(f"    {cid}: head touches the top (seed {s_}), re-rolling", flush=True)
        seed = s_
        base = p.refine(draft, f"{base_prompt}, {art['expressions']['neutral']}", neg, seed, 0.35, size=(640, 960))
        cut = p.cutout(base)
        save(base, out / "_base.webp", 90)
        save(cut, out / "neutral.webp")
        for emo, words in art["expressions"].items():
            if emo == "neutral":
                continue
            # expression words first: they matter most for the repainted face
            strength = {"shocked": 0.93, "angry": 0.88, "crying": 0.88, "sad": 0.86}.get(emo, 0.82)
            img = p.expression(base, f"{words}, {words}, close-up face, {desc}, {style}", neg, seed + 1, strength)
            save(p.cutout(img), out / f"{emo}.webp")
        (out / "_base.webp").unlink(missing_ok=True)
        print(f"  portrait {cid}: {len(art['expressions'])} expressions in {time.time() - t0:.0f}s", flush=True)


def backgrounds(p: Painter, art: dict, ids: list[str] | None, force: bool) -> None:
    style, neg = art["style"]["background"], art["style"]["negative"] + ", person, people, character"
    for lid, desc in art["locations"].items():
        if ids and lid not in ids:
            continue
        for tod in ("day", "night"):
            path = ART / "backgrounds" / f"{lid}_{tod}.webp"
            if path.exists() and not force:
                continue
            light = ("bright daylight, blue sky" if lid in EXTERIOR else "warm daylight through the windows") \
                if tod == "day" else ("at night, moonlight, glowing lanterns and lamps" if lid in EXTERIOR
                                      else "at night, cozy warm lamp light, dark windows")
            prompt = f"{style}, {desc}, {light}"
            seed = seed_of(f"bg:{lid}")  # same seed day and night: same layout, different light
            t0 = time.time()
            for attempt in range(4):
                img = p.gen(prompt, neg, 768, 432, seed + attempt * 7919)
                if not has_blank_border(img):
                    break
                print(f"  background {lid} ({tod}): blank border, re-rolling", flush=True)
            img = p.refine(img, prompt, neg, seed, 0.35, steps=24, size=(1152, 648))
            save(img, path, 86)
            print(f"  background {lid} ({tod}) in {time.time() - t0:.0f}s", flush=True)


def has_blank_border(img, frac: float = 0.05) -> bool:
    """SD 1.5 sometimes paints a letterboxed 'framed picture': flat white/black bands at the edges."""
    import numpy as np

    a = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = a.shape
    k = max(2, int(h * frac))
    for band in (a[:k], a[-k:], a[:, : int(w * frac)], a[:, -int(w * frac):]):
        if band.std() < 6 and (band.mean() > 225 or band.mean() < 12):
            return True
    return False


def extras(p: Painter, art: dict, force: bool) -> None:
    neg = art["style"]["negative"]
    for key in ("title", "map"):
        path = ART / f"{key}.webp"
        if path.exists() and not force:
            continue
        prompt = art["extras"][key]
        seed = seed_of("extra:" + key)
        img = p.gen(prompt, neg + (", text, letters, words" if key == "map" else ", people"), 768, 432, seed)
        img = p.refine(img, prompt, neg, seed, 0.35, size=(1280, 720))
        save(img, path, 86)
        print(f"  {key} done", flush=True)
    path = ART / "portraits" / "_silhouette" / "neutral.webp"
    if force or not path.exists():
        img = p.gen(f"{art['style']['portrait']}, {art['extras']['silhouette']}", neg, 512, 768, seed_of("sil"))
        save(silhouette(p.cutout(img)), path)


def silhouette(cut):
    """Keep only the outline of a cut-out figure, filled with a dark gradient (unknown character)."""
    from PIL import Image

    w, h = cut.size
    grad = Image.new("RGBA", (w, h))
    px = grad.load()
    for y in range(h):
        t = y / h
        for x in range(w):
            px[x, y] = (int(58 - 30 * t), int(50 - 26 * t), int(70 - 34 * t), 255)
    grad.putalpha(cut.split()[3])
    return grad


def _color_word(hexcolor: str, table: dict[str, tuple[int, int, int]]) -> str:
    try:
        r, g, b = (int(hexcolor.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return next(iter(table))
    return min(table, key=lambda k: sum((a - c) ** 2 for a, c in zip(table[k], (r, g, b), strict=True)))


HAIR = {"black": (17, 17, 17), "dark brown": (59, 36, 20), "brown": (138, 90, 43), "light brown": (176, 125, 79),
        "blonde": (201, 166, 107), "grey": (181, 165, 138), "white": (230, 230, 230), "dark blue black": (44, 62, 80)}
SKIN = {"fair": (242, 208, 181), "light": (236, 196, 164), "medium": (227, 184, 150), "tan": (201, 154, 116),
        "brown": (156, 107, 78)}


def describe(p: dict) -> str:
    a = p.get("appearance", {})
    age = p.get("age", 30)
    who = ("girl" if p.get("gender") == "female" else "boy") if age < 16 else \
        ("woman" if p.get("gender") == "female" else "man")
    hair = f"{_color_word(a.get('hair', '#222'), HAIR)} {a.get('hair_style', 'short').replace('_', ' ')} hair"
    skin = f"{_color_word(a.get('skin', '#e0b090'), SKIN)} skin"
    bits = [f"{age} year old {who} from a Taiwanese seaside town", hair, skin]
    if a.get("glasses") == "yes":
        bits.append("glasses")
    if a.get("beard") == "yes":
        bits.append("short beard")
    bits.append(f"dressed as a {p.get('job') or 'local resident'}")
    return ", ".join(bits)


def runtime_portraits(p: Painter, art: dict, show_url: str) -> None:
    """Portraits for residents who appeared after the art set was made (births, newcomers)."""
    import httpx

    people = httpx.get(f"{show_url}/api/cast", timeout=10).json()["people"]
    out_root = ROOT / "data" / "portraits"
    todo = {x["id"]: describe(x) for x in people if x["status"] == "alive"
            and not (ART / "portraits" / x["id"] / "neutral.webp").exists()
            and not (out_root / x["id"] / "neutral.webp").exists()}
    if not todo:
        print("  every resident already has a portrait set")
        return
    portraits(p, {**art, "characters": {}}, None, False, out_root=out_root, extra_chars=todo)


def write_manifest() -> dict:
    portraits_ = {d.name: sorted(f.stem for f in d.glob("*.webp")) for d in sorted((ART / "portraits").glob("*"))
                  if d.is_dir()}
    bgs = sorted(f.stem for f in (ART / "backgrounds").glob("*.webp"))
    m = {"portraits": portraits_, "backgrounds": bgs,
         "title": (ART / "title.webp").exists(), "map": (ART / "map.webp").exists(),
         "map_pins": json.loads((ART / "map_pins.json").read_text()) if (ART / "map_pins.json").exists() else {}}
    (ART / "manifest.json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["portraits", "backgrounds", "extras", "runtime"])
    ap.add_argument("--show-url", default="http://127.0.0.1:8700", help="for --only runtime")
    ap.add_argument("--ids", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--lease", action="store_true", help="take a GPU lease from the hub's arbiter")
    ap.add_argument("--model", default=MODEL)
    args = ap.parse_args()
    art = yaml.safe_load((ART / "art.yaml").read_text(encoding="utf-8"))
    ids = [x for x in args.ids.split(",") if x] or None
    lease = None
    if args.lease:
        import httpx

        lease = httpx.post("http://127.0.0.1:8600/arbiter/lease", json={
            "client": "neverending-lane", "vram_mb": 3500, "priority": "background", "max_seconds": 1800,
            "wait_s": 120}, timeout=180).json()
        if lease.get("status") != "granted":
            sys.exit(f"GPU lease not granted: {lease}")
    try:
        p = Painter(args.model)
        if args.only in (None, "extras"):
            extras(p, art, args.force)
        if args.only in (None, "portraits"):
            portraits(p, art, ids, args.force)
        if args.only in (None, "backgrounds"):
            backgrounds(p, art, ids, args.force)
        if args.only == "runtime":
            runtime_portraits(p, art, args.show_url)
    finally:
        if lease:
            import httpx

            httpx.delete(f"http://127.0.0.1:8600/arbiter/lease/{lease['id']}", timeout=30)
    print(json.dumps({k: (len(v) if isinstance(v, dict | list) else v) for k, v in write_manifest().items()}))


if __name__ == "__main__":
    main()
