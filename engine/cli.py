"""Command line for Neverending Lane.

    python -m engine serve                     # the show app (what the hub starts)
    python -m engine simulate --days 30        # rules-only sim, prints the event log (Phase B1)
    python -m engine episode --scenes 10       # a text-only episode via the LLM (Phase B2)
    python -m engine rebuild-check             # rebuild state from the event log and compare
    python -m engine soak --years 50           # headless long-term soak test (Phase B6)
    python -m engine status                    # town summary

Use --data to work on a separate save (e.g. --data data/test) and --fresh to start over.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import shutil
import sys
import time

from .config import ShowConfig, load


def _cfg(args) -> ShowConfig:
    cfg = load(args.config)
    if args.data:
        cfg.storage.data_dir = args.data
    if getattr(args, "fresh", False) and cfg.data_dir.exists():
        shutil.rmtree(cfg.data_dir)
    if getattr(args, "language", None):
        cfg.show.dialogue_language = args.language
    if getattr(args, "standalone", None):
        cfg.llm.endpoint = args.standalone
        cfg.llm.standalone = True
    return cfg


def cmd_serve(args) -> None:
    import uvicorn

    from .server import create_app

    cfg = _cfg(args)
    holder = {}
    app = create_app(cfg, on_exit=lambda: setattr(holder["server"], "should_exit", True))
    server = uvicorn.Server(uvicorn.Config(app, host=cfg.server.host, port=cfg.server.port,
                                           log_level="info", access_log=False))
    holder["server"] = server
    server.run()


def _store(cfg: ShowConfig):
    from .archive.store import Store
    from .sim.seed import seed_town

    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(cfg.data_dir / "world.db")
    store.load()
    if store.event_count() == 0:
        t = cfg.town
        seed_town(store, t.name_en, t.name_zh, t.start_date)
    return store


def cmd_simulate(args) -> None:
    from .sim.rules import advance_time

    cfg = _cfg(args)
    store = _store(cfg)
    w = store.world
    start_id = w.last_event_id
    before = {k: (r.affection, r.trust, r.rivalry) for k, r in w.relationships.items()}
    t0 = time.time()
    advance_time(store, cfg.town.seed, args.days * 24, (cfg.town.population_min, cfg.town.population_max))
    if args.catch_up:
        asyncio.run(_catch_up_some(cfg, store, args.catch_up))
    store.commit()
    print(f"Simulated {args.days} days in {time.time() - t0:.1f}s. Now {w.now}. "
          f"Events: {store.event_count()} (+{w.last_event_id - start_id}).")
    shown = {"stats_batch", "secret_pressure", "pressure_updated", "clock_advanced", "positions"}
    print("\nEVENT LOG (interesting events):")
    for ev in store.events(after_id=start_id):
        if ev["type"] in shown:
            continue
        p = ev["payload"]
        desc = p.get("entry", {}).get("text") or p.get("memory", {}).get("text") or json.dumps(p, ensure_ascii=False)[:140]
        print(f"  {ev['sim_time']}  {ev['type']:<20} [{ev['source']}] {desc}")
    print("\nRELATIONSHIP CHANGES (affection, trust, rivalry):")
    for k, r in sorted(w.relationships.items()):
        old = before.get(k)
        new = (r.affection, r.trust, r.rivalry)
        if old and old != new:
            print(f"  {k[0]:>8} -> {k[1]:<8} {old} -> {new}")
    print("\nTOP SECRET PRESSURE:")
    for s in sorted(w.secrets.values(), key=lambda s: -s.reveal_pressure)[:5]:
        print(f"  {s.id}: {s.reveal_pressure:.1f}  {s.text[:80]}")
    _rebuild_report(store)


async def _catch_up_some(cfg, store, n: int) -> None:
    from .agents.memory import MemoryIndex, make_embedder
    from .llm.client import LLMClient
    from .sim.catchup import catch_up

    llm = LLMClient(cfg.llm, store)
    mem = MemoryIndex(store, make_embedder("hash"))
    for c in sorted(store.world.alive(), key=lambda c: -c.pressure.get("secret", 0))[:n]:
        out = await catch_up(store, llm, mem, c.id)
        if out:
            print(f"  catch-up {c.name_en}: {out.summary}")
    store.commit()
    await llm.aclose()


def _rebuild_report(store) -> bool:
    live = store.world.to_dict()
    rebuilt = store.rebuild(use_snapshot=False).to_dict()
    ok = live == rebuilt
    print(f"\nREBUILD CHECK: state rebuilt from {store.event_count()} events "
          f"{'MATCHES' if ok else 'DOES NOT MATCH'} the live state.")
    if not ok:
        for key in live:
            if live[key] != rebuilt[key]:
                print(f"  differs: {key}")
    return ok


def cmd_rebuild(args) -> None:
    store = _store(_cfg(args))
    sys.exit(0 if _rebuild_report(store) else 1)


def cmd_episode(args) -> None:
    asyncio.run(_episode(args))


async def _episode(args) -> None:
    from .agents.memory import MemoryIndex, make_embedder
    from .director.director import Director
    from .llm.client import LLMClient, LLMInvalid
    from .sim.catchup import catch_up, needs_catch_up
    from .sim.rules import advance_time
    from .writer.writer import SceneRejected, SceneWriter, apply_scene

    cfg = _cfg(args)
    store = _store(cfg)
    llm = LLMClient(cfg.llm, store)
    mem = MemoryIndex(store, make_embedder("fastembed", cache_dir=str(cfg.data_dir / "embed-cache")))
    director = Director(store, cfg.town.seed, llm=llm, rating=cfg.town.content_rating,
                        comic_every_n=cfg.show.comic_every_n)
    writer = SceneWriter(store, llm, mem, cfg.show.dialogue_language, cfg.town.content_rating,
                         tuple(cfg.show.scene_lines))
    pop = (cfg.town.population_min, cfg.town.population_max)
    print(f"=== {store.world.town['name_en']} — text episode, {args.scenes} scenes, "
          f"dialogue in {writer.language} ===\n")
    t_all = time.time()
    done = 0
    while done < args.scenes:
        t0 = time.time()
        brief = await director.next_scene(cliffhanger=(done == args.scenes - 1))
        advance_time(store, cfg.town.seed, brief.hours_later, pop)
        for cid in brief.cast:
            if needs_catch_up(store, cid):
                await catch_up(store, llm, mem, cid, priority="normal")
        try:
            draft = await writer.write(brief, priority="normal")
        except (SceneRejected, LLMInvalid) as exc:
            print(f"  (scene rejected: {exc})\n")
            continue
        done += 1
        sid = f"cli{int(t_all)}s{done}"
        apply_scene(store, brief, draft, sid)
        director.after_scene(brief, draft.summary)
        store.commit()
        w = store.world
        loc = w.locations[brief.location]
        print(f"--- Scene {done} [{brief.slot}-plot · {brief.storyline_title} · {brief.beat}] "
              f"{w.time:%a %d %b %Y %H:%M} @ {loc.name_en} ({time.time() - t0:.0f}s)")
        if brief.intervention:
            print(f"    (complication: {brief.intervention})")
        for s in draft.shots:
            if s.type == "line":
                c = w.characters[s.speaker]
                nm = c.name_zh if writer.language == "zh-TW" else c.name_en
                act = f" *{s.action}*" if s.action else ""
                print(f"  {nm} ({s.emotion}){act}: {s.text}")
            elif s.type == "narration" and s.text:
                print(f"  [Narrator] {s.text}")
            elif s.type in ("reaction", "action") and (s.action or s.character):
                c = w.characters.get(s.character)
                print(f"  ({c.name_en if c else ''} {s.action or s.emotion})")
        changes = [f"{c.type}:{c.character}->{c.target or ','.join(c.to)}" for c in draft.state_changes]
        print(f"  >> {draft.summary}")
        if changes:
            print(f"  >> changes: {', '.join(changes)}")
        if brief.cliffhanger:
            print("  >> CLIFFHANGER")
        print()
    print("=== Storylines ===")
    for s in store.world.storylines.values():
        print(f"  [{s.slot}] {s.title} ({s.trope}) — {s.status}, beat {s.beat}, {s.scene_count} scenes")
    print(f"\nLLM: {llm.stats.as_dict()}  total {time.time() - t_all:.0f}s")
    await llm.aclose()
    store.close()


def cmd_status(args) -> None:
    store = _store(_cfg(args))
    w = store.world
    print(f"{w.town['name_en']} — {w.now} — episode {w.episode} — {store.event_count()} events")
    for c in sorted(w.characters.values(), key=lambda c: c.id):
        print(f"  {c.id:<9} {c.name_en:<16} {c.age(w.time):>3} {c.status:<10} {c.job or '':<22} "
              f"mood {c.mood:+4d} on-screen {c.screen_count}")


def cmd_branch(args) -> None:
    """'What if Mei never found the letter?': copy the world as of an event into a new save."""
    store = _store(_cfg(args))
    upto = args.at_event
    if args.before_scene:
        row = store.db.execute("SELECT MIN(id) FROM events WHERE origin = ?", (f"scene:{args.before_scene}",)).fetchone()
        if not row or row[0] is None:
            sys.exit(f"no events for scene {args.before_scene}")
        upto = row[0] - 1
    from pathlib import Path

    dest = Path(args.to) / "world.db"
    store.branch(dest, upto_event=upto)
    print(f"Branched at event {upto or store.world.last_event_id} into {dest}. Run it with: --data {args.to}")


def cmd_soak(args) -> None:
    from .soak import run_soak

    cfg = _cfg(args)
    run_soak(cfg, years=args.years, catch_up_sample=args.catch_up)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="engine")
    p.add_argument("--config", default=None)
    p.add_argument("--data", default=None, help="data folder (a separate save)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    s = sub.add_parser("simulate")
    s.add_argument("--days", type=int, default=30)
    s.add_argument("--catch-up", type=int, default=0, help="LLM catch-up for N characters afterwards")
    s.add_argument("--fresh", action="store_true")
    e = sub.add_parser("episode")
    e.add_argument("--scenes", type=int, default=10)
    e.add_argument("--fresh", action="store_true")
    e.add_argument("--language", choices=["en", "zh-TW"])
    e.add_argument("--standalone", metavar="URL", help="any OpenAI-compatible endpoint instead of the hub")
    sub.add_parser("rebuild-check")
    sub.add_parser("status")
    b = sub.add_parser("branch")
    b.add_argument("--to", required=True, help="folder for the new save, e.g. data/what-if")
    b.add_argument("--at-event", type=int, default=None, help="keep events up to this id")
    b.add_argument("--before-scene", default=None, help="branch just before a scene id, e.g. e3s5")
    k = sub.add_parser("soak")
    k.add_argument("--years", type=int, default=50)
    k.add_argument("--catch-up", type=int, default=0)
    k.add_argument("--fresh", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.WARNING if args.cmd != "serve" else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    {"serve": cmd_serve, "simulate": cmd_simulate, "episode": cmd_episode, "rebuild-check": cmd_rebuild,
     "status": cmd_status, "soak": cmd_soak, "branch": cmd_branch}[args.cmd](args)


if __name__ == "__main__":
    main()
