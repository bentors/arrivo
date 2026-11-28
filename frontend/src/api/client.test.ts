import { afterEach, expect, it, vi } from "vitest";
import { api } from "./client";

afterEach(() => vi.restoreAllMocks());

const stub = () =>
  vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
const sent = (spy: ReturnType<typeof stub>) => spy.mock.calls[0][0] as Request;

it("adds the CSRF header on POST", async () => {
  document.cookie = "csrftoken=abc";
  const spy = stub();
  await api.POST("/api/auth/logout/");
  expect(sent(spy).headers.get("X-CSRFToken")).toBe("abc");
});

it("reads the cookie on every request (Django rotates it at login)", async () => {
  const spy = stub();
  document.cookie = "csrftoken=old";
  await api.POST("/api/auth/logout/");
  document.cookie = "csrftoken=new";
  await api.POST("/api/auth/logout/");
  expect((spy.mock.calls[1][0] as Request).headers.get("X-CSRFToken")).toBe("new");
});

it("omits it on GET", async () => {
  document.cookie = "csrftoken=abc";
  const spy = stub();
  await api.GET("/api/auth/csrf/");
  expect(sent(spy).headers.has("X-CSRFToken")).toBe(false);
});
