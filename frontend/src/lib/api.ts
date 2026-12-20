export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message) }
}

let csrf = ''
export const setCsrf = (token: string) => { csrf = token }
let onUnauthorized = () => {}
export const setUnauthorized = (fn: () => void) => { onUnauthorized = fn }
/** Os Termos mudaram com o painel aberto: a sessão é relida e o aceite aparece. */
let onTerms = () => {}
export const setTermsRequired = (fn: () => void) => { onTerms = fn }

async function request(method: string, path: string, body?: unknown): Promise<Response> {
  let r: Response
  try {
    r = await fetch(`/api${path}`, {
      method, credentials: 'same-origin',
      headers: { ...(body !== undefined && { 'Content-Type': 'application/json' }), ...(method !== 'GET' && { 'X-CSRF-Token': csrf }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'network', 'Sem conexão com o servidor. Verifique sua internet.')
  }
  if (r.ok) return r
  const detail = await r.json().then((d) => d?.detail, () => null)
  if (r.status === 401 && detail?.code === 'unauthenticated') onUnauthorized()
  if (r.status === 403 && detail?.code === 'terms_required') onTerms()
  throw new ApiError(r.status, detail?.code ?? 'error', detail?.message ?? 'O servidor não respondeu como esperado.')
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await request(method, path, body)
  return (r.status === 204 ? undefined : await r.json()) as T
}

export const api = {
  get: <T>(path: string) => json<T>('GET', path),
  post: <T = void>(path: string, body: unknown = {}) => json<T>('POST', path, body),
  put: <T = void>(path: string, body: unknown) => json<T>('PUT', path, body),
  delete: <T = void>(path: string) => json<T>('DELETE', path),
  async download(path: string) {
    const r = await request('GET', path)
    const name = /filename="([^"]+)"/.exec(r.headers.get('content-disposition') ?? '')?.[1] ?? 'arquivo'
    const url = URL.createObjectURL(await r.blob())
    const a = Object.assign(document.createElement('a'), { href: url, download: name })
    document.body.append(a); a.click(); a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10_000)
  },
}

export const query = (params: Record<string, string | number | undefined>) =>
  new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => [k, String(v)])).toString()
