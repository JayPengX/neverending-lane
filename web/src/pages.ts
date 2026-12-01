// Archive, cast (relationship web + family tree), Town Chronicle and Director's notes.
import { api } from "./api";
import { portrait } from "./art";
import type { Stage } from "./stage";
import type { Lang, Scene } from "./types";

const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));

const portraitCache = new Map<string, string>();
async function face(stage: Stage, p: any, emotion = "neutral"): Promise<string> {
  if (stage.generated[p.id]?.length) return `/portraits/${p.id}/${stage.generated[p.id].includes(emotion) ? emotion : "neutral"}.png`;
  const key = `${p.id}:${emotion}:${JSON.stringify(p.appearance)}`;
  if (!portraitCache.has(key)) {
    const c = portrait(p.appearance, emotion, { kid: p.age < 14, elder: p.age > 62 });
    c.scale.set(0.4);
    portraitCache.set(key, await stage.app.renderer.extract.base64(c));
  }
  return portraitCache.get(key)!;
}

export async function archivePage(el: HTMLElement, onReplay: (scenes: Scene[], title: string) => void) {
  el.innerHTML = `<h2>Episode archive</h2><p class="muted">Rewatch any episode exactly as it aired (audio is cached, no GPU needed).</p><div class="list" id="eps">Loading…</div>`;
  const eps: any[] = await api("/api/episodes");
  const list = el.querySelector("#eps")!;
  if (!eps.length) { list.innerHTML = `<p class="muted">No episodes yet. Press Start on the player.</p>`; return; }
  list.innerHTML = eps.map((e) => `
    <div class="card row">
      <div class="grow"><b>S${e.season} · E${e.number}: ${esc(e.title?.["zh-TW"] ?? "")} ${esc(e.title?.en ?? "")}</b>
      <div class="muted">${esc(e.sim_start?.slice(0, 10))} · ${e.scenes} scenes · ${e.minutes} min</div>
      <p>${esc(e.summary ?? "")}</p>${e.cliffhanger ? `<p class="muted"><i>Ended on: ${esc(e.cliffhanger)}</i></p>` : ""}</div>
      <button data-ep="${e.number}" ${e.scenes ? "" : "disabled"}>▶ Rewatch</button>
    </div>`).join("");
  list.querySelectorAll("button[data-ep]").forEach((b) => b.addEventListener("click", async () => {
    const n = Number((b as HTMLElement).dataset.ep);
    const data = await api(`/api/episodes/${n}`);
    onReplay(data.scenes, `Episode ${n}`);
  }));
}

export async function castPage(el: HTMLElement, stage: Stage, lang: Lang) {
  el.innerHTML = `<h2>Cast</h2><div class="tabs"><button data-t="people" class="on">People</button><button data-t="web">Relationship web</button><button data-t="tree">Family tree</button></div><div id="cast-body">Loading…</div>`;
  const data = await api("/api/cast");
  const body = el.querySelector("#cast-body") as HTMLElement;
  const people: any[] = data.people;
  const byId = Object.fromEntries(people.map((p) => [p.id, p]));
  const nm = (p: any) => (lang === "zh-TW" ? `${p.name_zh} <span class="muted">${esc(p.name_en)}</span>` : `${esc(p.name_en)} <span class="muted">${p.name_zh}</span>`);
  const views: Record<string, () => Promise<void>> = {
    people: async () => {
      const cards = await Promise.all(people.map(async (p) => `
        <div class="card person ${p.status !== "alive" ? "gone" : ""}">
          <img src="${await face(stage, p)}" alt="" />
          <div><b>${nm(p)}</b><div class="muted">${p.age} · ${esc(p.archetype)} · ${esc(p.job ?? "")}${p.status !== "alive" ? ` · ${esc(p.status)}` : ""}</div>
          <div class="muted">Now: ${esc(p.activity)}</div>${p.life_summary ? `<p>${esc(p.life_summary)}</p>` : ""}</div>
        </div>`));
      body.innerHTML = `<div class="grid">${cards.join("")}</div>`;
    },
    web: async () => {
      const alive = people.filter((p) => p.status === "alive");
      const R = 260, cx = 340, cy = 320;
      const pos: Record<string, [number, number]> = {};
      alive.forEach((p, i) => { const a = (i / alive.length) * Math.PI * 2 - Math.PI / 2; pos[p.id] = [cx + R * Math.cos(a), cy + R * Math.sin(a)]; });
      const lines = data.edges.filter((e: any) => pos[e.from] && pos[e.to] && e.from < e.to || (pos[e.from] && pos[e.to] && !data.edges.some((x: any) => x.from === e.to && x.to === e.from))).map((e: any) => {
        const [x1, y1] = pos[e.from], [x2, y2] = pos[e.to];
        const color = e.rivalry > 40 ? "#e05555" : e.attraction > 40 ? "#ff79c6" : e.affection > 30 ? "#50c878" : "#8888aa";
        return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${e.family ? 2 : 1.5}" ${e.family ? 'stroke-dasharray="6 4"' : ""} opacity="0.75"><title>${esc(byId[e.from]?.name_en)} → ${esc(byId[e.to]?.name_en)}: affection ${e.affection}, trust ${e.trust}, rivalry ${e.rivalry}${e.family ? ", " + esc(e.family) : ""}</title></line>`;
      }).join("");
      const nodes = alive.map((p) => { const [x, y] = pos[p.id]; return `<g><circle cx="${x}" cy="${y}" r="20" fill="${esc(p.appearance.accent)}" stroke="#fff" stroke-width="2"/><text x="${x}" y="${y + 38}" text-anchor="middle" font-size="14" fill="currentColor">${esc(lang === "zh-TW" ? p.name_zh : p.name_en.split(" ")[0])}</text></g>`; }).join("");
      body.innerHTML = `<p class="muted">Green: affection · red: rivalry · pink: attraction · dashed: family. Hover a line for details.</p><svg viewBox="0 0 680 660" class="web">${lines}${nodes}</svg>`;
    },
    tree: async () => {
      const depth: Record<string, number> = {};
      const d = (id: string, seen = new Set<string>()): number => {
        if (depth[id] !== undefined) return depth[id];
        if (seen.has(id)) return 0;
        seen.add(id);
        const ps = (byId[id]?.parents ?? []).filter((x: string) => byId[x]);
        return (depth[id] = ps.length ? 1 + Math.max(...ps.map((x: string) => d(x, seen))) : 0);
      };
      people.forEach((p) => d(p.id));
      // spouses share a generation
      people.forEach((p) => { if (p.spouse && byId[p.spouse]) depth[p.id] = depth[p.spouse] = Math.max(depth[p.id], depth[p.spouse]); });
      // grandparents of a parentless spouse line: place by age when unknown
      const gens: Record<number, any[]> = {};
      people.forEach((p) => { const g = (p.parents.length ? depth[p.id] : Math.max(depth[p.id], p.age > 55 ? 0 : p.age > 20 ? 1 : 2)); (gens[g] ??= []).push(p); });
      const rows = await Promise.all(Object.keys(gens).sort().map(async (g) => `
        <div class="gen"><div class="muted">Generation ${Number(g) + 1}</div><div class="row wrap">${(await Promise.all(gens[Number(g)].map(async (p) => `
          <div class="node ${p.status !== "alive" ? "gone" : ""}"><img src="${await face(stage, p)}" alt=""/><b>${nm(p)}</b>
          <div class="muted small">${p.spouse && byId[p.spouse] ? "💍 " + esc(byId[p.spouse].name_en) : ""}${p.parents.length ? `<br/>child of ${p.parents.map((x: string) => esc(byId[x]?.name_en ?? x)).join(" & ")}` : ""}</div></div>`))).join("")}</div></div>`));
      body.innerHTML = `<p class="muted">Official records. Some parentage on file may not be the whole truth…</p>${rows.join("")}`;
    },
  };
  el.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
    el.querySelectorAll(".tabs button").forEach((x) => x.classList.toggle("on", x === b));
    void views[(b as HTMLElement).dataset.t!]();
  }));
  await views.people();
}

export async function chroniclePage(el: HTMLElement) {
  el.innerHTML = `<h2>Town Chronicle</h2><div id="chron">Loading…</div>`;
  const data = await api("/api/chronicle");
  const years = Object.entries(data.years as Record<string, any[]>).reverse();
  el.querySelector("#chron")!.innerHTML = `<p class="muted">${data.events} events recorded since the town was founded.</p>` + years.map(([y, items]) => `
    <section class="year"><h3>${y}</h3><ul class="timeline">${items.slice().reverse().map((e) => `
      <li class="imp${Math.min(9, e.importance)}"><span class="muted">${esc(e.date)} · ${esc(e.kind)}</span><br/>${esc(e.text)}</li>`).join("")}</ul></section>`).join("");
}

export async function notesPage(el: HTMLElement) {
  el.innerHTML = `<h2>Director's notes</h2><p class="muted">Spoilers! Tap a storyline to reveal it.</p><div id="notes">Loading…</div>
    <div class="card"><b>Director's nudge</b><p class="muted">Suggest what should happen next. The Director works it in if it fits the facts.</p>
    <form id="nudge" class="row"><input class="grow" name="text" maxlength="300" placeholder="e.g. make Tom and Mei's secret come out next" /><button>Send</button></form><div id="nudge-msg" class="muted"></div></div>`;
  const data = await api("/api/storylines");
  el.querySelector("#notes")!.innerHTML = data.storylines.map((s: any) => `
    <div class="card spoiler ${s.status}" tabindex="0"><b>[${s.slot}] ${esc(s.title)}</b> <span class="muted">${esc(s.trope.replace(/_/g, " "))} · ${s.status} · beat: ${esc(s.beat)} · ${s.scenes} scenes</span>
    <div class="hidden-text"><p>${esc(s.stakes)}</p>${s.notes.map((n: string) => `<p class="muted">${esc(n)}</p>`).join("")}</div></div>`).join("")
    + `<h3>Open threads</h3><ul>${data.open_threads.map((t: any) => `<li class="spoiler" tabindex="0"><span class="hidden-text">${esc(t.text)}</span> <span class="muted">(since ${esc(t.opened_at.slice(0, 10))})</span></li>`).join("")}</ul>`;
  el.querySelectorAll(".spoiler").forEach((c) => c.addEventListener("click", () => c.classList.add("revealed")));
  el.querySelector("#nudge")!.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target as HTMLFormElement;
    const text = (f.elements.namedItem("text") as HTMLInputElement).value.trim();
    if (!text) return;
    try { await api("/api/nudge", { text }); (el.querySelector("#nudge-msg") as HTMLElement).textContent = "Sent to the Director."; f.reset(); }
    catch (err) { (el.querySelector("#nudge-msg") as HTMLElement).textContent = String(err); }
  });
}
