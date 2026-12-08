// Boot the gateway on Bun, ask /api/health, stop it: what CI proves on each OS.
// No Python app is needed, since the gateway answers its health check itself.
// Run with `just gateway-smoke`.

const PORT = "8123"
const ATTEMPTS = 50
const url = `http://127.0.0.1:${PORT}/api/health`

const server = Bun.spawn(["bun", "apps/server/src/Main.ts"], {
  env: { ...process.env, FO_GATEWAY_PORT: PORT },
  stdout: "inherit",
  stderr: "inherit",
})

const healthy = async (): Promise<boolean> => {
  for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
    const answer = await fetch(url).then(
      async (response) => (response.ok ? await response.json() : undefined),
      () => undefined,
    )
    if (JSON.stringify(answer) === JSON.stringify({ status: "ok" })) return true
    await Bun.sleep(200)
  }
  return false
}

const ok = await healthy()
server.kill()
await server.exited
console.log(ok ? `${url} answered {"status":"ok"}` : `${url} never answered`)
process.exit(ok ? 0 : 1)

export {}
