import * as Sentry from "@sentry/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { ensureCsrf } from "./api/client";
import App from "./App.tsx";
import "./index.css";
import { scrubBreadcrumb, scrubEvent } from "./sentryScrub";

if (import.meta.env.VITE_SENTRY_DSN) {
  Sentry.init({
    dsn: import.meta.env.VITE_SENTRY_DSN,
    dataCollection: { userInfo: false, cookies: false, httpBodies: [], stackFrameVariables: false },
    beforeSend: scrubEvent,
    beforeBreadcrumb: scrubBreadcrumb,
  });
}

const queryClient = new QueryClient();

// The cookie must exist before any mutating request.
await ensureCsrf().catch(() => undefined);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
