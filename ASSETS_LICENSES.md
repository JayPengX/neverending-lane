# Asset licenses

Every asset shipped in this repository, with its source and license. Only assets whose
license allows redistribution (CC0 or similar) may be committed. Large binaries go in
Git LFS.

| Asset | Source | License |
|---|---|---|
| Location backgrounds (all kinds) | Drawn procedurally at runtime by `web/src/art.ts` | Original, part of this repo |
| Character portraits and all expressions | Drawn procedurally by `web/src/art.ts` from each character's appearance record | Original, part of this repo |
| Town map, map tokens, title cards | Drawn procedurally by `web/src/stage.ts` | Original, part of this repo |
| Sting ("dun-dun-DUN"), reveal hit, ambient pad | Synthesized at runtime with Web Audio by `web/src/sound.ts` | Original, part of this repo |

No third-party art, music or sound files are included yet.

## Downloaded at runtime (not committed)

| Asset | Source | License |
|---|---|---|
| Kokoro-82M v1.0 TTS model + voices (`data/tts-models/`) | [thewh1teagle/kokoro-onnx releases](https://github.com/thewh1teagle/kokoro-onnx/releases), from [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) | Apache-2.0 |
| bge-small-en-v1.5 embeddings (`data/embed-cache/`) | [BAAI/bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) via fastembed | MIT |
| Piper voices (benchmark only) | [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices) | per voice, see its MODEL_CARD |

Generated audio, generated portraits (Phase B7 portrait studio) and world saves live in
`data/` and are never committed.

## Adding a CC0 pack later

1. Put it under `assets/<pack-name>/` (binaries via Git LFS: `git lfs track "assets/**/*.png"`).
2. Add a row above with the pack's URL and license, and keep its license file next to it.
