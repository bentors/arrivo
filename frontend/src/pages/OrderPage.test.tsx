import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { OrderPage } from "./OrderPage";

const STORES = "GET /api/orgs/o1/stores/";
const ORDER = "GET /api/orgs/o1/stores/s1/orders/7/";

const stores = () => Response.json([{ id: "s1", name: "Loja", timezone: "America/Manaus" }]);

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1/orders/7"]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId/orders/:orderId" element={<OrderPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("shows the timeline and clocks in store time", async () => {
  stubFetch({
    [STORES]: stores,
    [ORDER]: () =>
      Response.json({
        id: 7,
        external_id: "PED-7",
        placed_at: "2026-12-02T02:30:00Z",
        current_stage: "paid",
        tracking_code: "BR123",
        events: [
          { type: "order.created", occurred_at: "2026-12-02T02:00:00Z" },
          { type: "order.paid", occurred_at: "2026-12-02T02:30:00Z" },
        ],
        clocks: [
          {
            stage: "handling",
            target_business_days: 2,
            started_at: "2026-12-02T02:30:00Z",
            due_at: "2026-12-04T02:30:00Z",
            finished_at: null,
            status: "breached",
          },
        ],
      }),
  });
  renderPage();
  expect(await screen.findByRole("heading", { level: 1, name: "PED-7" })).toBeInTheDocument();
  const item = (await screen.findByText("Pagamento aprovado")).closest("li")!;
  expect(item).toHaveTextContent("01/12/2026, 22:30");
  expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(2);
  expect(screen.getByText("BR123")).toBeInTheDocument();
  const row = screen.getByRole("row", { name: /Preparação/ });
  expect(row).toHaveTextContent("2 dias úteis");
  expect(row).toHaveTextContent("03/12/2026, 22:30");
  expect(row).toHaveTextContent("atrasado");
  expect(row.querySelectorAll("td")[4]).toHaveTextContent("—");
});

it("404 shows not found", async () => {
  stubFetch({ [STORES]: stores, [ORDER]: () => new Response("{}", { status: 404 }) });
  renderPage();
  expect(await screen.findByText("Pedido não encontrado.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Pedidos" })).toHaveAttribute("href", "/o/o1/stores/s1/orders");
});
