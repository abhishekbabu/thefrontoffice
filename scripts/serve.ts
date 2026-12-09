// The app as one command (`just ui`, `just preview`, the container): the Python
// app on an internal port, then, once it answers its health check, the gateway
// in front of it on the public one, serving the contract and web/dist. Stopping
// this process (Ctrl-C, a kill, the container stopping) stops both, and either
// one exiting stops the other, so neither is left serving alone.
//
//   bun scripts/serve.ts [--port 8000] [--python-port 8001]
//
// The port is `--port`, else `PORT` (the environment or `.env`, which Bun
// reads), else 8000; Python's is `--python-port`, else `FO_PYTHON_PORT`, else
// the next one up. Python runs through `uv run` unless `FO_PYTHON_RUNNER` says
// otherwise (the container's is empty: its venv is on PATH).

const HEALTH_TIMEOUT_MS = 120_000

const option = (name: string): string | undefined => {
  const at = process.argv.indexOf(name)
  return at === -1 ? undefined : process.argv[at + 1]
}

const port = Number(option("--port") ?? process.env["PORT"] ?? 8000)
const pythonPort = Number(option("--python-port") ?? process.env["FO_PYTHON_PORT"] ?? port + 1)
const runner = (process.env["FO_PYTHON_RUNNER"] ?? "uv run").split(" ").filter((part) => part !== "")
const python = `http://127.0.0.1:${pythonPort}`

const children: Array<{ readonly kill: () => void }> = []

const stop = (code: number): never => {
  for (const child of children) child.kill()
  process.exit(code)
}

process.on("SIGINT", () => stop(0))
process.on("SIGTERM", () => stop(0))

const backend = Bun.spawn(
  [...runner, "uvicorn", "thefrontoffice.adapters.inbound.web.api:serve", "--factory", "--host", "127.0.0.1", "--port", `${pythonPort}`],
  { stdout: "inherit", stderr: "inherit", env: process.env },
)
children.push(backend)

/** Whether the Python app answers its health check before `deadline`, or has exited. */
const healthy = async (deadline: number): Promise<boolean> => {
  while (Date.now() < deadline && backend.exitCode === null) {
    const ok = await fetch(`${python}/api/health`).then(
      (response) => response.ok,
      () => false,
    )
    if (ok) return true
    await Bun.sleep(250)
  }
  return false
}

if (!(await healthy(Date.now() + HEALTH_TIMEOUT_MS))) {
  console.error(`The Python app did not answer ${python}/api/health; stopping.`)
  stop(1)
}

const gateway = Bun.spawn(["bun", "apps/server/src/Main.ts"], {
  stdout: "inherit",
  stderr: "inherit",
  env: {
    ...process.env,
    FO_GATEWAY_PORT: `${port}`,
    FO_GATEWAY_HOST: process.env["FO_GATEWAY_HOST"] ?? "127.0.0.1",
    FO_PYTHON_URL: python,
    FO_WEB_DIST: process.env["FO_WEB_DIST"] ?? "web/dist",
    // A field the contract does not read is logged and passed on, not a 500 on the page.
    FO_CONTRACT: process.env["FO_CONTRACT"] ?? "warn",
  },
})
children.push(gateway)

console.log(`\n  The Front Office on http://127.0.0.1:${port} (the Python app behind it on ${pythonPort})\n`)

const exited = await Promise.race([backend.exited, gateway.exited])
stop(exited === 0 ? 0 : 1)

export {}
