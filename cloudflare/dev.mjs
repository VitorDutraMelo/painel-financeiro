// Os dois Workers neste computador, com banco próprio em .wrangler/ (nada vai para a Cloudflare).
// `npm run dev` abre sem confirmação de e-mail; os testes usam um Brevo falso.
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));

export async function start({ port = 8790, vars = {}, state = ".wrangler/state", quiet = false } = {}) {
  const all = { ENV: "development", APP_URL: `http://localhost:${port}`, ...vars };
  writeFileSync(join(here, "api", ".dev.vars"), Object.entries(all).map(([k, v]) => `${k}="${v}"\n`).join(""));
  const child = spawn(process.execPath, [join(here, "node_modules", "wrangler", "bin", "wrangler.js"), "dev", "-c", "wrangler.jsonc",
    "-c", "api/wrangler.jsonc", "--port", String(port), "--ip", "127.0.0.1", "--persist-to", state],
  { cwd: here, env: { ...process.env, WRANGLER_HIDE_BANNER: "true", CI: "1" }, stdio: ["ignore", "pipe", "pipe"] });
  let log = "";
  for (const s of [child.stdout, child.stderr]) s.on("data", (d) => { log += d; if (!quiet) process.stdout.write(d); });
  const url = `http://localhost:${port}`;
  const stop = () => new Promise((done) => {
    child.once("exit", done);
    if (process.platform === "win32") try { execFileSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" }); } catch { done(); }
    else child.kill("SIGINT");
  });
  for (let i = 0; i < 120; i++) {
    if (child.exitCode !== null) throw new Error(`wrangler parou:\n${log.slice(-3000)}`);
    try { if ((await fetch(`${url}/api/health`)).ok) return { url, stop, log: () => log }; } catch { /* ainda abrindo */ }
    await new Promise((r) => setTimeout(r, 1000));
  }
  await stop();
  throw new Error(`não respondeu:\n${log.slice(-3000)}`);
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { url } = await start({ vars: { REQUIRE_EMAIL_VERIFICATION: "false" } });
  console.log(`\nPainel em ${url}`);
}
