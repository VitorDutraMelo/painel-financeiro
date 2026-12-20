// Partes do Web App geradas na compilação: lista de arquivos do Service Worker, telas de abertura do
// iPhone e cartão de compartilhamento.
import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join, sep } from 'node:path'
import type { HtmlTagDescriptor, Plugin } from 'vite'

/** Largura, altura e densidade de cada tela da Apple. As imagens vêm de scripts/icons.mjs. */
export const SCREENS = [
  [440, 956, 3], [402, 874, 3], [420, 912, 3], [430, 932, 3], [393, 852, 3], [428, 926, 3], [390, 844, 3], [375, 812, 3],
  [414, 896, 3], [414, 896, 2], [375, 667, 2], [320, 568, 2],
  [744, 1133, 2], [768, 1024, 2], [810, 1080, 2], [820, 1180, 2], [834, 1194, 2], [834, 1210, 2], [1024, 1366, 2], [1032, 1376, 2],
]

const meta = (property: string, content: string): HtmlTagDescriptor => ({ tag: 'meta', attrs: { property, content }, injectTo: 'head' })

export function pwa(): Plugin {
  let out = 'dist'
  return {
    name: 'painel-pwa',
    configResolved(config) { out = config.build.outDir },
    transformIndexHtml() {
      const tags: HtmlTagDescriptor[] = SCREENS.map(([w, h, r]) => ({
        tag: 'link', injectTo: 'head', attrs: {
          rel: 'apple-touch-startup-image', href: `/icons/abertura-${w * r}x${h * r}.png`,
          media: `(device-width: ${w}px) and (device-height: ${h}px) and (-webkit-device-pixel-ratio: ${r}) and (orientation: portrait)`,
        },
      }))
      const site = process.env.PUBLIC_URL  // redes sociais exigem endereço completo
      if (site) tags.push(meta('og:url', `${site}/`), meta('og:image', `${site}/icons/compartilhar.png`))
      return tags
    },
    closeBundle() {
      const files = readdirSync(out, { recursive: true, encoding: 'utf8' }).map((f) => f.split(sep).join('/'))
        // Só a interface. O Geist traz outros alfabetos, que não são usados aqui.
        .filter((f) => /^assets\/.*\.(js|css)$|^assets\/geist-latin-wght.*\.woff2$|^icon\.svg$|^icons\/icone-192\.png$|^manifest\.webmanifest$/.test(f)).sort()
      const hash = createHash('sha256')
      for (const f of ['index.html', ...files]) hash.update(f).update(readFileSync(join(out, f)))
      const worker = readFileSync(join(import.meta.dirname, 'sw.js'), 'utf8')
      hash.update(worker)
      writeFileSync(join(out, 'sw.js'), worker.replace('__VERSION__', hash.digest('hex').slice(0, 12))
        .replace("['__FILES__']", JSON.stringify(['/', ...files.map((f) => `/${f}`)])))
    },
  }
}
