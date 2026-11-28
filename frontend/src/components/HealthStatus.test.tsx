import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { HealthStatus } from "./HealthStatus";

const renderWithClient = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <HealthStatus />
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("shows the API as online", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json({ status: "ok", database: "ok" }),
  );
  renderWithClient();
  expect(await screen.findByText("API online")).toBeInTheDocument();
});

it("shows the API as unavailable when the database is down", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    Response.json({ status: "error", database: "error" }, { status: 503 }),
  );
  renderWithClient();
  expect(await screen.findByText("API indisponível")).toBeInTheDocument();
});
