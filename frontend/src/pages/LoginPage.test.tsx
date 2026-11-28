import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { LoginPage } from "./LoginPage";

const renderLogin = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<p>home route</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

const submit = async () => {
  await userEvent.type(screen.getByLabelText("E-mail"), "a@b.co");
  await userEvent.type(screen.getByLabelText("Senha"), "secret");
  await userEvent.click(screen.getByRole("button", { name: "Entrar" }));
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

// Fresh Response per call (a Response body reads once); health is the footer's call.
const stubLogin = (make: () => Response) =>
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
    String((input as Request).url).includes("/api/health/")
      ? Response.json({ status: "ok", database: "ok" })
      : make(),
  );

it("shows an error on invalid credentials", async () => {
  stubLogin(() => Response.json({}, { status: 400 }));
  renderLogin();
  await submit();
  expect(await screen.findByText("E-mail ou senha inválidos.")).toBeInTheDocument();
});

it("shows a throttle message on 429", async () => {
  stubLogin(() => Response.json({}, { status: 429 }));
  renderLogin();
  await submit();
  expect(await screen.findByText("Muitas tentativas. Aguarde um minuto.")).toBeInTheDocument();
});

it("navigates home after login", async () => {
  stubLogin(() => Response.json({ id: "u1", email: "a@b.co", memberships: [] }));
  renderLogin();
  await submit();
  expect(await screen.findByText("home route")).toBeInTheDocument();
});
