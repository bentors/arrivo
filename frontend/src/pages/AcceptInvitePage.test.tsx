import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { AcceptInvitePage } from "./AcceptInvitePage";

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/invite/tok"]}>
        <Routes>
          <Route path="/invite/:token" element={<AcceptInvitePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => vi.restoreAllMocks());

it("asks for organization name on a new-organization invite", async () => {
  stubFetch({
    "GET /api/auth/me/": () => Response.json({}, { status: 403 }),
    "POST /api/invites/lookup/": () => Response.json({ organization_name: null, role: "owner" }),
  });
  renderPage();
  expect(await screen.findByLabelText("Nome da organização")).toBeInTheDocument();
  expect(screen.getByLabelText("E-mail")).toBeInTheDocument();
  expect(screen.getByLabelText("Senha")).toBeInTheDocument();
});

it("shows expired message on 410", async () => {
  stubFetch({
    "GET /api/auth/me/": () => Response.json({}, { status: 403 }),
    "POST /api/invites/lookup/": () => Response.json({ detail: "gone" }, { status: 410 }),
  });
  renderPage();
  expect(await screen.findByText("Este convite expirou ou já foi usado.")).toBeInTheDocument();
});

const submitAccept = async (accept: () => Response) => {
  stubFetch({
    "GET /api/auth/me/": () => Response.json({}, { status: 403 }),
    "POST /api/invites/lookup/": () => Response.json({ organization_name: "Acme", role: "member" }),
    "POST /api/invites/accept/": accept,
  });
  renderPage();
  await userEvent.type(await screen.findByLabelText("E-mail"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Senha"), "pw");
  await userEvent.click(screen.getByRole("button", { name: "Criar conta e aceitar" }));
};

it("links to login when the email already has an account", async () => {
  await submitAccept(() =>
    Response.json({ detail: "Email already registered. Log in first." }, { status: 400 }),
  );
  expect(
    await screen.findByText(/Este e-mail já tem conta\. Entre primeiro e abra o convite de novo\./),
  ).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/login");
});

it("shows already-member message on 409", async () => {
  await submitAccept(() => Response.json({ detail: "x" }, { status: 409 }));
  expect(await screen.findByText("Você já participa desta organização.")).toBeInTheDocument();
});
