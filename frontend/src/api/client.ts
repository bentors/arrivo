import createClient from "openapi-fetch";
import type { paths } from "./schema";

// Resolve fetch per call: openapi-fetch otherwise captures it at creation,
// which bypasses later stubs (tests) and polyfills.
export const api = createClient<paths>({
  baseUrl: "",
  fetch: (request) => globalThis.fetch(request),
});

// Read per request: Django rotates the token at login.
const csrfToken = () =>
  document.cookie
    .split("; ")
    .find((c) => c.startsWith("csrftoken="))
    ?.slice("csrftoken=".length);

api.use({
  onRequest({ request }) {
    const token = csrfToken();
    if (token && request.method !== "GET" && request.method !== "HEAD") {
      request.headers.set("X-CSRFToken", token);
    }
    return request;
  },
});

/** Sets the csrftoken cookie; call once before the first render. */
export async function ensureCsrf(): Promise<void> {
  await api.GET("/api/auth/csrf/");
}
