import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { SlaSettingsPage } from "./SlaSettingsPage";

const POLICY = "/api/orgs/o1/stores/s1/sla-policy/";
const DAYS = "/api/orgs/o1/stores/s1/days-off/";
const me = (role: string) => () =>
  Response.json({
    id: "u1",
    email: "a@b.co",
    memberships: [{ organization: { id: "o1", name: "Acme" }, role }],
  });

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1/sla"]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId/sla" element={<SlaSettingsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("shows and saves the policy", async () => {
  let body: unknown;
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json([]),
    [`PUT ${POLICY}`]: (req) => {
      void req.clone().json().then((b) => (body = b));
      return Response.json({ handling: 3, transit: 7 });
    },
  });
  renderPage();
  const handling = await screen.findByLabelText("Preparação (dias úteis)");
  await vi.waitFor(() => expect(handling).toHaveValue(2));
  expect(screen.getByLabelText("Transporte (dias úteis)")).toHaveValue(7);
  await userEvent.clear(handling);
  await userEvent.type(handling, "3");
  await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
  expect(await screen.findByText("Prazos salvos.")).toBeInTheDocument();
  expect(body).toEqual({ handling: 3, transit: 7 });
});

it("shows the range error", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json([]),
    [`PUT ${POLICY}`]: () => Response.json({ handling: ["bad"] }, { status: 400 }),
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Salvar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Use um número de 1 a 60.");
});

it("adds and removes a day off", async () => {
  let body: unknown;
  let deleted = "";
  let days: unknown[] = [];
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json(days),
    [`POST ${DAYS}`]: (req) => {
      void req.clone().json().then((b) => (body = b));
      days = [{ id: 1, day: "2026-12-24", reason: "Natal" }];
      return Response.json(days[0], { status: 201 });
    },
    [`DELETE ${DAYS}1/`]: (req) => {
      deleted = new URL(req.url).pathname;
      days = [];
      return new Response(null, { status: 204 });
    },
  });
  renderPage();
  expect(await screen.findByText("Nenhum dia cadastrado.")).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Data"), "2026-12-24");
  await userEvent.type(screen.getByLabelText("Motivo"), "Natal");
  await userEvent.click(screen.getByRole("button", { name: "Adicionar" }));
  expect(await screen.findByText("24/12/2026")).toBeInTheDocument();
  expect(body).toEqual({ day: "2026-12-24", reason: "Natal" });
  await userEvent.click(screen.getByRole("button", { name: /^Remover/ }));
  expect(await screen.findByText("Nenhum dia cadastrado.")).toBeInTheDocument();
  expect(deleted).toBe(`${DAYS}1/`);
});

it("shows the duplicate error", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json([]),
    [`POST ${DAYS}`]: () => Response.json({ day: ["duplicate"] }, { status: 400 }),
  });
  renderPage();
  await userEvent.type(await screen.findByLabelText("Data"), "2026-12-24");
  await userEvent.click(screen.getByRole("button", { name: "Adicionar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Esta data já está cadastrada.");
});

it("shows a generic error for other 400s on add", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json([]),
    [`POST ${DAYS}`]: () => Response.json({ day: ["Invalid date."] }, { status: 400 }),
  });
  renderPage();
  await userEvent.type(await screen.findByLabelText("Data"), "2026-12-24");
  await userEvent.click(screen.getByRole("button", { name: "Adicionar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Dados inválidos. Confira a data e o motivo.",
  );
});

it("is read-only for viewers", async () => {
  stubFetch({
    "GET /api/auth/me/": me("viewer"),
    [`GET ${POLICY}`]: () => Response.json({ handling: 2, transit: 7 }),
    [`GET ${DAYS}`]: () => Response.json([{ id: 1, day: "2026-12-24", reason: "Natal" }]),
  });
  renderPage();
  expect(await screen.findByText("24/12/2026")).toBeInTheDocument();
  expect(screen.getByLabelText("Preparação (dias úteis)")).toBeDisabled();
  expect(screen.getByLabelText("Transporte (dias úteis)")).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Adicionar" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Remover/ })).not.toBeInTheDocument();
});
