import "./style.css";
import { api, connect } from "./api";
import { archivePage, castPage, chroniclePage, notesPage } from "./pages";
import { Player } from "./player";
import * as sound from "./sound";
import { Stage } from "./stage";
import type { Broll, Lang, Scene, Status } from "./types";

const $ = <T extends HTMLElement = HTMLElement>(sel: string) => document.querySelector(sel) as T;
const prefs = (() => { try { return JSON.parse(localStorage.getItem("nl-prefs") || "{}"); } catch { return {}; } })();
const savePrefs = () => { try { localStorage.setItem("nl-prefs", JSON.stringify(prefs)); } catch { /* private mode */ } };

document.querySelector("#app")!.innerHTML = `
<header>
  <a href="#/" class="brand">Neverending Lane <span>燈灣鎮</span></a>
  <nav><a href="#/">Watch</a><a href="#/archive">Archive</a><a href="#/cast">Cast</a><a href="#/chronicle">Chronicle</a><a href="#/notes">Director</a></nav>
</header>
<main>
  <section id="watch">
    <div id="stage-wrap">
      <div id="stage"></div>
      <div id="card" hidden><div id="card-text"></div></div>
      <div id="dialogue" hidden><div id="d-name"></div><div id="d-text"></div><div id="d-sub"></div></div>
      <div id="gate"><button id="gate-btn">▶ Tap to watch</button><p class="muted">Sound on. 聲音開啟。</p></div>
      <div id="debug" hidden></div>
      <div id="replay-bar" hidden><span id="replay-title"></span><button id="replay-exit">Back to live</button></div>
    </div>
    <div id="controls">
      <span id="pill" class="pill">…</span>
      <button id="startstop" class="primary">Start the show</button>
      <label>Dialogue <select id="lang"><option value="zh-TW">繁體中文</option><option value="en">English</option></select></label>
      <label>Subtitles <select id="subs"><option value="en">English</option><option value="zh-TW">繁體中文</option><option value="none">Off</option></select></label>
      <label class="vol">🔊 <input id="vol" type="range" min="0" max="1" step="0.05" /></label>
      <button id="dbg" title="Debug overlay (D)">⚙</button>
    </div>
    <p id="note" class="muted"></p>
  </section>
  <section id="page" hidden></section>
</main>`;

const stage = new Stage();
const player = new Player(stage, {
  box: $("#dialogue"), name: $("#d-name"), text: $("#d-text"), sub: $("#d-sub"),
  card: $("#card"), cardText: $("#card-text"),
});
let status: Status | null = null;
let connected = false;
let live: { scene: Scene | null; started: number; offset: number } = { scene: null, started: 0, offset: 0 };
let replaying = false;
let unlocked = false;

const lang = $<HTMLSelectElement>("#lang");
const subs = $<HTMLSelectElement>("#subs");
const vol = $<HTMLInputElement>("#vol");
lang.value = prefs.lang ?? "zh-TW";
subs.value = prefs.subs ?? "en";
vol.value = String(prefs.vol ?? 0.8);
sound.setVolume(Number(vol.value));
lang.onchange = () => { prefs.lang = lang.value; savePrefs(); };
subs.onchange = () => { prefs.subs = subs.value; savePrefs(); player.showSubs = subs.value !== "none"; };
vol.oninput = () => { prefs.vol = Number(vol.value); savePrefs(); sound.setVolume(Number(vol.value)); };

$("#gate-btn").onclick = () => {
  unlocked = true;
  sound.unlock();
  $("#gate").hidden = true;
  if (live.scene) void playLive(live.scene, (Date.now() - live.started) / 1000 + live.offset);
};

$("#startstop").onclick = async () => {
  sound.unlock();
  unlocked = true;
  $("#gate").hidden = true;
  const btn = $<HTMLButtonElement>("#startstop");
  btn.disabled = true;
  try {
    if (!status || status.state === "idle") await api("/api/show/start", { language: lang.value, subtitles: subs.value });
    else await api("/api/show/stop", {});
  } catch (e) { $("#note").textContent = String(e); }
  btn.disabled = false;
};

$("#dbg").onclick = () => ($("#debug").hidden = !$("#debug").hidden);
document.addEventListener("keydown", (e) => { if (e.key === "d" && !(e.target instanceof HTMLInputElement)) $("#debug").hidden = !$("#debug").hidden; });
$("#replay-exit").onclick = () => { replaying = false; $("#replay-bar").hidden = true; player.stop(); if (live.scene) void playLive(live.scene, (Date.now() - live.started) / 1000 + live.offset); else stage.titleCard("Neverending Lane", "燈灣鎮 · Lantern Bay"); };

async function playLive(scene: Scene, offset: number) {
  if (replaying || !unlocked) return;
  sound.stopAmbient();
  await player.play(scene, Math.max(0, offset));
}

function renderStatus(s: Status) {
  status = s;
  const labels: Record<string, string> = { idle: "Off air", warming: "Warming up", playing: "On air", ending: "Ending", stopping: "Saving" };
  const pill = $("#pill");
  pill.textContent = connected ? labels[s.state] ?? s.state : "Reconnecting…";
  pill.className = "pill " + (connected ? s.state : "down");
  $("#startstop").textContent = s.state === "idle" ? "Start the show" : "Stop";
  $("#note").textContent = s.note || (s.episode ? `Season ${s.episode.season} · Episode ${s.episode.number}` : "");
  $("#debug").innerHTML = `
    <b>debug</b><br/>state ${s.state} · sim ${s.sim_time}<br/>
    buffer ${s.buffer.scenes}/${s.buffer.target_scenes} scenes · ${s.buffer.seconds}/${s.buffer.target_seconds}s<br/>
    produced ${s.produced_s}/${s.target_s}s · avg scene ${s.avg_scene_production_s ?? "–"}s<br/>
    LLM ${JSON.stringify(s.llm)}<br/>arbiter API ${s.arbiter_version ?? "?"} · pop ${s.population}<br/>
    jobs ${s.jobs.join(", ") || "–"}${s.last_error ? `<br/><span class="err">${s.last_error}</span>` : ""}`;
}

connect((msg) => {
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
    case "broll":
      showBroll(msg as Broll);
      break;
    case "episode_end":
    case "stopped":
      live = { scene: null, started: 0, offset: 0 };
      if (!replaying) { player.stop(); stage.titleCard(msg.type === "stopped" ? "Off air" : "To be continued…", "Neverending Lane · 燈灣鎮"); $("#dialogue").hidden = true; }
      break;
  }
}, (up) => { connected = up; if (status) renderStatus(status); });

function showBroll(b: Broll) {
  if (replaying) return;
  player.locations = b.locations;
  player.stop();
  live.scene = null;
  stage.broll(b);
  const box = $("#dialogue");
  box.hidden = false;
  box.classList.add("narration");
  $("#d-name").hidden = true;
  $("#d-text").textContent = b.line;
  $("#d-sub").textContent = "";
  if (unlocked) sound.startAmbient();
}

async function replay(scenes: Scene[], title: string) {
  location.hash = "#/";
  replaying = true;
  sound.unlock();
  unlocked = true;
  $("#gate").hidden = true;
  $("#replay-bar").hidden = false;
  $("#replay-title").textContent = `Rewatching ${title}`;
  for (const s of scenes) {
    if (!replaying) return;
    await player.play(s, 0);
  }
  replaying = false;
  $("#replay-bar").hidden = true;
}

async function route() {
  const r = location.hash.replace(/^#\/?/, "");
  const page = $("#page");
  $("#watch").hidden = r !== "";
  page.hidden = r === "";
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", (a as HTMLAnchorElement).hash === "#/" + r));
  try {
    if (r === "archive") await archivePage(page, replay);
    else if (r === "cast") await castPage(page, stage, lang.value as Lang);
    else if (r === "chronicle") await chroniclePage(page);
    else if (r === "notes") await notesPage(page);
  } catch (e) { page.innerHTML = `<p class="err">${String(e)}</p>`; }
}
window.addEventListener("hashchange", route);

await stage.init($("#stage"));
api("/api/portraits").then((g) => (stage.generated = g)).catch(() => {});
api("/api/town").then((t) => (player.locations = t.locations)).catch(() => {});
player.showSubs = subs.value !== "none";
void route();
