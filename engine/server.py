"""Show web server: player, archive, cast pages, WebSocket live feed, and the
endpoints the hub uses (``/health``, ``/api/shutdown``)."""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .config import ShowConfig
from .show import Show

log = logging.getLogger("show.server")
PLAYER_DIR = Path(__file__).parent / "static" / "player"
REQUIRED_ARBITER = (1, 0)


class StartRequest(BaseModel):
    language: str | None = None
    subtitles: str | None = None


class NudgeRequest(BaseModel):
    text: str


def create_app(cfg: ShowConfig, show: Show | None = None, on_exit=None) -> FastAPI:
    holder: dict = {"show": show}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if holder["show"] is None:
            holder["show"] = await asyncio.to_thread(Show, cfg)
        s: Show = holder["show"]
        try:
            info = await s.llm.ping()
            v = info.get("arbiter_version")
            if v and tuple(int(x) for x in v.split(".")[:2]) < REQUIRED_ARBITER:
                log.error("hub arbiter API %s is older than required %s", v, REQUIRED_ARBITER)
            log.info("LLM endpoint ok: %s", info)
        except Exception as exc:
            log.warning("LLM endpoint not reachable yet (%s); will retry when producing", exc)
        yield
        await s.shutdown()

    app = FastAPI(title="Neverending Lane", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None)

    def S() -> Show:
        return holder["show"]

    @app.get("/health")
    async def health():
        s = S()
        return {"ok": True, "state": s.state if s else "loading", "version": __version__}

    @app.post("/api/shutdown")
    async def shutdown():
        """Called by the hub on Off: stop the show and save cleanly, then exit."""
        s = S()
        await s.stop("hub")
        s.store.commit()

        async def bye():
            await asyncio.sleep(0.3)
            if on_exit is not None:
                on_exit()  # lets uvicorn shut down cleanly (runs lifespan shutdown)
            else:
                os.kill(os.getpid(), signal.SIGTERM)

        asyncio.get_running_loop().create_task(bye())
        return {"ok": True, "saved": True}

    @app.get("/api/status")
    async def status():
        return S().status()

    @app.post("/api/show/start")
    async def start(req: StartRequest):
        return await S().start(req.language, req.subtitles)

    @app.post("/api/show/stop")
    async def stop():
        return await S().stop("user")

    @app.post("/api/nudge")
    async def nudge(req: NudgeRequest):
        if not cfg.show.allow_viewer_nudges:
            raise HTTPException(403, "nudges are turned off")
        text = req.text.strip()
        if not text:
            raise HTTPException(400, "empty nudge")
        S().director.nudge(text)
        return {"ok": True, "queued": len(S().director.nudges)}

    @app.get("/api/episodes")
    async def episodes():
        return S().episodes()

    @app.get("/api/episodes/{number}")
    async def episode(number: int):
        scenes = S().episode_scenes(number)
        if not scenes:
            raise HTTPException(404, "no aired scenes in that episode")
        return {"number": number, "scenes": scenes}

    @app.get("/api/town")
    async def town():
        w = S().store.world
        return {"town": w.town, "now": w.now,
                "locations": [{"id": l.id, "name_en": l.name_en, "name_zh": l.name_zh, "kind": l.kind,
                               "pos": list(l.pos)} for l in w.locations.values()]}

    @app.get("/api/cast")
    async def cast():
        from .web_api import cast_payload

        return cast_payload(S().store.world)

    @app.get("/api/chronicle")
    async def chronicle():
        from .web_api import chronicle_payload

        return chronicle_payload(S().store)

    @app.get("/api/storylines")
    async def storylines():
        from .web_api import storylines_payload

        return storylines_payload(S().store.world)

    @app.get("/api/portraits")
    async def portraits():
        """Characters with a generated portrait set (from scripts/portrait_studio.py)."""
        root = S().cfg.data_dir / "portraits"
        if not root.exists():
            return {}
        return {d.name: sorted(p.stem for p in d.glob("*.png")) for d in root.iterdir() if d.is_dir()}

    @app.get("/portraits/{cid}/{emotion}.png")
    async def portrait_png(cid: str, emotion: str):
        root = (S().cfg.data_dir / "portraits").resolve()
        p = (root / cid / f"{emotion}.png").resolve()
        if root not in p.parents or not p.exists():
            raise HTTPException(404)
        return FileResponse(p, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/audio/{path:path}")
    async def audio(path: str):
        p = S().audio_path(path)
        if p is None:
            raise HTTPException(404)
        return FileResponse(p, media_type="audio/ogg", headers={"Cache-Control": "public, max-age=31536000"})

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        s = S()
        q = s.subscribe()
        try:
            await socket.send_json(s.hello())

            async def reader():
                while True:
                    msg = await socket.receive_json()
                    if msg.get("type") == "ping":
                        await socket.send_json({"type": "pong"})

            rtask = asyncio.create_task(reader())
            try:
                while True:
                    get = asyncio.create_task(q.get())
                    done, _ = await asyncio.wait({get, rtask}, return_when=asyncio.FIRST_COMPLETED)
                    if rtask in done:
                        get.cancel()
                        break
                    await socket.send_json(get.result())
            finally:
                rtask.cancel()
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            s.unsubscribe(q)

    if PLAYER_DIR.exists():
        app.mount("/assets", StaticFiles(directory=PLAYER_DIR / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str, request: Request):
        index = PLAYER_DIR / "index.html"
        if index.exists():
            f = (PLAYER_DIR / path).resolve()
            if path and PLAYER_DIR.resolve() in f.parents and f.is_file():
                return FileResponse(f)
            return FileResponse(index)
        return HTMLResponse("<h1>Neverending Lane</h1><p>The web player is not built yet: "
                            "run <code>scripts\\build-web.ps1</code>.</p>", status_code=200)

    @app.exception_handler(Exception)
    async def errors(request: Request, exc: Exception):
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse({"error": str(exc)}, status_code=500)

    return app
