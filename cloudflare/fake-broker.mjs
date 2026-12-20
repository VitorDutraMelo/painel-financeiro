// Corretora falsa, só para testes locais: autoriza na hora e responde com dados sintéticos.
// Em produção o servidor recusa BROKER_TEST_URL, então ela não tem como ser usada lá.
import { createHash, randomUUID } from "node:crypto";
import { createServer } from "node:http";
import { WebSocketServer } from "ws";

export const VARS = {
  IQOPTION_CLIENT_ID: "app-iqoption", IQOPTION_CLIENT_SECRET: "segredo", BULLEX_CLIENT_ID: "app-bullex", BULLEX_CLIENT_SECRET: "segredo",
  TOKEN_KEY: Buffer.alloc(32, 7).toString("base64"),
};

export function fakeBroker(port) {
  const site = (currency) => ({ currency, amount: 1000, history: [], codes: new Map(), access: null, refresh: null, logins: 0, received: [] });
  const sites = { iqoption: site("USD"), bullex: site("BRL") };
  const server = createServer(async (req, res) => {
    const url = new URL(req.url, `http://127.0.0.1:${port}`);
    const s = sites[url.pathname.split("/")[1]];
    if (url.pathname.endsWith("/auth/oauth.v5/authorize")) {
      const q = url.searchParams, code = randomUUID();
      s.codes.set(code, q.get("code_challenge"));
      return res.writeHead(302, { Location: `${q.get("redirect_uri")}?code=${code}&state=${q.get("state")}` }).end();
    }
    if (!s || !url.pathname.endsWith("/auth/oauth.v5/token")) return res.writeHead(404).end();
    let text = "";
    for await (const part of req) text += part;
    const b = JSON.parse(text);
    const ok = b.grant_type === "refresh_token" ? b.refresh_token === s.refresh && b.client_secret === "segredo"
      : s.codes.get(b.code) === createHash("sha256").update(b.code_verifier).digest("base64url");
    s.codes.delete(b.code);
    if (ok) [s.access, s.refresh] = [randomUUID(), randomUUID()];
    res.writeHead(ok ? 200 : 400, { "Content-Type": "application/json" })
      .end(JSON.stringify(ok ? { access_token: s.access, refresh_token: s.refresh, expires_in: 3600 } : { code: "invalid_oauth_code" }));
  });
  new WebSocketServer({ server }).on("connection", (ws, req) => {
    const s = sites[req.url.split("/")[1]];
    const say = (m) => ws.send(JSON.stringify(m));
    say({ name: "timeSync", msg: Date.now() });
    ws.on("message", (raw) => {
      const m = JSON.parse(raw);
      s.received.push(m.msg.name ?? m.name);
      if (m.name === "authenticate") { s.logins += 1; return say({ name: "authenticated", msg: m.msg.ssid === s.access }); }
      const { name, body } = m.msg, request_id = m.request_id;
      say({ name: "result", request_id, msg: { success: true } });
      const rows = name === "portfolio.get-history-positions" && body.instrument_types[0] === "turbo-option" ? s.history.slice(body.offset, body.offset + body.limit) : [];
      const msg = name === "balances.get-available-balances" ? [{ id: 888, type: 4, amount: 10000, currency: s.currency }, { id: 777, type: 1, amount: s.amount, currency: s.currency }]
        : name === "binary-options.get-initialization-data" ? { turbo: { actives: { 76: { name: "front.EURUSD-OTC" }, 1: { name: "front.GBPUSD" } } } }
          : { positions: rows };
      say({ name: "x", request_id, status: 2000, msg });
    });
  });
  server.listen(port, "127.0.0.1");
  return { sites, url: `http://127.0.0.1:${port}`, close: () => { server.closeAllConnections(); server.close(); } };
}

/** Operação encerrada há `minutes` minutos, no formato da plataforma. */
export const position = (id, net, minutes, invest = 10, active = 76) => {
  const closed = Date.now() - minutes * 60_000;
  return {
    id: `s${id}`, user_balance_id: 777, instrument_type: "turbo-option", active_id: active, invest, close_profit: invest + net, pnl_net: net, close_reason: net > 0 ? "win" : "loose",
    open_time: closed - 60_000, close_time: closed, status: "closed", raw_event: { binary_options_option_changed1: { direction: "call" } },
  };
};
