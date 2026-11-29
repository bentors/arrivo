import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { RejectedEventsPage } from "./RejectedEventsPage";

const EVENTS = "GET /api/orgs/o1/stores/s1/rejected-events/";

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1/rejected-events"]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId/rejected-events" element={<RejectedEventsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("shows rejected events with their reason", async () => {
  const receivedAt = "2026-01-02T15:04:05Z";
  stubFetch({
    [EVENTS]: () =>
      Response.json([
        {
          id: 1,
          external_event_id: "evt-42",
          event_type: "",
          error: "type: invalid_choice",
          received_at: receivedAt,
        },
      ]),
  });
  renderPage();
  expect(await screen.findByText("evt-42")).toBeInTheDocument();
  expect(screen.getByText("type: invalid_choice")).toBeInTheDocument();
  expect(screen.getByText(new Date(receivedAt).toLocaleString("pt-BR"))).toBeInTheDocument();
});

it("shows an empty state", async () => {
  stubFetch({ [EVENTS]: () => Response.json([]) });
  renderPage();
  expect(await screen.findByText("Nenhum evento rejeitado.")).toBeInTheDocument();
});

it("shows an error", async () => {
  stubFetch({ [EVENTS]: () => new Response(null, { status: 500 }) });
  renderPage();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Não foi possível carregar os eventos rejeitados.",
  );
});
