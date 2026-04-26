import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import App from "./App";
import "./design-system/cognition.css";

// devtools easter egg — fires once per session for the curious
if (typeof window !== "undefined" && !sessionStorage.getItem("escalon_greeted")) {
  sessionStorage.setItem("escalon_greeted", "1");
  /* eslint-disable no-console */
  console.log(
    "%c[ Escalon ] %cv0.3 · agent lab\n" +
      "%cmeta-optimal auto-optimizer for llm agents\n" +
      "→ archetype-aware strategy selection across DSPy / TextGrad / OPRO families\n" +
      "→ paper queue: 2203.11171 · 2303.17651 · 2310.04408 · 2305.14325\n" +
      "→ press ⌘K anywhere to jump\n" +
      "→ source: github.com/escalon",
    "color:#4945ff;font-weight:600;font-family:JetBrains Mono;font-size:13px;",
    "color:#5e6e90;font-family:JetBrains Mono;font-size:12px;",
    "color:#9aa9c8;font-family:JetBrains Mono;font-size:11px;line-height:1.5;",
  );
  /* eslint-enable no-console */
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
