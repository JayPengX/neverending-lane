# Changelog

Versions follow [Semantic Versioning](https://semver.org/). Requires the hub's arbiter API **>=1.0,<2**.

## [0.2.0] - 2026-12-02

### Changed
- Real illustrated art replaces the procedural drawings: painted character portraits with 10
  expressions each (consistent faces via face-only inpainting), day/night backgrounds for all
  22 locations, title art and an aerial town view with location pins (`scripts/make_art.py`,
  `assets/art/`, Git LFS).
- Player redesign: cinematic title screen, borderless captions with gold name plates and serif
  dialogue (Cormorant Garamond, Noto Serif TC, Inter), minimal auto-hiding controls, Ken Burns
  backgrounds with cross-fades, portrait-card cast pages with a detail drawer, refined
  episodes, chronicle and director pages.
- Scenes are preloaded (art + audio) and the next scene is prefetched while one plays.

## [0.1.0] - 2026-12-01

### Added
- Event-sourced world (SQLite event log, snapshots with thinning, rebuild equality, branching),
  Canon Facts Ledger, open-thread tracker, Lore Bible, LLM call log, scene archive, episodes.
- Lantern Bay seed town: 12 characters with interlocking secrets, agendas and families.
- Rules engine (clock, daily drift, secret pressure, schedules, off-screen interactions),
  lifecycle engine (aging, illness, death, dating, marriage, divorce, pregnancy, birth, jobs,
  population control, voice recasting), newcomers that hook into existing characters.
- Lazy catch-up, memory stream retrieval (recency × importance × relevance), reflection,
  life summaries, forgetting trivia.
- Director: trope library (A/B/C plots), beats, drama scoring, interventions, anti-repetition,
  reveals at the climax, cliffhangers, season finales, viewer nudges.
- Scene Writer with schema-constrained JSON, code validator with repairs, LLM continuity check,
  Simplified→Traditional fallback, write-back of every scene's consequences.
- Production: subtitles, Kokoro TTS (CPU) in parallel with writing, broadcast buffer, B-roll.
- Web player (TypeScript + PixiJS): close-up and map modes, procedural portraits and
  backgrounds, synthesized stings, archive/rewatch, cast + relationship web + family tree,
  Town Chronicle, Director's notes with spoilers, debug overlay.
- Hub integration: `hub-app.yaml`, `/health`, `/api/shutdown` (clean save), arbiter headers,
  standalone mode. Benchmarks, soak test, CI.
