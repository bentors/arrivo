import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { OverviewPage } from "./OverviewPage";

const overview = (over: object = {}) => ({
  late: 2,
  at_risk: 1,
  weekly: [
    { week_start: "2026-11-23", met: 0, missed: 0 },
    { week_start: "2026-11-30", met: 2, missed: 1 },
  ],
  stage_avg_seconds: { handling: 115200, transit: null },
  rejected_last_7d: 2,
  ...over,
});

function renderPage(data: object) {
  stubFetch({
    "GET /api/orgs/o1/stores/": () =>
      Response.json([{ id: "s1", name: "Loja", timezone: "America/Manaus" }]),
    "GET /api/orgs/o1/stores/s1/overview/": () => Response.json(data),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1"]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId" element={<OverviewPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows counts linking to filtered lists", async () => {
  renderPage(overview());
  expect(await screen.findByRole("link", { name: "2 pedidos estão atrasados" })).toHaveAttribute(
    "href",
    "/o/o1/stores/s1/orders?sla_status=breached",
  );
  expect(screen.getByRole("link", { name: "1 está em risco" })).toHaveAttribute(
    "href",
    "/o/o1/stores/s1/orders?sla_status=at_risk",
  );
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "Agora, 2 pedidos estão atrasados e 1 está em risco.",
  );
  expect(screen.getByRole("link", { name: "Ver eventos rejeitados" })).toHaveAttribute(
    "href",
    "/o/o1/stores/s1/rejected-events",
  );
  expect(screen.getByText(/2 eventos não puderam ser lidos/)).toBeInTheDocument();
  expect(screen.getByText("Os prazos são recalculados a cada 15 minutos.")).toBeInTheDocument();
});

it("says so when nothing is late or at risk", async () => {
  renderPage(overview({ late: 0, at_risk: 0 }));
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
    "Agora, nenhum pedido está atrasado ou em risco.",
  );
  expect(screen.getByText("Os prazos são recalculados a cada 15 minutos.")).toBeInTheDocument();
});

it("weekly table shows rates", async () => {
  renderPage(overview());
  const table = await screen.findByRole("table", { name: "Prazos cumpridos por semana" });
  const rows = within(table).getAllByRole("row");
  expect(rows[1]).toHaveTextContent("23/11");
  expect(rows[1]).toHaveTextContent("—");
  expect(rows[2]).toHaveTextContent("30/11");
  expect(rows[2]).toHaveTextContent("67%");
});

it("stage averages in days and hours", async () => {
  renderPage(overview());
  const handling = (await screen.findByText("Preparação")).closest("div")!;
  expect(handling).toHaveTextContent("1 d 8 h");
  expect(screen.getByText("Transporte").closest("div")).toHaveTextContent("—");
});

it("stage averages under an hour show minutes", async () => {
  renderPage({ ...overview(), stage_avg_seconds: { handling: 1500, transit: 20 } });
  expect((await screen.findByText("Preparação")).closest("div")).toHaveTextContent("25 min");
  expect(screen.getByText("Transporte").closest("div")).toHaveTextContent("1 min");
});
