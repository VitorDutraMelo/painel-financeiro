// Monta o que os dois Workers publicam: telas, código Python, pacotes WASM e o conector.
// Precisa de Node e uv. Não usa o Python do computador para executar nada do Worker.
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url));
const root = join(here, "..");
const api = join(here, "api");
// Endereço público, usado no cartão de compartilhamento.
process.env.PUBLIC_URL ??= readFileSync(join(api, "wrangler.jsonc"), "utf8").match(/"APP_URL": "([^"]+)"/)[1];
const run = (cmd, args, cwd = root) => execFileSync(cmd, args, { cwd, stdio: "inherit", shell: process.platform === "win32" });

run("npm", ["ci", "--no-audit", "--no-fund"], join(root, "frontend"));
run("npm", ["run", "build"], join(root, "frontend"));
cpSync(join(here, "site", "_headers"), join(root, "frontend", "dist", "_headers"));
// O instalador do Windows é feito no CI (desktop/build.py); aqui ele só é copiado para o site.
const installer = join(root, "desktop", "dist");
if (existsSync(join(installer, "versao.json"))) cpSync(installer, join(root, "frontend", "dist", "app"), { recursive: true });

const modules = join(api, "python_modules");
rmSync(modules, { recursive: true, force: true });
run("uv", ["pip", "install", "--target", "cloudflare/api/python_modules", "--python-platform", "wasm32-pyemscripten_2026_0",
  "--python-version", "3.14", "--only-binary", ":all:", "--require-hashes", "--no-deps",
  "-r", "backend/requirements-worker.txt"]);
rmSync(join(modules, "bin"), { recursive: true, force: true });

const app = join(api, "src", "app");
rmSync(app, { recursive: true, force: true });
cpSync(join(root, "backend", "app"), app, { recursive: true, filter: (p) => !p.includes("__pycache__") && !p.endsWith("email_setup.py") });

const connector = join(root, "connector");
const files = readdirSync(connector, { recursive: true, withFileTypes: true })
  .filter((f) => f.isFile() && /\.(py|txt|bat|sh|md|ico)$/.test(f.name) && f.name !== "servidor.txt")
  .map((f) => join(f.parentPath, f.name))
  .filter((p) => !p.split(sep).some((part) => part === "tests" || part === "__pycache__"))
  .sort();
const entries = files.map((p) => `    ${JSON.stringify(relative(connector, p).split(sep).join("/"))}: b64decode("${readFileSync(p).toString("base64")}"),`);
writeFileSync(join(api, "src", "connector_bundle.py"), `# Gerado por build.mjs a partir de connector/\nfrom base64 import b64decode\n\nFILES = {\n${entries.join("\n")}\n}\n`);
console.log(`Pronto: ${files.length} arquivos do conector.`);
