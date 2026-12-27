import React from "react";
import ReactDOM from "react-dom/client";

import App from "@/App";
import { FilterProvider } from "@/context/FilterContext";
import { ToastProvider } from "@/context/ToastContext";
// Self-hosted Inter web font (bundled with the app, no external font request).
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/inter/latin-700.css";
import "@/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ToastProvider>
      <FilterProvider>
        <App />
      </FilterProvider>
    </ToastProvider>
  </React.StrictMode>
);
