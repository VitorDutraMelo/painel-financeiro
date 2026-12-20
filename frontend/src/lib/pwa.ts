import { useSyncExternalStore } from 'react'

interface InstallEvent extends Event { prompt: () => Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }
export type Platform = 'iphone' | 'android' | 'windows' | 'other'

/** Dentro do aplicativo para Windows (WebView2) não há o que instalar. */
const insideDesktopApp = () => !!(window as { chrome?: { webview?: unknown } }).chrome?.webview

export function platformOf(ua: string, touch = 0): Platform {
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touch > 1)) return 'iphone'  // iPad se apresenta como Mac
  return /Android/.test(ua) ? 'android' : /Windows/.test(ua) ? 'windows' : 'other'
}
/** Navegador embutido do Instagram, LinkedIn e similares: não instala aplicativos. */
export const isSocialBrowser = (ua: string) => /Instagram|LinkedInApp|FBAN|FBAV|Twitter|TikTok|musical_ly/i.test(ua)

export const platform = () => platformOf(navigator.userAgent, navigator.maxTouchPoints)
export const socialBrowser = () => isSocialBrowser(navigator.userAgent)
const standalone = () => matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true

let prompt: InstallEvent | null = null
let installed = false
let waiting: ServiceWorker | null = null
const listeners = new Set<() => void>()
const changed = () => listeners.forEach((f) => f())
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f) } }

export function startPwa() {
  installed = insideDesktopApp() || standalone()
  if (insideDesktopApp()) return
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); prompt = e as InstallEvent; changed() })
  window.addEventListener('appinstalled', () => { installed = true; prompt = null; changed() })
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  let controlled = !!navigator.serviceWorker.controller
  navigator.serviceWorker.addEventListener('controllerchange', () => { if (controlled) window.location.reload(); controlled = true })
  navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).then((reg) => {
    const ready = () => { if (reg.waiting && navigator.serviceWorker.controller) { waiting = reg.waiting; changed() } }
    ready()
    reg.addEventListener('updatefound', () => reg.installing?.addEventListener('statechange', ready))
    // Aplicativo instalado pode ficar dias aberto: procura versão nova ao voltar para ele.
    let last = Date.now()
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && Date.now() - last > 3600_000) { last = Date.now(); reg.update().catch(() => {}) }
    })
  }, () => { /* sem Service Worker, o site funciona normalmente */ })
}

/** Pergunta do próprio navegador. Devolve false quando ele não a oferece. */
export async function install() {
  if (!prompt) return false
  const p = prompt
  prompt = null
  await p.prompt()
  if ((await p.userChoice).outcome === 'accepted') installed = true
  changed()
  return true
}
export const useInstalled = () => useSyncExternalStore(subscribe, () => installed)
export const useUpdate = () => useSyncExternalStore(subscribe, () => waiting)
export const applyUpdate = () => waiting?.postMessage('atualizar')
