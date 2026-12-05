/**
 * The service worker, built to `/sw.js` (`vite.config.ts`) and registered by
 * `main.ts` in a production build. What it answers, and how, is `strategy.ts`.
 *
 * The DOM library has no worker types, so the few this uses are declared here.
 */
import { CACHE, PRECACHE, SHELL_KEY, strategyFor } from "@/sw/strategy";

interface WorkerEvent extends Event {
  waitUntil(work: Promise<unknown>): void;
}

interface FetchEvent extends WorkerEvent {
  readonly request: Request;
  respondWith(response: Promise<Response>): void;
}

interface WorkerScope {
  readonly clients: { claim(): Promise<void> };
  skipWaiting(): Promise<void>;
}

/** Whether this runs as a service worker, which is the only place this module is loaded. */
function isWorker(global: typeof globalThis): global is WorkerScope & typeof globalThis {
  return "skipWaiting" in global && "clients" in global;
}

const isLasting = (event: Event): event is WorkerEvent => "waitUntil" in event;

const isFetch = (event: Event): event is FetchEvent => "respondWith" in event && isLasting(event);

function workerScope(): WorkerScope & typeof globalThis {
  const global = globalThis;

  if (isWorker(global)) return global;

  throw new Error("sw.js runs only as a service worker.");
}

const scope = workerScope();

/** The network's answer, kept under `key` when it is a good one; what was kept, when the network fails. */
async function networkFirst(request: Request, key: Request | string): Promise<Response> {
  const cache = await caches.open(CACHE);

  try {
    const response = await fetch(request);

    if (response.ok) await cache.put(key, response.clone());

    return response;
  } catch (error) {
    const kept = await cache.match(key);

    if (kept) return kept;

    throw error;
  }
}

/** What was kept, or the network's answer, kept from then on. */
async function cacheFirst(request: Request): Promise<Response> {
  const cache = await caches.open(CACHE);

  const kept = await cache.match(request);

  if (kept) return kept;

  const response = await fetch(request);

  if (response.ok) await cache.put(request, response.clone());

  return response;
}

scope.addEventListener("install", (event) => {
  if (!isLasting(event)) return;

  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => scope.skipWaiting()),
  );
});

scope.addEventListener("activate", (event) => {
  if (!isLasting(event)) return;

  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => scope.clients.claim()),
  );
});

scope.addEventListener("fetch", (event) => {
  if (!isFetch(event)) return;

  const { request } = event;
  const strategy = strategyFor(request, scope.location.origin);

  if (strategy === "network") return;

  if (strategy === "page") return event.respondWith(networkFirst(request, SHELL_KEY));

  event.respondWith(strategy === "asset" ? cacheFirst(request) : networkFirst(request, request));
});
