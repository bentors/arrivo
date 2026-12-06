import { expect, it } from "vitest";
import { formatDateTime } from "./format";

it("formats in the given time zone", () => {
  expect(formatDateTime("2026-12-02T02:30:00Z", "America/Sao_Paulo")).toBe("01/12/2026, 23:30");
  expect(formatDateTime("2026-12-02T02:30:00Z", "UTC")).toBe("02/12/2026, 02:30");
});
