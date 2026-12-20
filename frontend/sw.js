// Guarda só a interface (telas, scripts, fontes e ícones). Respostas de /api, com dados da conta,
// nunca passam por aqui. VERSION e FILES são preenchidos na compilação (vite.config.ts).
const VERSION = '__VERSION__'
const FILES = ['__FILES__']
const CACHE = `painel-${VERSION}`

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: 'reload' })))))
})

// Versão nova só assume quando a pessoa pede, para não trocar a tela no meio do uso.
self.addEventListener('message', (event) => { if (event.data === 'atualizar') self.skipWaiting() })

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (key.startsWith('painel-') && key !== CACHE) await caches.delete(key)
    await self.clients.claim()
  })())
})

self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (request.mode === 'navigate') {
    if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/app/')) return
    // Rede primeiro: com internet, abre sempre a versão publicada.
    event.respondWith(fetch(request, { signal: AbortSignal.timeout(6000) }).catch(async () => (await caches.match('/', { cacheName: CACHE })) ?? Response.error()))
  } else if (FILES.includes(url.pathname)) {
    event.respondWith(caches.match(url.pathname, { cacheName: CACHE }).then((hit) => hit ?? fetch(request)))
  }
})
