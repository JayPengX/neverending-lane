export async function api<T = any>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`);
  return r.json();
}

export type Handler = (msg: any) => void;

/** WebSocket with automatic reconnect (the show may restart with the hub). */
export function connect(onMessage: Handler, onState: (up: boolean) => void): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let timer: number | undefined;
  let ping: number | undefined;
  const open = () => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => {
      onState(true);
      ping = window.setInterval(() => ws?.readyState === 1 && ws.send(JSON.stringify({ type: "ping" })), 20000);
    };
    ws.onmessage = (e) => onMessage(JSON.parse(e.data));
    ws.onclose = () => {
      onState(false);
      clearInterval(ping);
      if (!closed) timer = window.setTimeout(open, 3000);
    };
  };
  open();
  return () => { closed = true; clearTimeout(timer); ws?.close(); };
}
