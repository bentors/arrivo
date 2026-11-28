import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { OrgLayout } from "./OrgLayout";

afterEach(() => vi.restoreAllMocks());

it("stays on the page and shows an error when logout fails", async () => {
  stubFetch({
    "GET /api/auth/me/": () =>
      Response.json({
        id: "u1",
        email: "a@b.co",
        memberships: [{ organization: { id: "o1", name: "Acme" }, role: "member" }],
      }),
    "GET /api/orgs/o1/stores/": () => Response.json([]),
    "POST /api/auth/logout/": () => Response.json({}, { status: 403 }),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/stores"]}>
        <Routes>
          <Route path="/o/:orgId" element={<OrgLayout />}>
            <Route path="stores" element={<p>stores page</p>} />
          </Route>
          <Route path="/login" element={<p>login page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Sair" }));
  expect(await screen.findByText("Não foi possível sair. Tente novamente.")).toBeInTheDocument();
  expect(screen.getByText("stores page")).toBeInTheDocument();
  expect(screen.queryByText("login page")).not.toBeInTheDocument();
});
