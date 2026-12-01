// Episodes, Cast (people · relationships · family), Town Chronicle and Director's notes.
import { api } from "./api";
import { portraitUrl } from "./assets";
import { icon } from "./icons";
import type { Lang, Scene } from "./types";

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
const title = (en: string, zh: string, sub = "") =>
  `<header class="page-head"><div class="kicker">${esc(zh)}</div><h2>${esc(en)}</h2>${sub ? `<p class="muted">${sub}</p>` : ""}</header>`;

export async function archivePage(el: HTMLElement, onReplay: (scenes: Scene[], title: string) => void) {
  el.innerHTML = title("Episodes", "劇集", "Every episode, exactly as it aired.") + `<div class="ep-list" id="eps"><p class="muted">Loading…</p></div>`;
  const eps: any[] = await api("/api/episodes");
  const list = el.querySelector("#eps")!;
  const aired = eps.filter((e) => e.scenes > 0);
  if (!aired.length) { list.innerHTML = `<p class="empty">No episodes yet. Start the show and the first one will appear here.</p>`; return; }
  list.innerHTML = aired.map((e) => `
    <article class="ep">
      <div class="ep-no"><span>S${e.season}</span>${e.number}</div>
      <div class="ep-body">
        <h3>${esc(e.title?.en ?? `Episode ${e.number}`)} <span class="zh">${esc(e.title?.["zh-TW"] ?? "")}</span></h3>
        <p>${esc(e.summary ?? "")}</p>
        <div class="meta">${esc(e.sim_start?.slice(0, 10))} · ${e.scenes} scenes · ${e.minutes} min</div>
      </div>
      <button class="btn ghost" data-ep="${e.number}">${icon("play", 16)}<span>Rewatch</span></button>
    </article>`).join("");
  list.querySelectorAll<HTMLButtonElement>("button[data-ep]").forEach((b) => b.addEventListener("click", async () => {
    const n = Number(b.dataset.ep);
    const data = await api(`/api/episodes/${n}`);
    onReplay(data.scenes, `Episode ${n}`);
  }));
}

export async function castPage(el: HTMLElement, lang: Lang) {
  el.innerHTML = title("The people of Lantern Bay", "燈灣鎮的人們") + `
    <div class="tabs"><button data-t="people" class="on">People</button><button data-t="web">Relationships</button><button data-t="tree">Family</button></div>
    <div id="cast-body"><p class="muted">Loading…</p></div><div id="drawer" class="drawer" hidden></div>`;
  const data = await api("/api/cast");
  const body = el.querySelector("#cast-body") as HTMLElement;
  const people: any[] = data.people;
  const byId = Object.fromEntries(people.map((p) => [p.id, p]));
  const primary = (p: any) => (lang === "zh-TW" ? p.name_zh : p.name_en);
  const secondary = (p: any) => (lang === "zh-TW" ? p.name_en : p.name_zh);
  const drawer = el.querySelector("#drawer") as HTMLElement;

  const openPerson = (id: string) => {
    const p = byId[id];
    const rels = data.edges.filter((e: any) => e.from === id && byId[e.to])
      .sort((a: any, b: any) => Math.max(Math.abs(b.affection), b.rivalry, b.attraction) - Math.max(Math.abs(a.affection), a.rivalry, a.attraction))
      .slice(0, 6);
    const feel = (e: any) => e.family ? e.family : e.rivalry > 40 ? "rival" : e.attraction > 40 ? "drawn to" : e.affection > 40 ? "close" : e.affection < -20 ? "cold" : "acquainted";
    drawer.innerHTML = `
      <div class="drawer-card">
        <button class="icon-btn close" aria-label="Close">${icon("back")}</button>
        <img class="drawer-portrait" src="${portraitUrl(p.id)}" alt="" />
        <div class="drawer-info">
          <div class="kicker">${esc(p.archetype)}</div>
          <h3>${esc(primary(p))}</h3><div class="muted">${esc(secondary(p))} · ${p.age} · ${esc(p.job ?? "")}${p.status !== "alive" ? ` · ${esc(p.status)}` : ""}</div>
          ${p.life_summary ? `<p>${esc(p.life_summary)}</p>` : ""}
          <div class="muted small">Now: ${esc(p.activity)}</div>
          ${rels.length ? `<h4>Relationships</h4><ul class="rels">${rels.map((e: any) => `<li><img src="${portraitUrl(e.to)}" alt=""/><span>${esc(primary(byId[e.to]))}</span><em>${esc(feel(e))}</em></li>`).join("")}</ul>` : ""}
        </div>
      </div>`;
    drawer.hidden = false;
    drawer.querySelector(".close")!.addEventListener("click", () => (drawer.hidden = true));
    drawer.addEventListener("click", (ev) => { if (ev.target === drawer) drawer.hidden = true; }, { once: true });
  };

  const views: Record<string, () => void> = {
    people: () => {
      body.innerHTML = `<div class="cast-grid">${people.map((p) => `
        <button class="person ${p.status !== "alive" ? "gone" : ""}" data-id="${p.id}">
          <div class="person-art"><img src="${portraitUrl(p.id)}" alt="" loading="lazy" /></div>
          <div class="person-text"><b>${esc(primary(p))}</b><span>${esc(secondary(p))}</span><em>${esc(p.job ?? p.archetype)}${p.status !== "alive" ? ` · ${esc(p.status)}` : ""}</em></div>
        </button>`).join("")}</div>`;
      body.querySelectorAll<HTMLButtonElement>(".person").forEach((b) => b.addEventListener("click", () => openPerson(b.dataset.id!)));
    },
    web: () => {
      const alive = people.filter((p) => p.status === "alive");
      const R = 250, cx = 330, cy = 300;
      const pos: Record<string, [number, number]> = {};
      alive.forEach((p, i) => { const a = (i / alive.length) * Math.PI * 2 - Math.PI / 2; pos[p.id] = [cx + R * Math.cos(a), cy + R * Math.sin(a)]; });
      const seen = new Set<string>();
      const lines = data.edges.filter((e: any) => pos[e.from] && pos[e.to]).filter((e: any) => {
        const k = [e.from, e.to].sort().join("|"); if (seen.has(k)) return false; seen.add(k); return true;
      }).map((e: any) => {
        const [x1, y1] = pos[e.from], [x2, y2] = pos[e.to];
        const color = e.rivalry > 40 ? "#e0715a" : e.attraction > 40 ? "#e79ac4" : e.affection > 30 ? "#8fc49a" : "#5b5866";
        return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${e.family ? 1.4 : 1.8}" ${e.family ? 'stroke-dasharray="5 5"' : ""} opacity="0.8"><title>${esc(byId[e.from]?.name_en)} ↔ ${esc(byId[e.to]?.name_en)}${e.family ? " · " + esc(e.family) : ""}</title></line>`;
      }).join("");
      const nodes = alive.map((p) => {
        const [x, y] = pos[p.id];
        return `<g class="node-g" data-id="${p.id}"><clipPath id="c-${p.id}"><circle cx="${x}" cy="${y}" r="26"/></clipPath>
          <circle cx="${x}" cy="${y}" r="28" fill="#15121a" stroke="#d8b27a" stroke-width="1.5"/>
          <image href="${portraitUrl(p.id)}" x="${x - 40}" y="${y - 22}" width="80" height="120" clip-path="url(#c-${p.id})" preserveAspectRatio="xMidYMin slice"/>
          <text x="${x}" y="${y + 46}" text-anchor="middle">${esc(primary(p))}</text></g>`;
      }).join("");
      body.innerHTML = `<div class="legend"><span><i style="background:#8fc49a"></i>close</span><span><i style="background:#e0715a"></i>rivals</span><span><i style="background:#e79ac4"></i>attraction</span><span><i class="dash"></i>family</span></div>
        <svg viewBox="0 0 660 640" class="web">${lines}${nodes}</svg>`;
      body.querySelectorAll<SVGGElement>(".node-g").forEach((g) => g.addEventListener("click", () => openPerson(g.dataset.id!)));
    },
    tree: () => {
      const depth: Record<string, number> = {};
      const d = (id: string, seen = new Set<string>()): number => {
        if (depth[id] !== undefined) return depth[id];
        if (seen.has(id)) return 0;
        seen.add(id);
        const ps = (byId[id]?.parents ?? []).filter((x: string) => byId[x]);
        return (depth[id] = ps.length ? 1 + Math.max(...ps.map((x: string) => d(x, seen))) : -1);
      };
      people.forEach((p) => d(p.id));
      const gen = (p: any) => (depth[p.id] >= 0 ? depth[p.id] : p.age > 55 ? 0 : p.age > 20 ? 1 : 2);
      const gens: Record<number, any[]> = {};
      people.forEach((p) => (gens[gen(p)] ??= []).push(p));
      body.innerHTML = `<p class="muted">As recorded at the town hall. Records are not always the whole truth…</p>` +
        Object.keys(gens).sort().map((g) => `<div class="gen"><div class="gen-label">Generation ${Number(g) + 1}</div><div class="gen-row">${gens[Number(g)].map((p) => `
          <button class="tree-node ${p.status !== "alive" ? "gone" : ""}" data-id="${p.id}"><img src="${portraitUrl(p.id)}" alt=""/><b>${esc(primary(p))}</b>
          <span>${p.spouse && byId[p.spouse] ? "married to " + esc(primary(byId[p.spouse])) : ""}${p.parents.length ? `${p.spouse ? "<br/>" : ""}child of ${p.parents.map((x: string) => esc(primary(byId[x] ?? { name_en: x, name_zh: x }))).join(" & ")}` : ""}</span></button>`).join("")}</div></div>`).join("");
      body.querySelectorAll<HTMLButtonElement>(".tree-node").forEach((b) => b.addEventListener("click", () => openPerson(b.dataset.id!)));
    },
  };
  el.querySelectorAll<HTMLButtonElement>(".tabs button").forEach((b) => b.addEventListener("click", () => {
    el.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    views[b.dataset.t!]();
  }));
  views.people();
}

export async function chroniclePage(el: HTMLElement) {
  el.innerHTML = title("Town Chronicle", "鎮誌", "Births, deaths, weddings, scandals: everything Lantern Bay remembers.") + `<div id="chron"><p class="muted">Loading…</p></div>`;
  const data = await api("/api/chronicle");
  const years = Object.entries(data.years as Record<string, any[]>).reverse();
  el.querySelector("#chron")!.innerHTML = years.map(([y, items]) => `
    <section class="year"><div class="year-no">${y}</div><ol class="timeline">${items.slice().reverse().map((e) => `
      <li class="${e.importance >= 8 ? "major" : ""}"><time>${esc(e.date)}</time><span class="kind">${esc(e.kind)}</span><p>${esc(e.text)}</p></li>`).join("")}</ol></section>`).join("")
    + `<p class="muted small">${data.events.toLocaleString()} events recorded since the town was founded.</p>`;
}

export async function notesPage(el: HTMLElement) {
  el.innerHTML = title("Director's notes", "導演筆記", "Spoilers ahead. Tap a card to reveal it.") + `<div id="notes"><p class="muted">Loading…</p></div>
    <section class="nudge"><h3>Director's nudge</h3><p class="muted">Suggest what should happen next. The Director works it in when it fits the story.</p>
    <form id="nudge"><input name="text" maxlength="300" placeholder="e.g. Tom finally finds the letter" /><button class="btn primary">Send</button></form><div id="nudge-msg" class="muted small"></div></section>`;
  const data = await api("/api/storylines");
  const slotName: Record<string, string> = { A: "A-plot", B: "B-plot", C: "C-plot" };
  el.querySelector("#notes")!.innerHTML = `<div class="story-grid">${data.storylines.map((s: any) => `
    <article class="story spoiler ${s.status}" tabindex="0"><div class="story-top"><span class="slot slot-${s.slot}">${slotName[s.slot] ?? s.slot}</span><span class="muted small">${esc(s.status)} · ${esc(s.beat)}</span></div>
    <h3>${esc(s.title)}</h3><div class="hidden-text"><p>${esc(s.stakes)}</p>${s.notes.slice(-2).map((n: string) => `<p class="muted small">${esc(n)}</p>`).join("")}</div></article>`).join("")}</div>
    ${data.open_threads.length ? `<h3 class="threads-h">Open questions</h3><ul class="threads">${data.open_threads.slice(0, 12).map((t: any) => `<li class="spoiler" tabindex="0"><span class="hidden-text">${esc(t.text)}</span></li>`).join("")}</ul>` : ""}`;
  el.querySelectorAll(".spoiler").forEach((c) => c.addEventListener("click", () => c.classList.add("revealed")));
  el.querySelector("#nudge")!.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target as HTMLFormElement;
    const text = (f.elements.namedItem("text") as HTMLInputElement).value.trim();
    if (!text) return;
    try { await api("/api/nudge", { text }); (el.querySelector("#nudge-msg") as HTMLElement).textContent = "Sent. The Director will consider it."; f.reset(); }
    catch (err) { (el.querySelector("#nudge-msg") as HTMLElement).textContent = String(err); }
  });
}
