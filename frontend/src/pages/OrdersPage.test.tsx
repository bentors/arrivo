import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { OrdersPage } from "./OrdersPage";

const STORES = "GET /api/orgs/o1/stores/";
const ORDERS = "GET /api/orgs/o1/stores/s1/orders/";

const stores = () =>
  Response.json([{ id: "s1", name: "Loja", timezone: "America/Manaus" }]);
const order = (over: object = {}) => ({
  id: 7,
  external_id: "PED-7",
  placed_at: "2026-12-02T02:30:00Z",
  current_stage: "paid",
  sla_status: "breached",
  tracking_code: "BR123",
  ...over,
});
const list = (results: object[], count = results.length) =>
  Response.json({ count, next: null, previous: null, results });

const renderPage = (entry = "/o/o1/stores/s1/orders") =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId/orders" element={<OrdersPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("lists orders with labels and store-local times", async () => {
  stubFetch({
    [STORES]: stores,
    [ORDERS]: () =>
      list([
        order(),
        order({ id: 8, external_id: "PED-8", sla_status: null, tracking_code: null }),
      ]),
  });
  renderPage();
  expect(await screen.findAllByText("01/12/2026, 22:30")).toHaveLength(2);
  const rows = screen.getAllByRole("row");
  expect(rows[1]).toHaveTextContent("Pago");
  expect(rows[1]).toHaveTextContent("atrasado");
  expect(rows[1]).toHaveTextContent("BR123");
  expect(rows[2]).toHaveTextContent("PED-8");
  expect(rows[2].querySelectorAll("td")[3]).toHaveTextContent("—");
  expect(rows[2].querySelectorAll("td")[4]).toHaveTextContent("—");
});

it("filters go to the URL and the request", async () => {
  const queries: URLSearchParams[] = [];
  stubFetch({
    [STORES]: stores,
    [ORDERS]: (req) => {
      queries.push(new URL(req.url).searchParams);
      return list([order()]);
    },
  });
  renderPage("/o/o1/stores/s1/orders?sla_status=at_risk&page=2");
  const sla = await screen.findByLabelText("Status do SLA");
  expect(sla).toHaveValue("at_risk");
  expect(queries[0].get("page")).toBe("2");
  await userEvent.selectOptions(sla, "atrasado");
  await screen.findByText("PED-7");
  const last = queries[queries.length - 1];
  expect(last.get("sla_status")).toBe("breached");
  expect(last.get("page") ?? "1").toBe("1");
});

it("keeps filters when paging", async () => {
  const queries: URLSearchParams[] = [];
  stubFetch({
    [STORES]: stores,
    [ORDERS]: (req) => {
      queries.push(new URL(req.url).searchParams);
      return list([order()], 30);
    },
  });
  renderPage("/o/o1/stores/s1/orders?stage=paid");
  await userEvent.click(await screen.findByRole("button", { name: "Próxima" }));
  await screen.findByText("Página 2 de 2");
  const last = queries[queries.length - 1];
  expect(last.get("stage")).toBe("paid");
  expect(last.get("page")).toBe("2");
});

it("each row links to the order page", async () => {
  stubFetch({ [STORES]: stores, [ORDERS]: () => list([order()]) });
  renderPage();
  expect(await screen.findByRole("link", { name: "PED-7" })).toHaveAttribute(
    "href",
    "/o/o1/stores/s1/orders/7",
  );
});

it("changing a filter keeps the others and drops page", async () => {
  const queries: URLSearchParams[] = [];
  stubFetch({
    [STORES]: stores,
    [ORDERS]: (req) => {
      queries.push(new URL(req.url).searchParams);
      return list([order()]);
    },
  });
  renderPage("/o/o1/stores/s1/orders?sla_status=at_risk&page=2&stage=bogus");
  const stage = await screen.findByLabelText("Etapa");
  expect(stage).toHaveValue("");
  await userEvent.selectOptions(stage, "Pago");
  await screen.findByText("PED-7");
  const last = queries[queries.length - 1];
  expect(last.get("stage")).toBe("paid");
  expect(last.get("sla_status")).toBe("at_risk");
  expect(last.get("page") ?? "1").toBe("1");
});

it("falls back to page 1 when the URL page is out of range", async () => {
  stubFetch({
    [STORES]: stores,
    [ORDERS]: (req) =>
      new URL(req.url).searchParams.get("page") === "5"
        ? new Response(null, { status: 404 })
        : list([order()]),
  });
  renderPage("/o/o1/stores/s1/orders?page=5");
  expect(await screen.findByText("PED-7")).toBeInTheDocument();
});
