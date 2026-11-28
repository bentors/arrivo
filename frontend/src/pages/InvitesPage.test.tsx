import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { stubFetch } from "../test/stubFetch";
import { InvitesPage } from "./InvitesPage";

afterEach(() => vi.restoreAllMocks());

it("redirects non-owners away from invites", async () => {
  stubFetch({
    "GET /api/auth/me/": () =>
      Response.json({
        id: "u1",
        email: "a@b.co",
        memberships: [{ organization: { id: "o1", name: "Acme" }, role: "member" }],
      }),
  });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/o/o1/invites"]}>
        <Routes>
          <Route path="/o/:orgId/invites" element={<InvitesPage />} />
          <Route path="/o/:orgId/stores" element={<p>stores route</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("stores route")).toBeInTheDocument();
});
