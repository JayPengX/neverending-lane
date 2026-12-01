# Neverending Lane

A persistent, never-ending, AI-generated **soap opera** set in **Lantern Bay (燈灣鎮)**, a
fictional coastal town where Taiwanese and American small-town life blend together. It
runs entirely on a local Windows PC and is watched in a browser, voiced and bilingual
(English / Traditional Chinese).

- 12+ townsfolk with personalities, agendas, secrets, relationships and memories. They age,
  fall in love, feud, have kids, move in and out, and die; the town lasts for generations.
- An AI **Director** runs the town like a TV showrunner: A/B/C plots, beats from setup to
  fallout, drama scoring, reveals, comic relief and a cliffhanger at the end of every episode.
- The world is **event-sourced**: an append-only log is the source of truth, every scene's
  consequences are written back, and the whole world can be rebuilt (or branched) from it.
- **On demand**: press *Start*, the town catches up on what happened off-screen, a voiced
  "Previously on…" plays, and scenes stream with a broadcast-delay buffer. If the buffer ever
  runs dry you get B-roll of the town map, never a spinner.

It is a client app of [local-ai-hub](../local-ai-hub): every LLM call goes through the hub's
GPU Arbiter (API **>=1.0,<2**, pinned in [hub-app.yaml](hub-app.yaml)), so chat on the hub
always pre-empts the show and the buffer absorbs it.

## Requirements

- Windows 10/11, Python 3.12, Node.js 20+, [uv](https://docs.astral.sh/uv/)
- [local-ai-hub](../local-ai-hub) running (or any OpenAI-compatible server for development)
- ~1 GB disk for voices, embeddings and the web build; the world grows ~1–2 MB per sim year
  plus voiced audio

## Setup

```powershell
git clone https://github.com/<you>/neverending-lane.git
cd neverending-lane
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -HubPath ..\local-ai-hub
```

This creates `.venv`, installs the engine, builds the player, downloads the Kokoro voices
and adds the show to the hub's `apps.manifests`. Turn the hub Off and On: the show starts
idle with the hub and appears on the hub dashboard and at `show.<domain>`.

## Watching

Open the show (`http://127.0.0.1:8700`, or `https://show.<domain>` remotely), pick the
dialogue language and subtitles, press **Start the show**. Episodes run about 12 minutes
(configurable) and end on a cliffhanger. **Stop** saves cleanly at any time.

| Page | What |
|---|---|
| Watch | the live show; ⚙ or `D` toggles the debug overlay (buffer, tokens/s, production time) |
| Archive | every episode, rewatchable exactly as aired |
| Cast | portraits, relationship web, family tree |
| Chronicle | the Town Chronicle: every major event, by year |
| Director | active storylines and open threads (spoiler-blurred) and the *Director's nudge* box |

## Command line

```powershell
.venv\Scripts\python -m engine serve                         # what the hub runs (scripts\start.ps1)
.venv\Scripts\python -m engine --data data\dev simulate --days 30 --fresh   # rules-only sim + rebuild check
.venv\Scripts\python -m engine --data data\dev episode --scenes 10 --fresh  # a text-only episode
.venv\Scripts\python -m engine --data data\soak soak --years 50 --fresh     # long-term soak test
.venv\Scripts\python -m engine rebuild-check                 # live state == rebuilt-from-log state?
.venv\Scripts\python -m engine status
```

Standalone (no hub): `scripts\start.ps1 -Standalone http://127.0.0.1:11434/v1` (any
OpenAI-compatible endpoint; arbiter headers are sent and ignored).

## How it works

```
World Sim (rules, lifecycle, lazy catch-up) → Director (storylines, scoring, pacing)
  → Scene Writer (schema-constrained JSON) → Continuity (code validator + LLM check)
  → apply to the event log → Production (subtitles, Kokoro TTS) → Scene Buffer → WebSocket → Player
```

| Folder | |
|---|---|
| `engine/sim` | world state + event reducer, clock and rules, lifecycle, lazy catch-up, seed town |
| `engine/agents` | memory retrieval (recency × importance × relevance), reflection, life summaries |
| `engine/director` | trope library, storyline beats, drama scoring, interventions, newcomers |
| `engine/writer` | Pydantic schemas for all LLM output, the Scene Writer, applying scenes |
| `engine/continuity` | facts ledger context, validator, Simplified→Traditional fallback |
| `engine/production` | subtitles, TTS, scene packaging |
| `engine/scheduler` | job priorities and the broadcast buffer |
| `engine/archive` | SQLite event log, snapshots, LLM call log, scene archive, branching |
| `engine/llm` | the one LLM wrapper (schema, validation, retry, logging, backoff) |
| `prompts/` | versioned prompt templates |
| `web/` | TypeScript + PixiJS player |
| `assets/art/` | the illustrated art set (portraits with 10 expressions, day/night backgrounds, title, aerial map) |

Design rules: every LLM call goes through `engine/llm/client.py`; prompts live only in
`prompts/`; the sim RNG is seeded; state changes only through events; Stop is a clean save;
content is PG-13 by default.

## Art

Everything on screen is painted art in `assets/art/` (committed via Git LFS), generated
locally from the art direction in [assets/art/art.yaml](assets/art/art.yaml) with
DreamShaper 8 (Stable Diffusion 1.5) on the GPU:

- one base portrait per character, then each of the 10 expressions repainted on the face only,
  so every character stays recognisable; backgrounds removed so they sit in scenes like
  visual-novel sprites,
- a day and a night version of every location, the title art and an aerial view of the town.

```powershell
# once: CUDA PyTorch + diffusers in a separate environment (~4 GB)
uv venv --python 3.12 .venv-studio
uv pip install --python .venv-studio\Scripts\python.exe torch torchvision --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv-studio\Scripts\python.exe diffusers transformers accelerate safetensors "rembg[cpu]" pillow pyyaml httpx

.venv-studio\Scripts\python scripts\make_art.py                    # anything missing
.venv-studio\Scripts\python scripts\make_art.py --ids mei --force  # redo one character
.venv-studio\Scripts\python scripts\make_art.py --only runtime --lease   # new residents (show stopped)
```

`--lease` asks the hub's arbiter for a GPU lease first (it unloads the LLM), so painting never
fights the show or chat for VRAM. Never run it during playback.

## Data and backups

World saves are not code. Everything lives in `data/` (gitignored): `world.db` (event log,
snapshots, LLM call log, scenes, episodes), `audio/`, voices and caches.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 -Destination "$env:OneDrive\Backups\neverending-lane"
```

## Development

```powershell
.venv\Scripts\python -m pytest       # mocked LLM, silent TTS: no GPU needed
.venv\Scripts\python -m ruff check .
cd web; npm run dev                  # player with hot reload, proxied to :8700
```

Benchmarks: [BENCHMARKS.md](BENCHMARKS.md). Asset licenses: [ASSETS_LICENSES.md](ASSETS_LICENSES.md).
