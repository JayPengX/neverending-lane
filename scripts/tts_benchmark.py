"""Phase B0: benchmark CPU text-to-speech candidates for English + Mandarin.

    .venv\\Scripts\\python scripts\\tts_benchmark.py

Writes audio samples to data/tts-bench/ (listen to them!) and timing results to
data/tts-bench/results.json. RTF = synthesis time / audio length (lower is better;
below 1.0 is faster than real time).
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "tts-bench"
MODELS = ROOT / "data" / "tts-models"

EN = ["I can't believe you kept this letter from me for three years.",
      "The tide comes in, the tide goes out, and Lantern Bay keeps its secrets.",
      "Grandma, please. Just listen to me for once!"]
ZH = ["我真不敢相信，你把這封信藏了整整三年。",
      "潮來潮往，燈灣鎮的秘密，總是藏得比海還深。",
      "阿嬤，拜託，你就聽我說一次好不好？"]

PIPER_VOICES = {
    "en": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
    "zh": "https://huggingface.co/rhasspy/piper-voices/resolve/main/zh/zh_CN/huayan/medium/zh_CN-huayan-medium.onnx",
}


def fetch(url: str, dest: Path) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(url, tmp)  # noqa: S310 - fixed model URLs
        tmp.replace(dest)
    return dest


def bench_kokoro() -> dict:
    from engine.production.tts import KokoroTTS

    t0 = time.time()
    tts = KokoroTTS(MODELS)
    tts.ensure_ready()
    tts.synthesize("Hello.", {"en": "af_heart"}, "en", "neutral", OUT / "warmup.ogg")
    tts._zh_phonemes("你好")  # load the Mandarin G2P too
    load = time.time() - t0
    res = {"engine": "Kokoro-82M v1.0 (kokoro-onnx, CPU)", "load_s": round(load, 1), "samples": []}
    for lang, lines, voices in (("en", EN, ["af_heart", "am_michael", "bf_emma"]),
                                ("zh-TW", ZH, ["zf_xiaoxiao", "zm_yunjian", "zf_xiaoyi"])):
        for i, (text, v) in enumerate(zip(lines, voices, strict=True)):
            out = OUT / f"kokoro_{lang}_{i}_{v}.ogg"
            t = time.time()
            dur = tts.synthesize(text, {"en": v, "zh": v, "speed": 1.0}, lang, "neutral", out)
            el = time.time() - t
            res["samples"].append({"lang": lang, "voice": v, "text": text, "audio_s": round(dur, 2),
                                   "synth_s": round(el, 2), "rtf": round(el / dur, 3), "file": out.name})
    return res


def bench_piper() -> dict:
    import wave

    from piper import PiperVoice

    res = {"engine": "Piper 1.x (en_US-lessac-medium, zh_CN-huayan-medium, CPU)", "samples": []}
    t0 = time.time()
    voices = {}
    for k, url in PIPER_VOICES.items():
        onnx = fetch(url, MODELS / "piper" / url.rsplit("/", 1)[1])
        fetch(url + ".json", onnx.with_suffix(".onnx.json"))
        voices[k] = PiperVoice.load(str(onnx))
    res["load_s"] = round(time.time() - t0, 1)
    for lang, lines, key in (("en", EN, "en"), ("zh-TW", ZH, "zh")):
        for i, text in enumerate(lines):
            out = OUT / f"piper_{lang}_{i}.wav"
            t = time.time()
            with wave.open(str(out), "wb") as wf:
                voices[key].synthesize_wav(text, wf)
            el = time.time() - t
            with wave.open(str(out)) as wf:
                dur = wf.getnframes() / wf.getframerate()
            res["samples"].append({"lang": lang, "voice": key, "text": text, "audio_s": round(dur, 2),
                                   "synth_s": round(el, 2), "rtf": round(el / dur, 3), "file": out.name})
    return res


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    results = []
    for fn in (bench_kokoro, bench_piper):
        try:
            r = fn()
        except Exception as exc:
            r = {"engine": fn.__name__, "error": repr(exc)}
        results.append(r)
        print(json.dumps({k: v for k, v in r.items() if k != "samples"}, ensure_ascii=False))
        for s in r.get("samples", []):
            print(f"   {s['lang']:<6} {s['voice']:<12} audio {s['audio_s']:>5}s  synth {s['synth_s']:>5}s  "
                  f"RTF {s['rtf']}")
    (OUT / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
