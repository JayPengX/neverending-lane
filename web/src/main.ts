import "@fontsource/cormorant-garamond/500.css";
import "@fontsource/cormorant-garamond/600.css";
import "@fontsource/cormorant-garamond/500-italic.css";
import "@fontsource-variable/inter";
import "@fontsource/noto-serif-tc/500.css";
import "@fontsource/noto-serif-tc/700.css";
import "./style.css";
import { api, connect } from "./api";
import { loadArt, preloadScene } from "./assets";
import { icon } from "./icons";
import { archivePage, castPage, chroniclePage, notesPage } from "./pages";
import { Player } from "./player";
import * as sound from "./sound";
import { Stage } from "./stage";
import type { Broll, Lang, Scene, Status } from "./types";

const $ = <T extends HTMLElement = HTMLElement>(sel: string) => document.querySelector(sel) as T;
const prefs = (() => { try { return JSON.parse(localStorage.getItem("nl-prefs") || "{}"); } catch { return {}; } })();
const savePrefs = () => { try { localStorage.setItem("nl-prefs", JSON.stringify(prefs)); } catch { /* private mode */ } };

document.querySelector("#app")!.innerHTML = `
<header class="top">
  <a href="#/" class="brand"><span class="mark">Neverending Lane</span><span class="zh">燈灣鎮</span></a>
  <nav>
    <a href="#/">Watch</a><a href="#/episodes">Episodes</a><a href="#/cast">Cast</a>
    <a href="#/chronicle">Chronicle</a><a href="#/director">Director</a>
  </nav>
</header>
<main>
  <section id="watch">
    <div class="screen" id="screen">
      <div id="stage"></div>
      <div class="vignette"></div>
      <div class="hud-top"><span id="live" class="badge" hidden></span><span id="ep-label"></span></div>

      <div id="hero" class="hero">
        <div class="hero-inner">
          <div class="kicker" id="hero-kicker">Lantern Bay · 燈灣鎮</div>
          <h1>Neverending Lane</h1>
          <p class="tagline">A small seaside town. Twelve neighbours. A secret behind every door.<br/><span lang="zh-Hant">海風、燈籠與秘密交織的小鎮。</span></p>
          <button id="start" class="btn primary">${icon("play")}<span id="start-label">Start the show</span></button>
          <div class="hero-opts">
            <div class="seg" role="radiogroup" aria-label="Dialogue language">
              <button data-lang="zh-TW">中文</button><button data-lang="en">English</button>
            </div>
            <button id="subs-toggle" class="chip" aria-pressed="true">${icon("cc")}<span>Subtitles</span></button>
          </div>
        </div>
      </div>

      <div id="card" class="card-overlay"><div id="card-text"></div></div>

      <div id="caption" class="caption">
        <div id="c-name" class="c-name"></div>
        <div id="c-text" class="c-text"></div>
        <div id="c-sub" class="c-sub"></div>
      </div>

      <div id="gate" class="gate" hidden><button class="btn primary" id="gate-btn">${icon("play")}<span>Join the broadcast</span></button></div>

      <div class="controls" id="controls">
        <button class="icon-btn" id="ctl-subs" title="Subtitles">${icon("cc")}</button>
        <div class="vol"><button class="icon-btn" id="ctl-mute" title="Sound">${icon("volume")}</button>
          <input id="vol" type="range" min="0" max="1" step="0.05" aria-label="Volume" /></div>
        <button class="icon-btn" id="ctl-full" title="Full screen">${icon("expand")}</button>
        <button class="icon-btn danger" id="ctl-stop" title="Stop and save">${icon("stop")}</button>
      </div>

      <div id="replay-bar" class="replay" hidden><span id="replay-title"></span><button class="chip" id="replay-exit">Back to live</button></div>
      <div id="debug" class="debug" hidden></div>
    </div>
    <div class="nowline"><span id="now-story"></span><span id="now-note" class="muted"></span></div>
  </section>
  <section id="page" class="page" hidden></section>
</main>`;

const stage = new Stage();
const player = new Player(stage, {
  wrap: $("#caption"), name: $("#c-name"), text: $("#c-text"), sub: $("#c-sub"),
  card: $("#card"), cardText: $("#card-text"),
});
let status: Status | null = null;
let connected = false;
let nextEpisode = 1;
let live: { scene: Scene | null; started: number; offset: number } = { scene: null, started: 0, offset: 0 };
let replaying = false;
let unlocked = false;

// ---------------------------------------------------------------- preferences
let lang: Lang = prefs.lang ?? "zh-TW";
let subsOn: boolean = prefs.subs !== false;
const vol = $<HTMLInputElement>("#vol");
vol.value = String(prefs.vol ?? 0.85);
sound.setVolume(Number(vol.value));
player.showSubs = subsOn;

function renderPrefs() {
  document.querySelectorAll<HTMLButtonElement>(".seg button").forEach((b) => b.classList.toggle("on", b.dataset.lang === lang));
  $("#subs-toggle").setAttribute("aria-pressed", String(subsOn));
  $("#subs-toggle").classList.toggle("on", subsOn);
  $("#ctl-subs").classList.toggle("on", subsOn);
}
document.querySelectorAll<HTMLButtonElement>(".seg button").forEach((b) => b.addEventListener("click", () => {
  lang = b.dataset.lang as Lang; prefs.lang = lang; savePrefs(); renderPrefs();
}));
const toggleSubs = () => { subsOn = !subsOn; prefs.subs = subsOn; savePrefs(); player.showSubs = subsOn; renderPrefs(); if (!subsOn) $("#c-sub").textContent = ""; };
$("#subs-toggle").onclick = toggleSubs;
$("#ctl-subs").onclick = toggleSubs;
vol.oninput = () => { prefs.vol = Number(vol.value); savePrefs(); sound.setVolume(Number(vol.value)); };
$("#ctl-mute").onclick = () => { const v = Number(vol.value) > 0 ? 0 : (prefs.lastVol ?? 0.85); if (v === 0) prefs.lastVol = Number(vol.value); vol.value = String(v); vol.dispatchEvent(new Event("input")); $("#ctl-mute").innerHTML = icon(v === 0 ? "mute" : "volume"); };
$("#ctl-full").onclick = () => { const el = $("#screen"); document.fullscreenElement ? void document.exitFullscreen() : void el.requestFullscreen?.(); };
renderPrefs();

// ---------------------------------------------------------------- actions
$("#start").onclick = async () => {
  sound.unlock(); unlocked = true;
  const btn = $<HTMLButtonElement>("#start");
  btn.disabled = true;
  try {
    await api("/api/show/start", { language: lang, subtitles: subsOn ? (lang === "zh-TW" ? "en" : "zh-TW") : "none" });
  } catch (e) { $("#now-note").textContent = String(e); }
  btn.disabled = false;
};
$("#ctl-stop").onclick = async () => {
  if (!confirm("Stop the show? The town is saved and the episode ends here.")) return;
  try { await api("/api/show/stop", {}); } catch (e) { $("#now-note").textContent = String(e); }
};
$("#gate-btn").onclick = () => {
  unlocked = true; sound.unlock(); $("#gate").hidden = true;
  if (live.scene) void playLive(live.scene, (Date.now() - live.started) / 1000 + live.offset);
};
$("#replay-exit").onclick = () => {
  replaying = false; $("#replay-bar").hidden = true; player.stop(); player.hideCaption();
  if (live.scene) void playLive(live.scene, (Date.now() - live.started) / 1000 + live.offset); else idleScreen();
};
document.addEventListener("keydown", (e) => {
  if (e.target instanceof HTMLInputElement) return;
  if (e.key === "d" || e.key === "D") $("#debug").hidden = !$("#debug").hidden;
  if (e.key === "f" || e.key === "F") $("#ctl-full").click();
});

// controls fade in on activity
let idleTimer: number | undefined;
const screen = $("#screen");
const wake = () => { screen.classList.add("awake"); clearTimeout(idleTimer); idleTimer = window.setTimeout(() => screen.classList.remove("awake"), 2600); };
screen.addEventListener("pointermove", wake);
screen.addEventListener("pointerdown", wake);

// ---------------------------------------------------------------- playback
function setMode(m: "idle" | "live" | "warming" | "replay") {
  screen.dataset.mode = m;
  $("#hero").hidden = m !== "idle";
}

function idleScreen() {
  setMode("idle");
  player.hideCaption();
  stage.title();
}

async function playLive(scene: Scene, offset: number) {
  if (replaying) return;
  setMode("live");
  if (!unlocked) { $("#gate").hidden = false; return; }
  sound.stopAmbient();
  await player.play(scene, Math.max(0, offset));
}

player.onScene = (s) => {
  if (!s) return;
  const place = s.location ? `${s.location.name_zh} · ${s.location.name_en}` : "";
  $("#now-story").textContent = s.kind === "scene" ? [s.storyline_title, place].filter(Boolean).join("  —  ") : s.title;
};

function showBroll(b: Broll) {
  if (replaying) return;
  player.stop();
  live.scene = null;
  player.locations = b.locations;
  if (status?.state === "idle") return;
  setMode("warming");
  stage.broll(b);
  const cap = $("#caption");
  cap.classList.add("show", "narration");
  $("#c-name").hidden = true;
  $("#c-text").textContent = b.line;
  $("#c-sub").textContent = "";
  if (unlocked) sound.startAmbient();
}

function renderStatus(s: Status) {
  status = s;
  const liveBadge = $("#live");
  const st = connected ? s.state : "offline";
  liveBadge.hidden = !(st === "playing" || st === "warming" || st === "ending" || st === "stopping" || st === "offline");
  liveBadge.className = "badge " + st;
  liveBadge.textContent = ({ playing: "LIVE", warming: "STARTING", ending: "ENDING", stopping: "SAVING", offline: "RECONNECTING" } as Record<string, string>)[st] ?? "";
  $("#ep-label").textContent = s.episode && s.state !== "idle" ? `Season ${s.episode.season} · Episode ${s.episode.number}` : "";
  $("#hero-kicker").textContent = `Lantern Bay · 燈灣鎮 · Episode ${nextEpisode}`;
  $("#start-label").textContent = nextEpisode > 1 ? `Start episode ${nextEpisode}` : "Start the show";
  $("#now-note").textContent = s.state === "warming" ? "  Setting the stage…" : s.state === "idle" ? (s.note || "") : "";
  if (s.state === "idle" && !replaying && !live.scene) idleScreen();
  $("#debug").innerHTML = `state ${s.state} · sim ${s.sim_time}<br/>buffer ${s.buffer.scenes}/${s.buffer.target_scenes} scenes · ${s.buffer.seconds}/${s.buffer.target_seconds}s<br/>produced ${s.produced_s}/${s.target_s}s · avg scene ${s.avg_scene_production_s ?? "–"}s<br/>LLM ${JSON.stringify(s.llm)}<br/>arbiter API ${s.arbiter_version ?? "?"} · population ${s.population}<br/>${s.last_error ? `<span class="err">${s.last_error}</span>` : ""}`;
}

connect((msg) => {
  if (msg.next_episode) nextEpisode = msg.next_episode;
  if (msg.status) renderStatus(msg.status);
  switch (msg.type) {
    case "hello":
      if (msg.scene) { live = { scene: msg.scene, started: Date.now(), offset: msg.offset }; void playLive(msg.scene, msg.offset); }
      else if (msg.broll) showBroll(msg.broll);
      break;
    case "scene":
      live = { scene: msg.scene, started: Date.now(), offset: msg.offset ?? 0 };
      void playLive(msg.scene, msg.offset ?? 0);
      break;
    case "prefetch":
      void preloadScene(msg.scene, 20000);
      break;
    case "broll":
      showBroll(msg as Broll);
      break;
    case "episode_end":
    case "stopped":
      live = { scene: null, started: 0, offset: 0 };
      nextEpisode += msg.type === "episode_end" ? 1 : 0;
      if (!replaying) { player.stop(); sound.stopAmbient(); idleScreen(); }
      void api("/api/status").then(renderStatus).catch(() => {});
      break;
  }
}, (up) => { connected = up; if (status) renderStatus(status); });

async function replay(scenes: Scene[], title: string) {
  location.hash = "#/";
  replaying = true;
  sound.unlock(); unlocked = true;
  setMode("replay");
  $("#gate").hidden = true;
  $("#replay-bar").hidden = false;
  $("#replay-title").textContent = `Rewatching · ${title}`;
  for (const s of scenes) {
    if (!replaying) return;
    await player.play(s, 0);
  }
  replaying = false;
  $("#replay-bar").hidden = true;
  idleScreen();
}

async function route() {
  const r = location.hash.replace(/^#\/?/, "");
  const page = $("#page");
  $("#watch").hidden = r !== "";
  page.hidden = r === "";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", (a as HTMLAnchorElement).hash === "#/" + r || (r === "" && (a as HTMLAnchorElement).hash === "#/")));
  try {
    if (r === "episodes") await archivePage(page, replay);
    else if (r === "cast") await castPage(page, lang);
    else if (r === "chronicle") await chroniclePage(page);
    else if (r === "director") await notesPage(page);
  } catch (e) { page.innerHTML = `<p class="err">${String(e)}</p>`; }
}
window.addEventListener("hashchange", route);

await Promise.all([stage.init($("#stage")), loadArt()]);
api("/api/town").then((t) => (player.locations = t.locations)).catch(() => {});
idleScreen();
void route();
