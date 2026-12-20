// Cria links de convite de uso único, válidos por 7 dias: npm run invite [-- quantidade]
// Só quem tem acesso à conta Cloudflare consegue. Lá fica apenas o resumo (SHA-256) do código.
// Cada execução cancela os convites anteriores que ainda não foram usados.
import { execFileSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const count = Math.min(Math.max(Number(process.argv[2] ?? 1) || 1, 1), 20);
const until = Math.floor(Date.now() / 1000) + 7 * 86400;
const codes = Array.from({ length: count }, () => randomBytes(32).toString("base64url"));
const value = codes.map((c) => `${createHash("sha256").update(c).digest("hex")}:${until}`).join(",");
execFileSync(process.execPath, [join(here, "node_modules", "wrangler", "bin", "wrangler.js"), "secret", "put", "INVITES", "-c", "api/wrangler.jsonc"],
  { cwd: here, input: value, stdio: ["pipe", "ignore", "inherit"] });
const url = readFileSync(join(here, "api", "wrangler.jsonc"), "utf8").match(/"APP_URL": "([^"]+)"/)[1];
console.log("Convites de uso único, válidos por 7 dias. Trate cada link como uma senha:");
for (const code of codes) console.log(`${url}/cadastro#convite=${code}`);
