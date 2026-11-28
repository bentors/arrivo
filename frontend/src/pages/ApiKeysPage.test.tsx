import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { ApiKeysPage } from "./ApiKeysPage";

const KEYS = "GET /api/orgs/o1/stores/s1/api-keys/";
const key = (id: string, revoked: string | null = null) => ({
  id,
  key_id: `ak_${id}`,
  label: `label-${id}`,
  created_at: "2026-01-01T00:00:00Z",
  last_used_at: null,
  revoked_at: revoked,
});
const me = (role: string) => () =>
  Response.json({
    id: "u1",
    email: "a@b.co",
    memberships: [{ organization: { id: "o1", name: "Acme" }, role }],
  });

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores/s1/api-keys"]}>
        <Routes>
          <Route
            path="/o/:orgId/stores/:storeId/api-keys"
            element={
              <>
                <Link to="/o/o1/stores/s2/api-keys">other store</Link>
                <ApiKeysPage />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("shows the secret once after creating a key", async () => {
  let created = false;
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [KEYS]: () => Response.json(created ? [key("k1")] : []),
    "POST /api/orgs/o1/stores/s1/api-keys/": () => {
      created = true;
      return Response.json({ ...key("k1"), secret: "s3cr3t-value" }, { status: 201 });
    },
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Criar chave" }));
  expect(await screen.findByText("s3cr3t-value")).toBeInTheDocument();
  expect(screen.getByText(/Copie agora: este segredo não será exibido novamente\./)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Entendi" }));
  expect(screen.queryByText("s3cr3t-value")).not.toBeInTheDocument();
});

it("disables create with two active keys", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [KEYS]: () => Response.json([key("k1"), key("k2"), key("k3", "2026-01-02T00:00:00Z")]),
  });
  renderPage();
  expect(
    await screen.findByText("Máximo de 2 chaves ativas. Revogue uma para criar outra."),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Criar chave" })).toBeDisabled();
});

it("hides write buttons for viewers", async () => {
  stubFetch({ "GET /api/auth/me/": me("viewer"), [KEYS]: () => Response.json([key("k1")]) });
  renderPage();
  expect(await screen.findByText("label-k1")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Criar chave" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /^Revogar/ })).not.toBeInTheDocument();
});

it("clears the secret when switching stores", async () => {
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [KEYS]: () => Response.json([]),
    "GET /api/orgs/o1/stores/s2/api-keys/": () => Response.json([]),
    "POST /api/orgs/o1/stores/s1/api-keys/": () =>
      Response.json({ ...key("k1"), secret: "s3cr3t-value" }, { status: 201 }),
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Criar chave" }));
  expect(await screen.findByText("s3cr3t-value")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("link", { name: "other store" }));
  await screen.findByRole("button", { name: "Criar chave" });
  expect(screen.queryByText("s3cr3t-value")).not.toBeInTheDocument();
});

it("shows the error when revoke fails with two active keys", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  stubFetch({
    "GET /api/auth/me/": me("member"),
    [KEYS]: () => Response.json([key("k1"), key("k2")]),
    "POST /api/orgs/o1/stores/s1/api-keys/k1/revoke/": () => new Response(null, { status: 500 }),
  });
  renderPage();
  await userEvent.click(await screen.findByRole("button", { name: "Revogar label-k1" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível revogar a chave.");
});
