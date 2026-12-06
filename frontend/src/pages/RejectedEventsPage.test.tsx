import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { RejectedEventsPage } from "./RejectedEventsPage";

const EVENTS = "GET /api/orgs/o1/stores/s1/rejected-events/";

const STORES = "GET /api/orgs/o1/stores/";

const renderPage = (entry = "/o/o1/stores/s1/rejected-events") =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[entry]}>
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
    [STORES]: () => Response.json([{ id: "s1", name: "Loja", timezone: "America/Manaus" }]),
    [EVENTS]: () =>
      Response.json({
        count: 1,
        next: null,
        previous: null,
        results: [
          {
            id: 1,
            external_event_id: "evt-42",
            event_type: "",
            error: "type: invalid_choice",
            received_at: receivedAt,
          },
        ],
      }),
  });
  renderPage();
  expect(await screen.findByText("evt-42")).toBeInTheDocument();
  expect(screen.getByText("type: invalid_choice")).toBeInTheDocument();
  expect(await screen.findByText("02/01/2026, 11:04")).toBeInTheDocument();
});

it("shows an empty state", async () => {
  stubFetch({ [EVENTS]: () => Response.json({ count: 0, next: null, previous: null, results: [] }) });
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

it("shows the pager and loads page 2", async () => {
  const row = (id: number) => ({
    id,
    external_event_id: `evt-${id}`,
    event_type: "",
    error: "x",
    received_at: "2026-01-02T15:04:05Z",
  });
  const pages: string[] = [];
  stubFetch({
    [EVENTS]: (req) => {
      const page = new URL(req.url).searchParams.get("page") ?? "1";
      pages.push(page);
      return Response.json({
        count: 30,
        next: null,
        previous: null,
        results: [row(page === "2" ? 26 : 1)],
      });
    },
  });
  renderPage();
  expect(await screen.findByText("Página 1 de 2")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Próxima" }));
  expect(await screen.findByText("evt-26")).toBeInTheDocument();
  expect(pages).toContain("2");
});

it("falls back to page 1 when the URL page is out of range", async () => {
  const row = {
    id: 1,
    external_event_id: "evt-1",
    event_type: "",
    error: "x",
    received_at: "2026-01-02T15:04:05Z",
  };
  stubFetch({
    [EVENTS]: (req) =>
      new URL(req.url).searchParams.get("page") === "5"
        ? new Response(null, { status: 404 })
        : Response.json({ count: 1, next: null, previous: null, results: [row] }),
  });
  renderPage("/o/o1/stores/s1/rejected-events?page=5");
  expect(await screen.findByText("evt-1")).toBeInTheDocument();
});
