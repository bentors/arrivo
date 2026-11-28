import createClient from "openapi-fetch";
import type { paths } from "./schema";

// Resolve fetch per call: openapi-fetch otherwise captures it at creation,
// which bypasses later stubs (tests) and polyfills.
export const api = createClient<paths>({
  baseUrl: "",
  fetch: (request) => globalThis.fetch(request),
});
