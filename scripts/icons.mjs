// Gera os ícones e telas de abertura do Web App a partir de frontend/public/icon.svg.
// Só é preciso rodar de novo se o ícone ou a lista de telas mudar. Exige o Edge e o pacote playwright-core:
//   node scripts/icons.mjs <pasta que contém node_modules/playwright-core>
import { mkdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));
const { chromium } = createRequire(join(resolve(process.argv[2] ?? "."), "x.js"))("playwright-core");
const out = join(root, "frontend/public/icons");
mkdirSync(out, { recursive: true });
const svg = readFileSync(join(root, "frontend/public/icon.svg"), "utf8");
const square = svg.replace(' rx="8"', "");
const config = readFileSync(join(root, "frontend/pwa.config.ts"), "utf8");
const screens = [...config.split("SCREENS = [")[1].split("\n]")[0].matchAll(/\[(\d+), (\d+), (\d)\]/g)].map((m) => m.slice(1).map(Number));

const browser = await chromium.launch({ channel: "msedge" });
const page = await browser.newPage();
const shot = async (name, width, height, body, transparent = false) => {
  await page.setViewportSize({ width, height });
  await page.setContent(`<style>*{margin:0}body{width:${width}px;height:${height}px;display:grid;place-items:center;font-family:'Segoe UI',system-ui,sans-serif}svg{display:block}</style>${body}`);
  await page.screenshot({ path: join(out, name), omitBackground: transparent });
};
const sized = (code, px) => code.replace("<svg ", `<svg width="${px}" height="${px}" `);

for (const px of [192, 512]) await shot(`icone-${px}.png`, px, px, sized(svg, px), true);
// Android recorta o ícone em círculo, gota etc.: fundo inteiro e desenho na área segura.
await shot("icone-recortavel-512.png", 512, 512, `<style>body{background:#F59E0B}</style>${sized(square, 400)}`);
await shot("apple-touch-icon.png", 180, 180, `<style>body{background:#F59E0B}</style>${sized(square, 164)}`);
for (const [w, h, r] of screens) await shot(`abertura-${w * r}x${h * r}.png`, w * r, h * r, `<style>body{background:#09090B}</style>${sized(svg, 96 * r)}`);
await shot("compartilhar.png", 1200, 630, `<style>body{background:#09090B;color:#F4F4F5}div{width:980px}h1{font-size:76px;font-weight:600;letter-spacing:-2px;margin-top:40px}p{font-size:34px;color:#A1A1AA;margin-top:14px;line-height:1.35}</style>
  <div>${sized(svg, 132)}<h1>Painel Financeiro</h1><p>Acompanhe os resultados da sua conta real.<br>Somente leitura, sem vínculo com a corretora.</p></div>`);
await browser.close();
console.log(`${screens.length} telas de abertura e 5 imagens em frontend/public/icons`);
