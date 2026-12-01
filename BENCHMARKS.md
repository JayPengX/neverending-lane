# Benchmarks (Phase B0)

Measured 2026-12-01 on the hub PC: RTX 5060 8 GB, i5-10400F (6 cores), 32 GB RAM, Windows 11.

## LLM through the hub (qwen3:8b via the GPU Arbiter)

From the hub's `BENCHMARKS.md` (local-ai-hub repo): qwen3:8b, fully on the GPU,
~70 tokens/s generation, ~2,900 tokens/s prompt processing, 10/10 valid schema-constrained JSON.

Measured by the show itself (`python -m engine episode --scenes 10`, dialogue in zh-TW):

| What | Result |
|---|---|
| Generation speed seen by the show | ~61 tokens/s |
| One scene draft (12–16 lines, JSON) | 15–20 s |
| Full scene incl. lazy catch-up of new cast + continuity check | 25–95 s, typically ~50 s |
| Spoken length of a scene | ~60–120 s of audio |
| Prompt size (soak test, 50 sim years) | max ~2.1k tokens (budget 6k) |

So one GPU produces scenes about as fast as they play, and the 3-scene / 6-minute buffer
absorbs chat interruptions from the hub (chat is `interactive` and pre-empts the show).

## Text-to-speech (CPU)

`python scripts/tts_benchmark.py` (samples in `data/tts-bench/`). RTF = synthesis time ÷
audio length; below 1 is faster than real time.

| Engine | Load | English RTF | Mandarin RTF | Voices | Notes |
|---|---|---|---|---|---|
| **Kokoro-82M v1.0** (kokoro-onnx, misaki zh G2P) | 15 s | 0.43–0.57 | 0.48–0.52 | ~27 English (US/UK), 8 Mandarin | natural prosody, distinct voices; Mandarin voices have a mainland accent |
| Piper 1.8 (lessac / huayan medium) | 6 s | 0.04 | 0.04–0.05 | 1 per language here | 10× faster but one voice per language → characters would sound alike |
| GPU candidates (CosyVoice, F5-TTS, GPT-SoVITS) | – | – | – | – | not benchmarked: they would need a GPU lease and compete with the LLM; revisit if Taiwan-accented voices matter more than speed |

**Choice: Kokoro on the CPU.** At ~2× real time it voices a 90-second scene in ~45 s, in
parallel with the GPU writing the next scene, and it never needs a GPU lease. Each character
gets a persistent voice (English + Mandarin) with their own speed; per-line emotion adjusts
the speed; kids are recast at 13 and 18. Piper remains a possible fallback for very slow PCs.
Taiwan-accented Mandarin voices are limited in open TTS today (as expected in the plan).

## Soak test (Phase B6)

`python -m engine --data data/soak soak --years 50 --fresh` (rules + lifecycle + Director
storyline machinery, no LLM): 50 sim years in ~25 s.

| Metric | Result |
|---|---|
| Population | stable 12–13 (newcomers hook into existing characters when it drops) |
| Characters ever | 24 (deaths, births, newcomers) |
| Storylines opened and closed | ~180, 14–15 distinct tropes, no trope dominating |
| Event log | ~170k events |
| DB size | ~80 MB after trivial old memories are forgotten and snapshots thinned (was 380 MB) |
| Max prompt | ~2.1k tokens |
| Rebuild from the event log | identical to live state |
