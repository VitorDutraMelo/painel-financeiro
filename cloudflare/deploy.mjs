// Publica o servidor e depois a entrada pública, e confere se a versão nova responde.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
for (const p of ["api/python_modules", "api/src/app", "api/src/connector_bundle.py", "../frontend/dist/_headers"])
  if (!existsSync(join(here, p))) throw new Error(`Falta ${p}: rode "npm run build" antes.`);
const env = { ...process.env };
delete env.WRANGLER_CI_OVERRIDE_NAME; // o Workers Builds forçaria o mesmo nome nos dois
const wrangler = join(here, "node_modules", "wrangler", "bin", "wrangler.js");
for (const config of ["api/wrangler.jsonc", "wrangler.jsonc"])
  execFileSync(process.execPath, [wrangler, "deploy", "-c", config], { cwd: here, env, stdio: "inherit" });

const url = readFileSync(join(here, "api", "wrangler.jsonc"), "utf8").match(/"APP_URL": "([^"]+)"/)[1];
for (let i = 0; ; i++) {
  const r = await fetch(`${url}/api/health`).catch(() => null);
  if (r?.ok) break;
  if (i === 20) throw new Error(`${url} não respondeu depois da publicação (${r?.status}).`);
  await new Promise((done) => setTimeout(done, 3000));
}
console.log(`No ar: ${url}`);
