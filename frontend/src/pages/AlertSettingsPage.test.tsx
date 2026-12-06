import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { AlertSettingsPage } from "./AlertSettingsPage";

const URL_ = "/api/orgs/o1/stores/s1/alert-settings/";
const SETTINGS = { recipients: ["a@x.com", "b@y.com"], notify_at_risk: true, notify_breached: true };
const me = (role: string) => () =>
  Response.json({
    id: "u1",
    email: "a@b.co",
    memberships: [{ organization: { id: "o1", name: "Acme" }, role }],
  });

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1/alerts"]}>
        <Routes>
          <Route path="/o/:orgId/stores/:storeId/alerts" element={<AlertSettingsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

const RECIPIENTS = "Destinatários (um por linha ou separados por vírgula)";

afterEach(() => vi.restoreAllMocks());

it("shows current settings", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${URL_}`]: () => Response.json(SETTINGS),
  });
  renderPage();
  const box = await screen.findByLabelText(RECIPIENTS);
  expect(box).toHaveValue("a@x.com\nb@y.com");
  expect(screen.getByLabelText("Avisar quando um pedido ficar em risco")).toBeChecked();
  expect(screen.getByLabelText("Avisar quando um pedido atrasar")).toBeChecked();
});

it("saves edited settings", async () => {
  let body: unknown;
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${URL_}`]: () => Response.json(SETTINGS),
    [`PUT ${URL_}`]: (req) => {
      void req.clone().json().then((b) => (body = b));
      return Response.json(SETTINGS);
    },
  });
  renderPage();
  const box = await screen.findByLabelText(RECIPIENTS);
  await userEvent.clear(box);
  await userEvent.type(box, "c@z.com, d@w.com");
  await userEvent.click(screen.getByLabelText("Avisar quando um pedido ficar em risco"));
  await userEvent.click(screen.getByRole("button", { name: "Salvar" }));
  expect(await screen.findByText("Alertas salvos.")).toBeInTheDocument();
  expect(body).toEqual({
    recipients: ["c@z.com", "d@w.com"],
    notify_at_risk: false,
    notify_breached: true,
  });
});

it("shows server validation error", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${URL_}`]: () => Response.json(SETTINGS),
    [`PUT ${URL_}`]: () =>
      Response.json({ recipients: ["No máximo 10 destinatários."] }, { status: 400 }),
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Salvar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("No máximo 10 destinatários.");
});

it("shows nested per-item validation error", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [`GET ${URL_}`]: () => Response.json(SETTINGS),
    [`PUT ${URL_}`]: () =>
      Response.json(
        { recipients: { "0": ["Insira um endereço de email válido."] } },
        { status: 400 },
      ),
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Salvar" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Insira um endereço de email válido.");
});

it("viewer is read-only", async () => {
  stubFetch({
    "GET /api/auth/me/": me("viewer"),
    [`GET ${URL_}`]: () => Response.json(SETTINGS),
  });
  renderPage();
  expect(await screen.findByLabelText(RECIPIENTS)).toBeDisabled();
  expect(screen.getByLabelText("Avisar quando um pedido ficar em risco")).toBeDisabled();
  expect(screen.getByLabelText("Avisar quando um pedido atrasar")).toBeDisabled();
  expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument();
});
