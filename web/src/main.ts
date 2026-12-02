import "@fontsource/cormorant-garamond/500.css";
import "@fontsource/cormorant-garamond/600.css";
import "@fontsource-variable/inter";
import "@fontsource/noto-serif-tc/500.css";
import "@fontsource/noto-serif-tc/700.css";
import "./style.css";
import { api, connect } from "./api";
import { backgroundUrl, loadArt, portraitUrl, titleUrl } from "./assets";
import { icon } from "./icons";
import { castPage, chroniclePage, notesPage } from "./pages";
import { Player } from "./player";
import * as sound from "./sound";
import { Stage } from "./stage";
import type { Broll, Episode, Lang, Scene, Status } from "./types";

const $ = <T extends HTMLElement = HTMLElement>(sel: string, root: ParentNode = document) => root.querySelector(sel) as T;
const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const store = <T,>(key: string, fallback: T): T => { try { return JSON.parse(localStorage.getItem(key) || "null") ?? fallback; } catch { return fallback; } };
const save = (key: string, v: unknown) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* private mode */ } };
const prefs = store<Record<string, any>>("nl-prefs", {});
const progress = store<Record<string, { t: number; done?: boolean }>>("nl-progress", {});
const fmt = (s: number) => { s = Math.max(0, Math.floor(s)); const m = Math.floor(s / 60); return `${m}:${String(s % 60).padStart(2, "0")}`; };
const epSummary = (e: Episode) => (lang === "zh-TW" ? e.summary_zh || e.summary : e.summary || e.summary_zh) || "";
const epTitle = (e: Episode, lang: Lang) => (lang === "zh-TW" ? e.title?.["zh-TW"] : e.title?.en) || e.title?.en || `Episode ${e.number}`;

document.querySelector("#app")!.innerHTML = `
<header class="nav" id="nav">
  <a href="#/" class="logo"><span>Neverending Lane</span><em>燈灣鎮</em></a>
  <nav><a href="#/">Home</a><a href="#/episodes">Episodes</a><a href="#/cast">Cast</a><a href="#/chronicle">Chronicle</a><a href="#/director">Director</a></nav>
</header>
<main id="view"></main>

<section id="watch" class="watch" hidden>
  <div class="screen" id="screen">
    <div id="stage"></div>
    <div class="vignette"></div>
    <div id="card" class="card-overlay"><div id="card-text"></div></div>
    <div id="caption" class="caption"><div id="c-name" class="c-name"></div><div id="c-text" class="c-text"></div><div id="c-sub" class="c-sub"></div></div>
    <div class="waiting" id="waiting" hidden><div class="spin"></div><div id="waiting-text">Setting the stage…</div></div>
    <div class="taps"><div data-tap="-10"></div><div data-tap="0"></div><div data-tap="10"></div></div>
    <div class="flash" id="flash"></div>

    <div class="chrome" id="chrome">
      <div class="topbar">
        <button class="icon-btn" id="w-back" aria-label="Back">${icon("back", 26)}</button>
        <div class="w-title"><b id="w-title"></b><span id="w-sub"></span></div>
        <span class="live-pill" id="w-live" hidden>LIVE</span>
      </div>
      <button class="big-play" id="big-play" aria-label="Play">${icon("play", 38)}</button>
      <div class="bottombar">
        <div class="seek" id="seek"><div class="seek-track"><div class="seek-avail" id="seek-avail"></div><div class="seek-fill" id="seek-fill"></div><div id="seek-ticks"></div></div><div class="seek-knob" id="seek-knob"></div><div class="seek-tip" id="seek-tip"></div></div>
        <div class="ctl-row">
          <button class="icon-btn" id="c-play" aria-label="Play">${icon("play", 26)}</button>
          <button class="icon-btn" id="c-back10" aria-label="Back 10 seconds">${icon("back10", 24)}</button>
          <button class="icon-btn" id="c-fwd10" aria-label="Forward 10 seconds">${icon("fwd10", 24)}</button>
          <div class="vol"><button class="icon-btn" id="c-mute" aria-label="Mute">${icon("volume", 22)}</button><input id="c-vol" type="range" min="0" max="1" step="0.05" aria-label="Volume" /></div>
          <span class="time" id="c-time">0:00 / 0:00</span>
          <button class="chip-live" id="c-golive" hidden>${icon("live", 12)}<span>LIVE</span></button>
          <span class="grow"></span>
          <button class="icon-btn" id="c-prev" aria-label="Previous scene" title="Previous scene">${icon("prev", 22)}</button>
          <button class="icon-btn" id="c-next" aria-label="Next scene" title="Next scene">${icon("next", 22)}</button>
          <button class="icon-btn" id="c-subs" aria-label="Subtitles" title="Subtitles">${icon("cc", 24)}</button>
          <button class="icon-btn" id="c-full" aria-label="Full screen" title="Full screen">${icon("expand", 22)}</button>
        </div>
      </div>
    </div>

    <div class="endcard" id="endcard" hidden></div>
  </div>
  <div class="watch-info" id="watch-info"></div>
</section>`;

const stage = new Stage();
const player = new Player(stage, {
  wrap: $("#caption"), name: $("#c-name"), text: $("#c-text"), sub: $("#c-sub"),
  card: $("#card"), cardText: $("#card-text"),
});
const screen = $("#screen");
const watchEl = $("#watch");

let lang: Lang = prefs.lang ?? "zh-TW";
let subsOn: boolean = prefs.subs !== false;
let status: Status | null = null;
let connected = false;
let episodes: Episode[] = [];
let nextEpisode = 1;
/** The broadcast as the server sees it. */
const live: { now: { scene: Scene; offset: number; at: number } | null; broll: Broll | null } = { now: null, broll: null };
let watching: { kind: "vod"; ep: number } | { kind: "live"; ep: number } | null = null;

player.showSubs = subsOn;
sound.setVolume(prefs.vol ?? 0.85);
$<HTMLInputElement>("#c-vol").value = String(prefs.vol ?? 0.85);
document.addEventListener("pointerdown", () => sound.unlock(), { capture: true });

// ===================================================================== data
async function refreshEpisodes() {
  try { episodes = await api<Episode[]>("/api/episodes"); } catch { /* keep */ }
}
const isAiring = () => !!status && !["idle"].includes(status.state);
const airingEp = () => (isAiring() ? status?.episode?.number ?? null : null);

// ===================================================================== home
function stillOf(e: Episode): string {
  return e.still ? backgroundUrl(e.still.location, e.still.sim_time) : titleUrl();
}

function epCard(e: Episode): string {
  const p = progress[e.number];
  const pct = p ? (p.done ? 100 : Math.min(100, (p.t / Math.max(1, e.minutes * 60)) * 100)) : 0;
  const leads = e.lead.slice(0, 2).map((id, i) => `<img class="lead l${i}" src="${portraitUrl(id)}" alt="" loading="lazy" />`).join("");
  return `<a class="ep-card" href="#/watch/${e.airing ? "live" : e.number}">
    <div class="thumb" style="background-image:url('${stillOf(e)}')">${leads}
      <span class="ep-no">E${e.number}</span>${e.airing ? `<span class="live-pill">LIVE</span>` : ""}
      <span class="play-hover">${icon("play", 30)}</span>
      ${pct ? `<span class="bar"><i style="width:${pct}%"></i></span>` : ""}
    </div>
    <div class="ep-meta"><b>${esc(epTitle(e, lang))}</b><span>${e.airing ? "Airing now" : `${Math.max(1, Math.round(e.minutes))} min`} · ${esc(e.sim_start?.slice(0, 10))}</span>
    ${epSummary(e) ? `<p>${esc(epSummary(e))}</p>` : ""}</div></a>`;
}

/** What the big Play button does: resume, the next unwatched episode, or the live one. */
function primaryAction(): { label: string; sub: string; href: string } | null {
  const air = airingEp();
  if (air) return { label: "Watch live", sub: `Episode ${air} is on now`, href: "#/watch/live" };
  if (!episodes.length) return null;
  const unfinished = episodes.find((e) => progress[e.number] && !progress[e.number].done && progress[e.number].t > 5);
  if (unfinished) return { label: `Resume E${unfinished.number}`, sub: `${fmt(progress[unfinished.number].t)} watched`, href: `#/watch/${unfinished.number}` };
  const unseen = episodes.find((e) => !progress[e.number]?.done);
  if (unseen) return { label: `Play E${unseen.number}`, sub: epTitle(unseen, lang), href: `#/watch/${unseen.number}` };
  return null;
}

async function homePage(el: HTMLElement) {
  await refreshEpisodes();
  const air = airingEp();
  const act = primaryAction();
  const canStart = !air;
  const startLabel = nextEpisode === 1 ? "Start Episode 1" : `New episode ${nextEpisode}`;
  const people: any[] = await api("/api/cast").then((d) => d.people).catch(() => []);
  el.innerHTML = `
  <section class="billboard">
    <div class="bb-art" style="background-image:url('${titleUrl()}')"></div>
    <div class="bb-shade"></div>
    <div class="bb-body">
      <div class="bb-tag">An AI-written series · New episodes on demand</div>
      <h1 class="bb-logo">Neverending Lane<span>燈灣鎮</span></h1>
      <div class="bb-meta">${episodes.length ? `<span class="hl">${episodes.length} episode${episodes.length === 1 ? "" : "s"}</span>` : `<span class="hl">New series</span>`}<span>Drama</span><span>Season ${status?.episode?.season ?? 1}</span><span>${lang === "zh-TW" ? "中文" : "English"}</span></div>
      <p class="bb-desc">A small seaside town, twelve neighbours, and a secret behind every door. The story never ends: every episode is written, voiced and staged live on this PC.</p>
      <div class="bb-actions">
        ${act ? `<a class="btn primary" href="${act.href}">${icon("play", 22)}<span>${esc(act.label)}</span></a>` : ""}
        ${canStart ? `<button class="btn ${act ? "secondary" : "primary"}" id="start-new">${icon(act ? "plus" : "play", 22)}<span>${startLabel}</span></button>` : ""}
      </div>
      ${canStart ? `<div class="bb-lang"><span>New episodes in</span><div class="seg"><button data-lang="zh-TW">中文</button><button data-lang="en">English</button></div></div>` : ""}
      <div class="bb-note" id="bb-note">${esc(status?.state === "idle" ? status?.note ?? "" : "")}</div>
    </div>
  </section>
  <section class="row">
    <div class="row-head"><h2>Episodes</h2><a href="#/episodes">See all</a></div>
    ${episodes.length ? `<div class="rail">${episodes.map(epCard).join("")}</div>`
      : `<p class="empty">No episodes yet. Press <b>${startLabel}</b>: the pilot is written while you watch (the first scene takes about a minute).</p>`}
  </section>
  <section class="row">
    <div class="row-head"><h2>The people of Lantern Bay</h2><a href="#/cast">Cast &amp; family</a></div>
    <div class="rail people">${people.filter((p) => p.status === "alive").map((p) => `
      <a class="face" href="#/cast"><div class="face-art"><img src="${portraitUrl(p.id)}" alt="" loading="lazy" /></div>
      <b>${esc(lang === "zh-TW" ? p.name_zh : p.name_en)}</b><span>${esc(p.job ?? p.archetype ?? "")}</span></a>`).join("")}</div>
  </section>`;
  el.querySelectorAll<HTMLButtonElement>(".seg button").forEach((b) => {
    b.classList.toggle("on", b.dataset.lang === lang);
    b.onclick = () => { lang = b.dataset.lang as Lang; prefs.lang = lang; save("nl-prefs", prefs); void homePage(el); };
  });
  const start = el.querySelector<HTMLButtonElement>("#start-new");
  if (start) start.onclick = async () => {
    sound.unlock();
    start.disabled = true;
    try {
      status = await api("/api/show/start", { language: lang, subtitles: lang === "zh-TW" ? "en" : "zh-TW" });
      location.hash = "#/watch/live";
    } catch (e) { $("#bb-note").textContent = String(e); start.disabled = false; }
  };
}

async function episodesPage(el: HTMLElement) {
  await refreshEpisodes();
  el.innerHTML = `<div class="page"><header class="page-head"><h2>Episodes</h2><p class="muted">Season ${status?.episode?.season ?? 1} · every episode exactly as it aired</p></header>
    ${episodes.length ? `<div class="grid">${episodes.map(epCard).join("")}</div>` : `<p class="empty">No episodes yet. Start Episode 1 from <a href="#/">Home</a>.</p>`}</div>`;
}

// ===================================================================== watch
let chromeTimer: number | undefined;
function wake() {
  screen.classList.add("awake");
  clearTimeout(chromeTimer);
  chromeTimer = window.setTimeout(() => { if (player.playing) screen.classList.remove("awake"); }, 3000);
}
screen.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") wake(); });

function flash(name: string) {
  const f = $("#flash");
  f.innerHTML = icon(name, 34);
  f.classList.remove("go"); void f.offsetWidth; f.classList.add("go");
}

// taps: desktop click = play/pause; touch: single tap shows controls, double tap on a side skips 10 s
let lastTap = 0;
screen.querySelectorAll<HTMLElement>(".taps div").forEach((z) => z.addEventListener("click", (e) => {
  const dt = Number(z.dataset.tap);
  const touch = (e as PointerEvent).pointerType === "touch" || matchMedia("(hover: none)").matches;
  const now = Date.now();
  if (touch) {
    if (now - lastTap < 300 && dt) { player.skip(dt); flash(dt < 0 ? "back10" : "fwd10"); lastTap = 0; return; }
    lastTap = now;
    if (screen.classList.contains("awake")) screen.classList.remove("awake"); else wake();
    return;
  }
  player.toggle(); flash(player.playing ? "play" : "pause"); wake();
}));

$("#big-play").onclick = () => { player.toggle(); wake(); };
$("#c-play").onclick = () => { player.toggle(); wake(); };
$("#c-back10").onclick = () => { player.skip(-10); wake(); };
$("#c-fwd10").onclick = () => { player.skip(10); wake(); };
$("#c-prev").onclick = () => { player.chapter(-1); wake(); };
$("#c-next").onclick = () => { player.chapter(1); wake(); };
$("#c-golive").onclick = () => { goLive(); wake(); };
let inAppNav = 0;
window.addEventListener("hashchange", () => inAppNav++);
$("#w-back").onclick = () => { if (inAppNav > 0) history.back(); else location.hash = "#/"; };
const setSubs = (on: boolean) => { subsOn = on; prefs.subs = on; save("nl-prefs", prefs); player.setSubs(on); $("#c-subs").classList.toggle("on", on); };
$("#c-subs").onclick = () => setSubs(!subsOn);
setSubs(subsOn);
const vol = $<HTMLInputElement>("#c-vol");
vol.oninput = () => { prefs.vol = Number(vol.value); save("nl-prefs", prefs); sound.setVolume(Number(vol.value)); $("#c-mute").innerHTML = icon(Number(vol.value) ? "volume" : "mute", 22); };
$("#c-mute").onclick = () => { const v = Number(vol.value) > 0 ? 0 : (prefs.lastVol || 0.85); if (v === 0) prefs.lastVol = Number(vol.value); vol.value = String(v); vol.dispatchEvent(new Event("input")); };

// full screen: the real thing where the browser allows it (desktop, Android, iPad); on iPhone,
// which only allows it for <video>, the player fills the screen and asks to rotate
const fsEl = () => document.fullscreenElement ?? (document as any).webkitFullscreenElement;
const canFs = !!(watchEl.requestFullscreen || (watchEl as any).webkitRequestFullscreen);
function setFsIcon() { $("#c-full").innerHTML = icon(fsEl() || watchEl.classList.contains("pseudo-fs") ? "shrink" : "expand", 22); }
$("#c-full").onclick = async () => {
  if (fsEl()) { await (document.exitFullscreen?.() ?? (document as any).webkitExitFullscreen?.()); return; }
  if (watchEl.classList.contains("pseudo-fs")) { watchEl.classList.remove("pseudo-fs"); setFsIcon(); return; }
  try {
    if (!canFs) throw new Error("no fullscreen");
    await (watchEl.requestFullscreen?.({ navigationUI: "hide" }) ?? (watchEl as any).webkitRequestFullscreen());
    try { await (window.screen as any).orientation?.lock?.("landscape"); } catch { /* not supported */ }
  } catch {
    watchEl.classList.add("pseudo-fs");
  }
  setFsIcon();
};
document.addEventListener("fullscreenchange", setFsIcon);
document.addEventListener("webkitfullscreenchange", setFsIcon);

document.addEventListener("keydown", (e) => {
  if (watchEl.hidden || e.target instanceof HTMLInputElement) return;
  const k = e.key.toLowerCase();
  if (k === " " || k === "k") { e.preventDefault(); player.toggle(); flash(player.playing ? "play" : "pause"); }
  else if (k === "arrowleft" || k === "j") player.skip(-10);
  else if (k === "arrowright" || k === "l") player.skip(10);
  else if (k === "p" || (e.shiftKey && k === "arrowleft")) player.chapter(-1);
  else if (k === "n" || (e.shiftKey && k === "arrowright")) player.chapter(1);
  else if (k === "f") $("#c-full").click();
  else if (k === "c") setSubs(!subsOn);
  else if (k === "m") $("#c-mute").click();
  else if (k === "escape" && watchEl.classList.contains("pseudo-fs")) $("#c-full").click();
  else return;
  wake();
});

// seek bar: click or drag (mouse and touch)
const seek = $("#seek");
let dragging = false;
const seekAt = (x: number) => { const r = seek.getBoundingClientRect(); return Math.max(0, Math.min(1, (x - r.left) / r.width)) * Math.max(player.total, 0.001); };
seek.addEventListener("pointerdown", (e) => { dragging = true; seek.setPointerCapture(e.pointerId); player.seek(seekAt(e.clientX)); wake(); });
seek.addEventListener("pointermove", (e) => {
  const t = seekAt(e.clientX);
  const tip = $("#seek-tip");
  const it = player.items[player.itemAt(t)];
  tip.textContent = `${fmt(t)}${it?.scene.location ? " · " + (lang === "zh-TW" ? it.scene.location.name_zh : it.scene.location.name_en) : ""}`;
  tip.style.left = `${(t / Math.max(player.total, 0.001)) * 100}%`;
  if (dragging) { player.seek(t); wake(); }
});
seek.addEventListener("pointerup", () => (dragging = false));
seek.addEventListener("pointercancel", () => (dragging = false));

function livePos(): number {
  if (!live.now) return player.total;
  const it = player.items.find((i) => i.scene.scene_id === live.now!.scene.scene_id);
  if (!it) return player.total;
  return Math.min(it.start + it.dur, it.start + live.now.offset + (Date.now() - live.now.at) / 1000);
}
function goLive() { player.seek(livePos()); player.play(); }

let lastSave = 0;
let lastTicks = "";
player.onTick = () => {
  const total = Math.max(player.total, 0.001);
  const pct = (player.pos / total) * 100;
  $("#seek-fill").style.width = `${pct}%`;
  $("#seek-knob").style.left = `${pct}%`;
  $("#seek-avail").style.width = "100%";
  $("#c-time").textContent = `${fmt(player.pos)} / ${fmt(player.total)}`;
  const playIcon = player.playing ? "pause" : "play";
  if ($("#c-play").dataset.i !== playIcon) { $("#c-play").dataset.i = playIcon; $("#c-play").innerHTML = icon(playIcon, 26); $("#big-play").innerHTML = icon(playIcon, 38); }
  screen.classList.toggle("paused", !player.playing);
  if (!player.playing) screen.classList.add("awake");
  const ticks = player.items.map((i) => i.start).join(",") + "|" + player.total;
  if (ticks !== lastTicks) {
    lastTicks = ticks;
    $("#seek-ticks").innerHTML = player.items.slice(1).map((i) => `<i style="left:${(i.start / total) * 100}%"></i>`).join("");
  }
  if (watching?.kind === "live") {
    const atLive = livePos() - player.pos < 6;
    $("#c-golive").hidden = false;
    $("#c-golive").classList.toggle("on", atLive);
    $("#w-live").hidden = !atLive;
  } else { $("#c-golive").hidden = true; $("#w-live").hidden = true; }
  if (watching && Date.now() - lastSave > 3000 && player.items.length) {
    lastSave = Date.now();
    const p = progress[watching.ep] ?? { t: 0 };
    p.t = player.pos;
    progress[watching.ep] = p;
    save("nl-progress", progress);
  }
};

player.onScene = (s) => {
  if (!s || !watching) return;
  const place = s.location ? (lang === "zh-TW" ? s.location.name_zh : s.location.name_en) : "";
  $("#w-sub").textContent = s.kind === "scene" ? [s.storyline_title, place].filter(Boolean).join(" · ") : "";
  sound.stopAmbient();
};

player.onWaiting = (w) => {
  $("#waiting").hidden = !w;
  if (w) {
    $("#waiting-text").textContent = status?.state === "warming" ? "Setting the stage… the first scene is being written" : "The next scene is being written…";
    player.hideCaption();
    if (live.broll) stage.broll(live.broll); else stage.title();
    if (player.playing) sound.startAmbient();
  } else sound.stopAmbient();
};

player.onEnded = () => {
  if (!watching) return;
  const p = progress[watching.ep] ?? { t: 0 };
  p.done = true; p.t = 0;
  progress[watching.ep] = p;
  save("nl-progress", progress);
  const nxt = episodes.find((e) => e.number === watching!.ep + 1);
  const end = $("#endcard");
  end.innerHTML = `<div class="end-inner"><div class="kicker">End of episode ${watching.ep}</div>
    ${nxt ? `<a class="next-ep" href="#/watch/${nxt.airing ? "live" : nxt.number}"><div class="thumb" style="background-image:url('${stillOf(nxt)}')"><span class="play-hover show">${icon("play", 30)}</span></div>
      <div><span class="muted">Next · E${nxt.number}</span><b>${esc(epTitle(nxt, lang))}</b></div></a>`
      : `<p>That's the latest episode. ${airingEp() ? "" : "Start the next one from Home: it's written while you watch."}</p>`}
    <div class="end-actions"><button class="btn secondary" id="end-replay">${icon("back10", 20)}<span>Watch again</span></button><a class="btn secondary" href="#/">Home</a></div></div>`;
  end.hidden = false;
  $("#end-replay").onclick = () => { end.hidden = true; player.seek(0); player.play(); };
};

async function openWatch(which: string) {
  watchEl.hidden = false;
  document.body.classList.add("watching");
  $("#endcard").hidden = true;
  wake();
  if (!episodes.length) await refreshEpisodes();
  if (which === "live") {
    const ep = airingEp();
    if (!ep) {
      // the episode ended (or never started): show it from the archive instead
      const last = episodes[episodes.length - 1];
      if (last) { location.replace(`#/watch/${last.number}`); return; }
      location.replace("#/"); return;
    }
    watching = { kind: "live", ep };
    let scenes: Scene[] = [];
    try { scenes = (await api(`/api/episodes/${ep}`)).scenes; } catch { /* nothing aired yet */ }
    if (live.now && live.now.scene.episode === ep && !scenes.some((s) => s.scene_id === live.now!.scene.scene_id)) scenes.push(live.now.scene);
    player.load(scenes, 0);
    player.open = true;
    player.seek(livePos());
    infoPanel(episodes.find((e) => e.number === ep) ?? null, ep);
  } else {
    const ep = Number(which);
    watching = { kind: "vod", ep };
    const data = await api(`/api/episodes/${ep}`).catch(() => null);
    if (!data) { location.replace("#/episodes"); return; }
    const p = progress[ep];
    player.load(data.scenes, p && !p.done ? p.t : 0);
    infoPanel(episodes.find((e) => e.number === ep) ?? null, ep);
  }
  const e = episodes.find((x) => x.number === watching!.ep);
  $("#w-title").textContent = `E${watching.ep}${e ? " · " + epTitle(e, lang) : ""}`;
  player.play();
}

function infoPanel(e: Episode | null, n: number) {
  const others = episodes.filter((x) => x.number !== n);
  $("#watch-info").innerHTML = `<h3>E${n}${e ? " · " + esc(epTitle(e, lang)) : ""}</h3>
    ${e && epSummary(e) ? `<p class="muted">${esc(epSummary(e))}</p>` : ""}
    ${others.length ? `<h4>More episodes</h4><div class="list">${others.map(epCard).join("")}</div>` : ""}`;
}

function closeWatch() {
  if (!watching) return;
  watching = null;
  player.destroy();
  sound.stopAmbient();
  watchEl.hidden = true;
  watchEl.classList.remove("pseudo-fs");
  document.body.classList.remove("watching");
  if (fsEl()) void (document.exitFullscreen?.() ?? (document as any).webkitExitFullscreen?.());
}

// ===================================================================== live feed
function renderStatus(s: Status) {
  status = s;
  if (watching?.kind === "live" && $("#waiting").hidden === false) {
    $("#waiting-text").textContent = s.state === "warming" ? "Setting the stage… the first scene is being written" : "The next scene is being written…";
  }
  document.body.classList.toggle("offline", !connected);
}

connect((msg) => {
  if (msg.next_episode) nextEpisode = msg.next_episode;
  if (msg.status) renderStatus(msg.status);
  switch (msg.type) {
    case "hello":
      live.now = msg.scene ? { scene: msg.scene, offset: msg.offset ?? 0, at: Date.now() } : null;
      live.broll = msg.broll ?? null;
      break;
    case "scene":
      live.now = { scene: msg.scene, offset: msg.offset ?? 0, at: Date.now() };
      live.broll = null;
      if (watching?.kind === "live" && msg.scene.episode === watching.ep) {
        const wasWaiting = !$("#waiting").hidden || !player.items.length;
        const it = player.append(msg.scene);
        if (it && wasWaiting) player.seek(it.start + (msg.offset ?? 0));
      }
      break;
    case "broll":
      live.broll = msg as Broll;
      if (watching?.kind === "live" && !$("#waiting").hidden) stage.broll(live.broll);
      break;
    case "episode_end":
    case "stopped":
      live.now = null;
      if (msg.type === "episode_end") nextEpisode = (msg.episode?.number ?? nextEpisode) + 1;
      if (watching?.kind === "live") { player.open = false; if (!$("#waiting").hidden) player.onEnded(); }
      void refreshEpisodes().then(() => { if (!watching) void route(); });
      break;
  }
}, (up) => { connected = up; document.body.classList.toggle("offline", !up); });

// ===================================================================== router
async function route() {
  const r = location.hash.replace(/^#\/?/, "");
  const view = $("#view");
  if (r.startsWith("watch/")) { await openWatch(r.slice(6)); return; }
  closeWatch();
  const page = r.split("/")[0];
  document.querySelectorAll<HTMLAnchorElement>(".nav nav a").forEach((a) => a.classList.toggle("on", a.hash.replace(/^#\/?/, "") === page));
  document.body.dataset.page = page || "home";
  window.scrollTo(0, 0);
  try {
    if (page === "") await homePage(view);
    else if (page === "episodes") await episodesPage(view);
    else if (page === "cast") { view.innerHTML = `<div class="page" id="pg"></div>`; await castPage($("#pg"), lang); }
    else if (page === "chronicle") { view.innerHTML = `<div class="page" id="pg"></div>`; await chroniclePage($("#pg")); }
    else if (page === "director") { view.innerHTML = `<div class="page" id="pg"></div>`; await notesPage($("#pg")); }
  } catch (e) { view.innerHTML = `<div class="page"><p class="err">${esc(String(e))}</p></div>`; }
}
window.addEventListener("hashchange", route);
window.addEventListener("scroll", () => $("#nav").classList.toggle("solid", window.scrollY > 40), { passive: true });

await Promise.all([stage.init($("#stage")), loadArt()]);
api("/api/town").then((t) => (player.locations = t.locations)).catch(() => {});
status = await api<Status>("/api/status").catch(() => null);
void route();
