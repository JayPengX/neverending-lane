# Asset licenses

Every asset shipped in this repository, with its source and license. Only assets whose
license allows redistribution may be committed. Binary art lives in Git LFS
(`assets/art/**/*.webp`, see `.gitattributes`).

## Illustrated art set (`assets/art/`)

| Asset | How it was made | License |
|---|---|---|
| Character portraits, 10 expressions each (`portraits/<id>/<emotion>.webp`) | Generated locally by `scripts/make_art.py` from `assets/art/art.yaml` with **DreamShaper 8** ([Lykon/dreamshaper-8](https://huggingface.co/Lykon/dreamshaper-8), Stable Diffusion 1.5). Expressions are face-only inpaints of one base portrait; backgrounds removed with [rembg](https://github.com/danielgatis/rembg) (isnet-general-use) | Model: CreativeML OpenRAIL-M, which places no claim on generated images; the images are original to this project and part of this repo |
| Location backgrounds, day and night (`backgrounds/<location>_{day,night}.webp`) | Same pipeline, 768×432 then refined to 1152×648 | as above |
| Title art (`title.webp`), aerial town view (`map.webp`), unknown-character silhouette | Same pipeline | as above |
| Map pin layout (`map_pins.json`) | Hand-placed for `map.webp` | part of this repo |

Characters who appear later in the show (births, newcomers) get their portraits painted the
same way when the show is stopped (`scripts/make_art.py` with `--lease`); those images live in
`data/portraits/` and are not committed.

## Code-generated (no files)

| Asset | Source | License |
|---|---|---|
| Sting ("dun-dun-DUN"), reveal hit, ambient pad | Synthesized at runtime with Web Audio (`web/src/sound.ts`) | part of this repo |
| UI icons | Inline SVG (`web/src/icons.ts`) | part of this repo |

## Fonts (bundled into the web build from npm)

| Font | Package | License |
|---|---|---|
| Cormorant Garamond | `@fontsource/cormorant-garamond` | SIL Open Font License 1.1 |
| Inter | `@fontsource-variable/inter` | SIL Open Font License 1.1 |
| Noto Serif TC | `@fontsource/noto-serif-tc` | SIL Open Font License 1.1 |

## Downloaded at runtime (not committed)

| Asset | Source | License |
|---|---|---|
| Kokoro-82M v1.0 TTS model + voices (`data/tts-models/`) | [thewh1teagle/kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases), from [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 |
| bge-small-en-v1.5 embeddings (`data/embed-cache/`) | [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) via fastembed | MIT |
| DreamShaper 8 (only for `scripts/make_art.py`, in the HF cache) | [Lykon/dreamshaper-8](https://huggingface.co/Lykon/dreamshaper-8) | CreativeML OpenRAIL-M |
| Piper voices (benchmark only) | [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) | per voice, see its MODEL_CARD |
