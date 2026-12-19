// PostgreSQL local (WASM) para desenvolvimento e testes, sem instalar nada no sistema.
// Uso: node server.mjs [porta] [pasta-de-dados]   (sem pasta = banco em memória)
import { PGlite } from '@electric-sql/pglite'
import { PGLiteSocketServer } from '@electric-sql/pglite-socket'
const port = Number(process.argv[2] ?? 55432)
const dir = process.argv[3]
const db = await PGlite.create(dir ? { dataDir: dir } : {})
const server = new PGLiteSocketServer({ db, port, host: '127.0.0.1', maxConnections: 20 })
await server.start()
console.log(`PostgreSQL local em 127.0.0.1:${port}${dir ? ' (' + dir + ')' : ' (em memória)'}`)
for (const s of ['SIGINT', 'SIGTERM']) process.on(s, async () => { await server.stop(); await db.close(); process.exit(0) })
