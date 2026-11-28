import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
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
