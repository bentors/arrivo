import type { Breadcrumb, ErrorEvent } from "@sentry/react";
import { describe, expect, it } from "vitest";
import { scrubBreadcrumb, scrubEvent, scrubUrl } from "./sentryScrub";

describe("scrubUrl", () => {
  it("hides reset and invite credentials", () => {
    expect(scrubUrl("https://a.example/reset-password/Mq/abc-123?x=1")).toBe(
      "https://a.example/reset-password/[filtered]?x=1",
    );
    expect(scrubUrl("/invite/tok_en")).toBe("/invite/[filtered]");
  });
  it("leaves other urls alone", () => {
    expect(scrubUrl("/orders/12")).toBe("/orders/12");
  });
});

describe("scrubEvent / scrubBreadcrumb", () => {
  it("scrubs the event request url", () => {
    const e = scrubEvent({ request: { url: "https://a.example/invite/secret" } } as ErrorEvent);
    expect(e.request?.url).toBe("https://a.example/invite/[filtered]");
  });
  it("scrubs from, to and url in breadcrumb data", () => {
    const b = scrubBreadcrumb({
      category: "navigation",
      data: { from: "/invite/a", to: "/reset-password/u/t", url: "/invite/b", other: 1 },
    } as Breadcrumb);
    expect(b.data).toEqual({
      from: "/invite/[filtered]",
      to: "/reset-password/[filtered]",
      url: "/invite/[filtered]",
      other: 1,
    });
  });
});
