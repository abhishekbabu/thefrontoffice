/**
 * How the service worker answers each request: what it may keep, and what it
 * must leave to the network.
 *
 * It keeps the app's shell — the page and its hashed scripts and styles —
 * and never an `/api` answer. Those carry the user's rosters and leagues,
 * which would then sit in the browser past the session that asked for them;
 * the server's own caches are what make them quick.
 */

/** Where the page itself is kept: every address the app owns is the same index.html. */
export const SHELL_KEY = "/";

/** Bumped to drop everything kept by an older worker on its activation. */
export const CACHE = "tfo-shell-v1";

/** What the worker installs with, so the app opens offline after one visit. */
export const PRECACHE = [SHELL_KEY, "/manifest.webmanifest", "/favicon.svg", "/icons/icon-192.png"];

/**
 * - `network`: not the worker's to answer — another origin, a write, or the API.
 * - `page`: the network's answer, kept as the shell; the kept shell when offline.
 * - `asset`: kept for good once fetched, since its name changes with its content.
 * - `static`: the network's answer, kept; the kept copy when offline.
 */
export type Strategy = "network" | "page" | "asset" | "static";

export function strategyFor(request: { method: string; mode: string; url: string }, origin: string): Strategy {
  const url = new URL(request.url);

  if (request.method !== "GET" || url.origin !== origin || url.pathname.startsWith("/api/")) return "network";

  if (request.mode === "navigate") return "page";

  return url.pathname.startsWith("/assets/") ? "asset" : "static";
}
