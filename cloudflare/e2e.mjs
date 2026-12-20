// Teste de ponta a ponta no runtime real dos Workers (workerd), com dados sintéticos e Brevo falso.
// Com BASE_URL, roda contra um ambiente de TESTE publicado, sem a parte de e-mail. Nunca use a produção.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { rmSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { start } from "./dev.mjs";

const state = join(fileURLToPath(new URL(".", import.meta.url)), ".wrangler", "e2e");
rmSync(state, { recursive: true, force: true });
const mails = [];
let mailStatus = 201;
const brevo = createServer((req, res) => {
  let body = "";
  req.on("data", (d) => (body += d)).on("end", () => {
    assert.equal(req.headers["api-key"], "chave-de-teste");
    if (mailStatus === 201) mails.push(JSON.parse(body));
    res.writeHead(mailStatus, { "Content-Type": "application/json" }).end(JSON.stringify({ messageId: "<1>" }));
  });
}).listen(8791, "127.0.0.1");
const options = { port: 8790, state, quiet: true, vars: { BREVO_URL: "http://127.0.0.1:8791/", BREVO_API_KEY: "chave-de-teste", EMAIL_FROM: "painel@exemplo.com",
  INVITES: `${createHash("sha256").update("convite-e2e").digest("hex")}:${Math.floor(Date.now() / 1000) + 3600}` } };
const remote = process.env.BASE_URL;
let app = remote ? { url: remote, stop: async () => {}, log: () => "" } : await start(options);
const PASSWORD = "senha-Forte-42";
const CONSENT = { terms_version: readFileSync(new URL("../frontend/src/legal/termos.md", import.meta.url), "utf8").split("\n")[0].slice(8).trim(), adult: true };
const results = [];
const check = async (name, fn, localOnly = false) => {
  if (remote && localOnly) return console.log(`pulado  ${name}`);
  try { await fn(); results.push(true); console.log(`ok      ${name}`); } catch (e) { results.push(false); console.log(`FALHOU  ${name}\n        ${e.stack?.slice(0, 600)}`); }
};

class Person {
  cookie = ""; csrf = "";
  constructor(email) { this.email = email; }
  async call(method, path, json, headers = {}) {
    const r = await fetch(app.url + path, {
      method, body: json === undefined ? undefined : JSON.stringify(json),
      headers: { ...(json !== undefined && { "Content-Type": "application/json" }), ...(this.cookie && { Cookie: this.cookie }), ...(this.csrf && { "X-CSRF-Token": this.csrf }), ...headers },
    });
    const set = r.headers.get("set-cookie");
    if (set) this.cookie = set.split(";")[0];
    return r;
  }
  get = (p) => this.call("GET", p);
  json = async (p) => { const r = await this.get(p); assert.equal(r.status, 200, `${p}: ${r.status}`); return r.json(); };
  post = (p, b = {}, h) => this.call("POST", p, b, h);
  async login(password = PASSWORD) {
    const r = await this.post("/api/auth/login", { email: this.email, password });
    if (r.status === 200) this.csrf = (await r.json()).csrf_token;
    return r.status;
  }
  register = () => this.post("/api/auth/register", { name: "Pessoa Teste", email: this.email, password: PASSWORD, ...CONSENT });
  accept = (kind) => this.post("/api/auth/accept", { kind, version: CONSENT.terms_version, adult: true });
  async agent() {
    const { code } = await (await this.post("/api/connection/pairing-code")).json();
    const { token } = await (await new Person("").post("/api/agent/pair", { code, device_name: "PC" })).json();
    const auth = { Authorization: `Bearer ${token}` };
    const http = new Person("");
    return {
      beat: (event = "ok") => http.post("/api/agent/heartbeat", { event }, auth),
      sync: (trades, over = {}) => http.post("/api/agent/sync", {
        account: { balance_type: 1, balance_id: "777", currency: "USD", available: "1000", ...over.account },
        started_at: new Date().toISOString(), trades, final: over.final ?? true, ...(over.final === false ? {} : { open_ids: [] }),
      }, auth),
    };
  }
}
const token = (kind) => mails.at(-1).htmlContent.match(new RegExp(`${kind}#token=([\\w-]+)`))[1];
const waitMail = async (n) => { for (let i = 0; i < 50 && mails.length < n; i++) await new Promise((r) => setTimeout(r, 100)); assert.equal(mails.length, n); };
const base = Date.now() - 3600_000;
const trade = (id, net = "8.25") => ({
  balance_id: "777", external_id: String(id), instrument_type: "turbo-option", asset: id % 2 ? "EURUSD-OTC" : "GBPUSD", direction: "up",
  invested: "10", returned: String(10 + Number(net)), net_pnl: net, opened_at: new Date(base + id * 1000).toISOString(),
  closed_at: new Date(base + id * 1000 + 60_000).toISOString(), status: "closed", is_otc: id % 2 === 1,
});
const ana = new Person("pessoa.a@exemplo.com"), bia = new Person("pessoa.b@exemplo.com");
let a, b;

await check("telas, rota direta e cabeçalhos de segurança", async () => {
  for (const path of ["/", "/entrar", "/estatisticas"]) {
    const r = await fetch(app.url + path);
    assert.equal(r.status, 200); assert.match(await r.text(), /<div id="root">/);
    assert.match(r.headers.get("content-security-policy"), /frame-ancestors 'none'/);
  }
  const r = await fetch(`${app.url}/api/nada`);
  assert.equal(r.status, 404); assert.equal(r.headers.get("x-frame-options"), "DENY");
});
await check("cadastro com confirmação real por e-mail", async () => {
  assert.equal((await ana.register()).status, 202); await waitMail(1);
  assert.equal(await ana.login(), 403);
  assert.equal((await ana.post("/api/auth/resend-verification", { email: ana.email })).status, 202); await waitMail(2);
  const link = token("confirmar-email");
  assert.equal((await ana.post("/api/auth/verify-email", { token: link })).status, 200);
  assert.equal((await ana.post("/api/auth/verify-email", { token: link })).status, 400);
  assert.equal(await ana.login("senha-Errada-9"), 401);
  assert.equal(await ana.login(), 200);
  await bia.register(); await waitMail(3);
  await bia.post("/api/auth/verify-email", { token: token("confirmar-email") });
  assert.equal(await bia.login(), 200);
}, true);
await check("convite de uso único libera o acesso sem e-mail", async () => {
  const join = (p) => p.post("/api/auth/register", { name: "Convidada", email: p.email, password: PASSWORD, invite: "convite-e2e", ...CONSENT });
  const before = mails.length, guest = new Person("convidada@exemplo.com");
  const rs = await Promise.all([join(guest), join(new Person("outra@exemplo.com"))]);
  assert.deepEqual(rs.map((r) => r.status).sort(), [202, 400]);
  if (rs[0].status === 202) assert.equal(await guest.login(), 200);
  assert.equal(mails.length, before);
}, true);
if (remote) for (const p of [ana, bia]) {
  p.email = `${crypto.randomUUID().slice(0, 8)}@exemplo.com`;
  await p.register(); assert.equal(await p.login(), 200);
}
await check("aceite dos Termos, aviso de risco e Web App", async () => {
  const refused = await new Person("sem-aceite@exemplo.com").post("/api/auth/register", { name: "Pessoa", email: "sem-aceite@exemplo.com", password: PASSWORD });
  assert.equal(refused.status, 422);
  assert.equal((await (await ana.post("/api/connection/pairing-code")).json()).detail.code, "risk_required");
  for (const p of [ana, bia]) assert.equal((await p.accept("risk")).status, 200);
  const me = await (await ana.get("/api/auth/me")).json();
  assert.ok(me.documents.terms.accepted_at && me.documents.risk.accepted_at && me.is_admin === false);
  assert.equal((await ana.post("/api/invites", { label: "x" })).status, 403);
  const sw = await fetch(`${app.url}/sw.js`), text = await sw.text();
  assert.match(sw.headers.get("content-type"), /javascript/); assert.match(sw.headers.get("cache-control"), /no-cache/);
  const files = JSON.parse(text.match(/FILES = (\[.*\])/)[1]);
  assert.ok(files.length > 10 && !files.some((f) => f.startsWith("/api")));
  for (const f of [...files, "/icons/apple-touch-icon.png"]) assert.equal((await fetch(app.url + f)).status, 200, f);
  const manifest = await (await fetch(`${app.url}/manifest.webmanifest`)).json();
  assert.equal(manifest.display, "standalone");
  for (const i of manifest.icons) assert.match((await fetch(app.url + i.src)).headers.get("content-type"), /png/);
});
await check("CSRF, origem, sessão e documentação fechada", async () => {
  assert.equal((await ana.post("/api/connection/pairing-code", {}, { "X-CSRF-Token": "x" })).status, 403);
  assert.equal((await ana.post("/api/connection/pairing-code", {}, { Origin: "https://mal.example" })).status, 403);
  assert.equal((await new Person("").get("/api/dashboard")).status, 401);
  assert.equal((await ana.get("/api/docs")).status, 404);
  assert.equal((await ana.post("/api/agent/pair", { code: "x".repeat(3 * 1024 * 1024) })).status, 413);
});
await check("conector: pareamento, sinal e recusa de conta demonstrativa", async () => {
  a = await ana.agent(); b = await bia.agent();
  assert.equal((await a.beat()).status, 200);
  assert.equal((await a.sync([], { account: { balance_type: 4 } })).status, 422);
  assert.equal((await a.sync([{ ...trade(1), balance_id: "999" }])).status, 422);
  assert.equal((await ana.json("/api/connection")).trades_imported, 0);
});
await check("importa 1.200 operações em lotes, sem duplicar", async () => {
  const all = Array.from({ length: 1200 }, (_, i) => trade(i + 1, i % 3 ? "8.25" : "-10"));
  for (let i = 0; i < 1200; i += 500) {
    const r = await a.sync(all.slice(i, i + 500), { final: i >= 1000 });
    assert.equal(r.status, 200); assert.equal((await r.json()).new, Math.min(500, 1200 - i));
  }
  assert.equal((await (await a.sync(all.slice(0, 500))).json()).new, 0);
  const t = await ana.json("/api/trades?period=all");
  assert.equal(t.total, 1200); assert.equal(t.net, 800 * 8.25 - 400 * 10);
});
await check("painel, estatísticas, calendário, filtros", async () => {
  const d = await ana.json("/api/dashboard?period=all");
  assert.equal(d.summary.net, 2600); assert.equal(d.balance.total, 1000);
  assert.equal((await ana.json("/api/statistics?period=all")).sample, 1200);
  const month = new Date(base).toISOString().slice(0, 7);
  assert.ok((await ana.json(`/api/calendar?month=${month}`)).weeks.length >= 4);
  assert.equal((await ana.json("/api/trades?period=all&market=otc&result=loss&sort=duration")).total, 200);
  assert.equal((await ana.json("/api/trades?period=all&search=gbp")).total, 600);
  const options = await ana.json("/api/account/options");
  assert.ok(options.timezones.includes("America/Sao_Paulo"));
});
await check("isolamento entre usuários", async () => {
  await b.sync([trade(1, "3")]);
  assert.equal((await bia.json("/api/trades?period=all")).total, 1);
  const id = (await ana.json("/api/trades?period=all")).items[0].id;
  assert.equal((await ana.get(`/api/trades/${id}`)).status, 200);
  assert.equal((await bia.get(`/api/trades/${id}`)).status, 404);
  const dump = await (await bia.get("/api/account/export")).text();
  assert.ok(!dump.includes(ana.email) && !/argon2|token_hash/.test(dump));
});
await check("metas, limites, movimentações e avisos", async () => {
  const r = await ana.call("PUT", "/api/risk", { daily_trades_limit: 5, daily_loss_limit: "100" });
  assert.equal(r.status, 200);
  assert.equal((await ana.post("/api/movements", { kind: "deposit", amount: "0.1", occurred_at: new Date().toISOString() })).status, 201);
  assert.equal((await ana.json("/api/movements"))[0].amount, 0.1);
  const n = await ana.json("/api/notifications");
  assert.ok(n.unread > 0);
  assert.equal((await ana.post("/api/notifications/read", { ids: null })).status, 204);
  assert.equal((await ana.json("/api/notifications")).unread, 0);
});
await check("relatórios PDF, Excel e CSV, e download do conector", async () => {
  for (const [path, magic] of [["reports?format=pdf&period=all", "%PDF"], ["reports?format=xlsx&period=all", "PK"], ["export/trades?format=csv&period=all", "\uFEFFID"], ["connector/download", "PK"]]) {
    const r = await ana.get(`/api/${path}`);
    const body = Buffer.from(await r.arrayBuffer());
    assert.equal(r.status, 200); assert.ok(body.toString().startsWith(magic), path); assert.ok(body.length > 1000);
  }
});
await check("pedidos simultâneos não perdem nem misturam dados", async () => {
  const rs = await Promise.all(Array.from({ length: 12 }, (_, i) => (i % 2 ? a : b).sync([trade(5000 + i, "1")], { final: false })));
  assert.ok(rs.every((r) => r.status === 200));
  assert.equal((await ana.json("/api/trades?period=all")).total, 1206);
  assert.equal((await bia.json("/api/trades?period=all")).total, 7);
});
await check("falha do provedor de e-mail é informada e não derruba o sistema", async () => {
  mailStatus = 401;
  assert.equal((await new Person("pessoa.c@exemplo.com").register()).status, 502);
  assert.equal((await new Person("pessoa.d@exemplo.com").register()).status, 503);
  mailStatus = 201;
  assert.equal((await ana.get("/api/auth/me")).status, 200);
}, true);
await check("dados e sessões persistem depois de reiniciar", async () => {
  await app.stop(); app = await start(options);
  assert.equal((await ana.json("/api/trades?period=all")).total, 1206);
  assert.equal((await a.beat()).status, 200);
}, true);
await check("recuperação de senha encerra as sessões", async () => {
  const before = mails.length;
  await new Person("").post("/api/auth/forgot-password", { email: ana.email }); await waitMail(before + 1);
  assert.equal((await new Person("").post("/api/auth/reset-password", { token: token("redefinir-senha"), password: "outra-Senha-77" })).status, 200);
  assert.equal((await ana.get("/api/auth/me")).status, 401);
  ana.cookie = ana.csrf = "";
  assert.equal(await ana.login("outra-Senha-77"), 200);
}, true);
await check("excluir a conta apaga só os dados dela", async () => {
  assert.equal((await ana.post("/api/account/delete", { password: remote ? PASSWORD : "outra-Senha-77" })).status, 204);
  assert.equal((await a.beat()).status, 401);
  assert.equal((await bia.json("/api/trades?period=all")).total, 7);
});
await check("limite de tentativas não é burlado com endereço falso", async () => {
  const codes = [];
  for (let i = 0; i < 12; i++) codes.push((await new Person("").post("/api/agent/pair", { code: "ABCDE-FGHJK", device_name: "x" }, { "X-Forwarded-For": `9.9.9.${i}` })).status);
  assert.equal(codes.at(-1), 429);
});
await app.stop(); brevo.close();
const bad = results.filter((r) => !r).length;
console.log(`\n${results.length - bad} de ${results.length} passaram`);
if (bad) console.log(app.log().slice(-4000));
process.exit(bad ? 1 : 0);
