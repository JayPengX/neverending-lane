"""Text-to-speech. Default: Kokoro (82M, ONNX) on the CPU, so the GPU stays free
for the LLM. English and Mandarin voices, per-character voice + speed, a narrator
voice. Audio is written as Ogg/Opus. A silent engine (duration estimate only) is
used in tests or when Kokoro is not installed.
"""

from __future__ import annotations

import logging
import re
import threading
import urllib.request
from pathlib import Path

log = logging.getLogger("show.tts")

KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
EMOTION_SPEED = {"angry": 1.08, "shocked": 1.05, "happy": 1.04, "sad": 0.92, "crying": 0.88,
                 "loving": 0.95, "worried": 1.0, "smug": 0.97, "embarrassed": 1.03, "neutral": 1.0}
CJK = re.compile(r"[㐀-鿿]")


def estimate_seconds(text: str, lang: str) -> float:
    if lang == "zh-TW" or CJK.search(text):
        return max(1.2, len(CJK.findall(text)) / 4.2 + 0.4)
    return max(1.2, len(text.split()) / 2.6 + 0.4)


class SilentTTS:
    name = "silent"
    sample_rate = 24000

    def synthesize(self, text: str, voice: dict, lang: str, emotion: str, out: Path) -> float | None:
        return None  # no file; the player uses the estimated duration

    def ensure_ready(self) -> None:
        return None


class KokoroTTS:
    name = "kokoro"

    def __init__(self, models_dir: Path) -> None:
        self.dir = Path(models_dir)
        self._k = None
        self._g2p_zh = None
        self._lock = threading.Lock()
        self.sample_rate = 24000

    def ensure_ready(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        for fname, url in KOKORO_FILES.items():
            p = self.dir / fname
            if not p.exists():
                log.info("downloading %s", fname)
                tmp = p.with_suffix(p.suffix + ".part")
                urllib.request.urlretrieve(url, tmp)  # noqa: S310 - fixed release URL
                tmp.replace(p)
        if self._k is None:
            from kokoro_onnx import Kokoro

            self._k = Kokoro(str(self.dir / "kokoro-v1.0.onnx"), str(self.dir / "voices-v1.0.bin"))

    def _zh_phonemes(self, text: str) -> str | None:
        try:
            if self._g2p_zh is None:
                from misaki import zh

                self._g2p_zh = zh.ZHG2P()
            ph, _ = self._g2p_zh(text)
            return ph
        except Exception as exc:
            log.debug("misaki zh g2p unavailable: %s", exc)
            return None

    def synthesize(self, text: str, voice: dict, lang: str, emotion: str, out: Path) -> float | None:
        import soundfile as sf

        self.ensure_ready()
        speed = float(voice.get("speed", 1.0)) * EMOTION_SPEED.get(emotion, 1.0)
        speed = max(0.6, min(1.6, speed))
        with self._lock:
            if lang == "zh-TW":
                v = voice.get("zh", "zf_xiaoxiao")
                ph = self._zh_phonemes(text)
                if ph:
                    samples, sr = self._k.create(ph, voice=v, speed=speed, lang="z", is_phonemes=True)
                else:
                    samples, sr = self._k.create(text, voice=v, speed=speed, lang="cmn")
            else:
                v = voice.get("en", "af_heart")
                samples, sr = self._k.create(text, voice=v, speed=speed,
                                             lang="en-gb" if v.startswith("b") else "en-us")
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), samples, sr, format="OGG", subtype="OPUS")
        return len(samples) / sr


def make_tts(engine: str, models_dir: Path):
    if engine == "kokoro":
        try:
            import kokoro_onnx  # noqa: F401
            import soundfile  # noqa: F401

            return KokoroTTS(models_dir)
        except ImportError as exc:
            log.warning("Kokoro TTS not installed (%s); scenes will be silent", exc)
    return SilentTTS()
