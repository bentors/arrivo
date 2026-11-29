import { vi } from "vitest";

type Handler = (req: Request) => Response;

/** Routes fetch by "METHOD /path"; unknown routes fail loudly. Handlers run per call. */
export function stubFetch(routes: Record<string, Handler>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const req = input as Request;
    const key = `${req.method} ${new URL(req.url).pathname}`;
    const handler = routes[key];
    if (!handler) throw new Error(`unstubbed request: ${key}`);
    return handler(req);
  });
}
